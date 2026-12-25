"""Settings > Models: profiles per provider, the connection test, job assignments and the move
from the single connection that came before profiles."""
import asyncio
import json
import sqlite3

import httpx
import pytest
from conftest import send

from companion import text_models
from companion.database import initialize
from companion.errors import DomainError
from companion.main import create_app
from companion.providers.chat import ChatProvider, Chunk
from companion.providers.discovery import model_detail
from companion.providers.requests import CACHED, REQUESTS, headers_for, transcript
from companion.providers.vault import MemoryVault

LOCAL = {'provider': 'local', 'model': 'local-model'}
ANTHROPIC = {'provider': 'anthropic', 'model': 'claude-sonnet-5-6', 'max_output_tokens': 1000}


def add(client, config, name='', api_key=None, status=201):
    response = client.post('/api/models/profiles', json={'name': name, 'config': config, 'api_key': api_key})
    assert response.status_code == status, response.text
    return response.json()


def test_the_first_finished_profile_answers_in_chat_and_other_jobs_inherit_it(client, companion, provider):
    unfinished = add(client, {'provider': 'openrouter'}, api_key='or-key')
    assert not unfinished['ready'] and unfinished['has_saved_key']
    assert client.get('/api/models').json()['routes'] == {}
    local = add(client, LOCAL)
    overview = client.get('/api/models').json()
    assert overview['routes'] == {'chat': local['id']}
    assert {job['key'] for job in overview['jobs']} == {'chat', 'life', 'memory', 'drafting', 'sidecar', 'vision', 'story',
                                                       'recall'}
    with client.app.state.database.connect() as connection:
        assert text_models.config_for(connection, 'drafting')['profile_id'] == local['id']
    assert client.get('/api/connection').json()['connection']['provider'] == 'local'
    send(client, 'Hi', 'client-message-1')
    assert provider.requests[-1]['config']['model'] == 'local-model'


def test_a_job_can_use_its_own_profile(client, companion, provider):
    add(client, LOCAL)
    claude = add(client, ANTHROPIC, api_key='sk-ant')
    response = client.put('/api/models/routes', json={'job': 'drafting', 'profile_id': claude['id']})
    assert response.status_code == 200, response.text
    provider.respond = lambda system, messages: [Chunk('{"name": "Dana"}'), Chunk('', 'stop')]
    client.post('/api/companion/draft', json={'idea': 'a nurse'})
    drafted = provider.requests[-1]
    assert drafted['config']['provider'] == 'anthropic' and drafted['key'] == 'sk-ant'
    send(client, 'Hi', 'client-message-2')
    assert provider.requests[-1]['config']['provider'] == 'local'
    # Clearing the assignment falls back to the conversation profile.
    client.put('/api/models/routes', json={'job': 'drafting', 'profile_id': None})
    with client.app.state.database.connect() as connection:
        assert text_models.config_for(connection, 'drafting')['provider'] == 'local'


RECALL = {'provider': 'local', 'base_url': 'http://127.0.0.1:11434/v1', 'purpose': 'recall',
          'embedding_model': 'qwen3-embedding'}


def test_recall_has_its_own_profile_apart_from_text_profiles(client, companion):
    chat = add(client, {**ANTHROPIC}, api_key='anthropic-key')
    recall = add(client, RECALL)
    assert not recall['ready'] and recall['recall_ready'] and recall['name'] == 'Local / LM Studio · qwen3-embedding'
    assert client.get('/api/models').json()['routes'] == {'chat': chat['id'], 'recall': recall['id']}
    with client.app.state.database.connect() as connection:
        assert text_models.config_for(connection, 'recall')['embedding_model'] == 'qwen3-embedding'
        assert text_models.config_for(connection, 'drafting')['profile_id'] == chat['id']
    assert client.put('/api/models/routes', json={'job': 'drafting', 'profile_id': recall['id']}).status_code == 409
    assert client.put('/api/models/routes', json={'job': 'recall', 'profile_id': chat['id']}).status_code == 409
    emptied = client.put(f"/api/models/profiles/{recall['id']}", json={
        'name': '', 'config': {**RECALL, 'embedding_model': ''}, 'expected_revision': 1})
    assert emptied.status_code == 409
    add(client, {**LOCAL, 'embedding_model': 'nomic-embed'}, status=422)
    add(client, {**ANTHROPIC, 'purpose': 'recall', 'embedding_model': 'x'}, status=422)


def test_without_a_recall_profile_the_conversation_profile_does_not_do_recall(client, companion):
    add(client, LOCAL)
    with client.app.state.database.connect() as connection:
        assert text_models.config_for(connection, 'recall') is None


def test_an_embedding_model_on_a_text_profile_moves_to_its_own_recall_profile(client, app, companion):
    claude = add(client, ANTHROPIC, api_key='sk-ant')
    local = add(client, LOCAL, api_key='local-key')
    with app.state.database.connect(write=True) as connection:
        config = json.loads(connection.execute('SELECT config FROM model_profiles WHERE id=?', (local['id'],)).fetchone()[0])
        connection.execute('UPDATE model_profiles SET config=? WHERE id=?',
                           (json.dumps({**config, 'embedding_model': 'nomic-embed'}), local['id']))
        connection.execute("INSERT INTO model_routes (job, profile_id, updated_at) VALUES ('recall', ?, 'x')", (local['id'],))
    for _ in range(2):
        with app.state.database.connect(write=True) as connection:
            text_models.split_recall(connection, '2026-10-07T12:00:00Z')
    overview = client.get('/api/models').json()
    recall = [profile for profile in overview['profiles'] if profile['recall_ready']]
    assert len(recall) == 1 and recall[0]['config']['embedding_model'] == 'nomic-embed' and recall[0]['has_saved_key']
    assert overview['routes']['recall'] == recall[0]['id'] and overview['routes']['chat'] == claude['id']
    text = next(profile for profile in overview['profiles'] if profile['id'] == local['id'])
    assert text['ready'] and not text['config']['embedding_model']
    # The shared key stays until neither profile uses it.
    client.delete(f"/api/models/profiles/{local['id']}")
    with app.state.database.connect() as connection:
        assert text_models.key_for(app.state.vault, text_models.config_for(connection, 'recall')) == 'local-key'
    client.delete(f"/api/models/profiles/{recall[0]['id']}")
    assert list(app.state.vault.secrets) == [claude_key(app, claude)]


def claude_key(app, claude):
    with app.state.database.connect() as connection:
        return connection.execute('SELECT credential_ref FROM model_profiles WHERE id=?', (claude['id'],)).fetchone()[0]


def test_official_addresses_and_adapter_limits_are_enforced(client):
    add(client, {**ANTHROPIC, 'base_url': 'https://example.com/v1'}, status=422)
    add(client, {**ANTHROPIC, 'temperature': 1.5}, status=422)
    add(client, {**LOCAL, 'base_url': 'http://192.168.1.20:1234/v1'}, status=422)
    add(client, {'provider': 'openai', 'model': 'gpt', 'top_k': 5}, status=422)
    add(client, {'provider': 'codex', 'model': 'gpt-5'}, api_key='nope', status=422)
    add(client, {'provider': 'claude_code', 'model': 'sonnet'}, api_key='nope', status=422)
    plan = add(client, {'provider': 'claude_code', 'model': 'sonnet'})
    assert plan['ready'] and plan['provider_name'] == 'Claude Code / Claude plan' and not plan['has_saved_key']
    official = add(client, {'provider': 'openai', 'model': 'gpt'})
    assert official['config']['base_url'] == 'https://api.openai.com/v1'


def test_a_saved_key_never_follows_a_changed_address(client, app):
    vault = app.state.vault
    profile = add(client, {'provider': 'compatible', 'model': 'm', 'base_url': 'https://one.example/v1'}, api_key='k1')
    reference = next(iter(vault.secrets))
    same = client.put(f"/api/models/profiles/{profile['id']}", json={
        'name': 'Renamed', 'config': {'provider': 'compatible', 'model': 'm2', 'base_url': 'https://one.example/v1'},
        'expected_revision': profile['revision']}).json()
    assert same['has_saved_key'] and same['name'] == 'Renamed' and vault.secrets == {reference: 'k1'}
    moved = client.put(f"/api/models/profiles/{profile['id']}", json={
        'config': {'provider': 'compatible', 'model': 'm2', 'base_url': 'https://two.example/v1'},
        'expected_revision': same['revision']}).json()
    assert not moved['has_saved_key'] and vault.secrets == {}
    stale = client.put(f"/api/models/profiles/{profile['id']}", json={
        'config': {'provider': 'compatible', 'model': 'm3', 'base_url': 'https://two.example/v1'},
        'expected_revision': same['revision']})
    assert stale.status_code == 409


def test_deleting_a_profile_removes_its_key_and_jobs(client, app):
    local = add(client, LOCAL)
    claude = add(client, ANTHROPIC, api_key='sk-ant')
    client.put('/api/models/routes', json={'job': 'life', 'profile_id': claude['id']})
    result = client.delete(f"/api/models/profiles/{claude['id']}").json()
    assert result['routes'] == {'chat': local['id']} and app.state.vault.secrets == {}


def test_a_profile_doing_a_job_must_keep_a_model(client):
    local = add(client, LOCAL)
    response = client.put(f"/api/models/profiles/{local['id']}", json={
        'config': {'provider': 'local', 'model': ''}, 'expected_revision': local['revision']})
    assert response.status_code == 409


def test_the_single_connection_becomes_the_conversation_profile_once(tmp_path, clock):
    path = tmp_path / 'workspace' / 'companion.sqlite3'
    vault = MemoryVault()
    vault.put('text-connection', 'old-key')
    app = create_app(path, clock=clock, vault=vault, life_tasks=False)
    with app.state.database.connect(write=True) as connection:
        connection.execute("INSERT INTO connection (id, base_url, model, credential_ref, max_output_tokens, "
                           "context_tokens, timeout_seconds, embedding_model, updated_at) VALUES "
                           "(1, 'https://api.example.com/v1', 'old-model', 'text-connection', 900, 900, 60, 'emb', 'x')")
    for _ in range(2):  # Every start runs the same initialization; only the first adopts.
        raw = sqlite3.connect(path)
        initialize(raw, '2026-10-05T12:00:00Z')
        raw.commit()
        raw.close()
    with app.state.database.connect() as connection:
        profiles = connection.execute('SELECT * FROM model_profiles').fetchall()
        assert len(profiles) == 2  # The text profile and, for its embedding model, a recall profile.
        assert connection.execute('SELECT COUNT(*) FROM connection').fetchone()[0] == 0
        config = text_models.config_for(connection, 'chat')
        # Settings the old form allowed (no room left for input) survive the move untouched.
        assert config['provider'] == 'compatible' and config['model'] == 'old-model'
        assert config['context_tokens'] == 900 and not config['embedding_model']
        assert text_models.key_for(vault, config) == 'old-key'
        recall = text_models.config_for(connection, 'recall')
        assert recall['embedding_model'] == 'emb' and text_models.key_for(vault, recall) == 'old-key'


def test_a_loopback_connection_becomes_a_local_profile(client, companion):
    summary = client.put('/api/connection', json={'base_url': 'http://localhost:1234/v1', 'model': 'm'}).json()
    assert summary['provider'] == 'local'
    again = client.put('/api/connection', json={'base_url': 'http://localhost:1234/v1', 'model': 'm2'}).json()
    assert again['profile_id'] == summary['profile_id'] and again['model'] == 'm2'


# --- Provider adapters ----------------------------------------------------------------------------

CONVERSATION = [{'role': 'assistant', 'content': 'Morning!'}, {'role': 'user', 'content': 'Hi'},
                {'role': 'user', 'content': 'Still there?'}]


def config(provider, **extra):
    return {'provider': provider, 'model': 'm', 'base_url': 'https://x.example/v1', 'max_output_tokens': 300,
            'context_tokens': 4000, 'timeout_seconds': 10, **extra}


def test_claude_caches_the_system_prompt_and_the_conversation_before_the_latest_message():
    _path, body = REQUESTS['anthropic'](config('anthropic'), 'sys', CONVERSATION)
    assert body['messages'][1] == {'role': 'assistant', 'content': [{'type': 'text', 'text': 'Morning!',
                                                                     'cache_control': CACHED}]}
    assert 'cache_control' not in str(body['messages'][2]) and 'cache_control' not in str(body['messages'][0])
    _path, body = REQUESTS['openrouter'](config('openrouter', model='anthropic/claude-sonnet-5.6'), 'sys', CONVERSATION)
    assert body['messages'][0]['content'] == [{'type': 'text', 'text': 'sys', 'cache_control': CACHED}]
    assert body['messages'][2]['content'] == [{'type': 'text', 'text': 'Hi', 'cache_control': CACHED}]
    assert body['messages'][3] == {'role': 'user', 'content': 'Still there?'}
    # Other models cache on their own, and a plain request suits every server.
    for provider, model in [('openrouter', 'google/gemma-4-31b-it'), ('local', 'qwen3.6-27b')]:
        _path, body = REQUESTS[provider](config(provider, model=model), 'sys', CONVERSATION)
        assert 'cache_control' not in str(body) and body['messages'][0] == {'role': 'system', 'content': 'sys'}


def companion_prompt() -> tuple[str, list[str]]:
    from companion.memory.context import HEADINGS
    cut = ['You are Mya.\nShe bakes.', f"\n\n## {HEADINGS['home']}\n- A studio.\n\n## {HEADINGS['money']}\n- Tight.",
           f"\n\n## {HEADINGS['profile']}\n- Name: Sam\n\n## {HEADINGS['politics']}\n- Rents."]
    return ''.join(cut), cut


def test_a_companions_prompt_is_cut_where_it_starts_to_change_and_reads_the_same():
    from companion.prompt_pieces import pieces
    system, cut = companion_prompt()
    assert pieces(system) == cut
    assert pieces(cut[0] + cut[1]) == cut[:2] and pieces(cut[0] + cut[2]) == [cut[0], cut[2]]
    # Other prompts stay whole: a job's rules, and a group chat's, which starts with the conversation.
    for other in ('sys', 'Rules.\n\n## Style\nPlain.', f'Group rules.\n\n## The group chat so far\nSam: hi\n\n{system}'):
        assert pieces(other) == [other]


def test_claude_keeps_each_piece_of_a_companions_prompt_for_an_hour():
    system, cut = companion_prompt()
    marked = [{'type': 'text', 'text': piece, 'cache_control': {'type': 'ephemeral', 'ttl': '1h'}} for piece in cut]
    _path, body = REQUESTS['anthropic'](config('anthropic'), system, CONVERSATION)
    assert body['system'] == marked and str(body).count('cache_control') == 4  # The most a request may set.
    _path, body = REQUESTS['openrouter'](config('openrouter', model='anthropic/claude-sonnet-5.6'), system, CONVERSATION)
    assert body['messages'][0] == {'role': 'system', 'content': marked}


def test_newer_openai_models_get_the_prompt_with_marks():
    system, cut = companion_prompt()
    mark = {'prompt_cache_breakpoint': {'mode': 'explicit'}}
    turns = [{'role': role, 'content': text} for role, text in [('user', 'a'), ('assistant', 'b'), ('user', 'c'),
                                                                ('assistant', 'd'), ('user', 'e'), ('user', 'f')]]
    for model in ('gpt-5.6-luna', 'gpt-5.6', 'gpt-6-sol', 'gpt-6.1-terra'):
        _path, body = REQUESTS['openai'](config('openai', model=model), system, turns)
        assert 'instructions' not in body and body['prompt_cache_options'] == {'mode': 'explicit'}
        assert body['input'][0] == {'role': 'developer',
                                    'content': [{'type': 'input_text', 'text': piece, **mark} for piece in cut]}
        assert body['input'][3] == {'role': 'user', 'content': [{'type': 'input_text', 'text': 'c', **mark}]}
        assert body['input'][5]['content'][0]['text'] == 'e' and body['input'][-1] == turns[-1]
        assert body['input'][1] == turns[0]
    for model in ('gpt-5.5', 'gpt-5', 'gpt-4o', 'gpt-4.1-mini', 'gpt-oss-120b', 'o4-mini'):  # These refuse marks.
        _path, body = REQUESTS['openai'](config('openai', model=model), system, turns)
        assert body['instructions'] == system and body['input'] == turns and 'prompt_cache' not in str(body)


def test_anthropic_and_gemini_get_alternating_turns_that_open_with_the_user():
    path, body = REQUESTS['anthropic'](config('anthropic', thinking_mode='adaptive'), 'sys', CONVERSATION)
    assert path == '/messages' and body['system'] == [{'type': 'text', 'text': 'sys', 'cache_control': CACHED}]
    assert [message['role'] for message in body['messages']] == ['user', 'assistant', 'user']
    assert body['messages'][-1]['content'] == 'Hi\n\nStill there?'
    assert body['thinking'] == {'type': 'adaptive'}
    path, body = REQUESTS['google'](config('google', model='models/gemini-3'), 'sys', CONVERSATION)
    assert path == '/models/gemini-3:streamGenerateContent?alt=sse'
    assert [content['role'] for content in body['contents']] == ['user', 'model', 'user']
    assert headers_for(config('anthropic'), 'k')['x-api-key'] == 'k'
    assert headers_for(config('google'), 'k')['x-goog-api-key'] == 'k'


def test_openai_uses_responses_and_compatible_services_use_chat_completions():
    path, body = REQUESTS['openai'](config('openai', reasoning_effort='low'), 'sys', CONVERSATION)
    assert path == '/responses' and body['instructions'] == 'sys' and body['store'] is False
    assert body['input'][0] == {'role': 'assistant', 'content': 'Morning!'} and body['reasoning'] == {'effort': 'low'}
    path, body = REQUESTS['compatible'](config('compatible', output_token_parameter='max_completion_tokens'), 'sys',
                                        CONVERSATION)
    assert path == '/chat/completions' and body['max_completion_tokens'] == 300
    assert body['messages'][0] == {'role': 'system', 'content': 'sys'}
    path, body = REQUESTS['openrouter'](config('openrouter'), 'sys', CONVERSATION)
    assert body['provider'] == {'allow_fallbacks': False, 'require_parameters': True}
    path, body = REQUESTS['kobold'](config('kobold'), 'sys', CONVERSATION)
    assert body['prompt'] == transcript('sys', CONVERSATION) and body['prompt'].endswith('Assistant:')
    path, body = REQUESTS['nanogpt'](config('nanogpt'), 'sys', CONVERSATION)
    assert path == '/chat/completions' and 'provider' not in body and body['stream_options'] == {'include_usage': True}


def test_nanogpt_is_a_named_provider_with_its_official_address():
    from companion.providers.config import DEFAULT_URLS, NEEDS_KEY, validate_profile_url
    assert DEFAULT_URLS['nanogpt'] == 'https://nano-gpt.com/api/v1' and 'nanogpt' in NEEDS_KEY
    validate_profile_url('nanogpt', 'https://nano-gpt.com/api/v1')
    with pytest.raises(ValueError):
        validate_profile_url('nanogpt', 'https://elsewhere.example/v1')


def sse(events):
    return ''.join(f'data: {json.dumps(event)}\n\n' for event in events)


def collect(provider, settings, key='k'):
    async def run():
        return [chunk async for chunk in provider.stream(settings, key, 'sys', [{'role': 'user', 'content': 'hi'}])]
    return asyncio.run(run())


def test_anthropic_stream_is_read_to_its_stop_reason():
    seen = {}

    def handler(request):
        seen['url'] = str(request.url)
        return httpx.Response(200, text=sse([
            {'type': 'message_start', 'message': {'usage': {'input_tokens': 3}}},
            {'type': 'content_block_delta', 'delta': {'type': 'text_delta', 'text': 'Hel'}},
            {'type': 'content_block_delta', 'delta': {'type': 'text_delta', 'text': 'lo'}},
            {'type': 'message_delta', 'delta': {'stop_reason': 'max_tokens'}},
            {'type': 'message_stop'}]))
    settings = {**config('anthropic'), 'base_url': 'https://api.anthropic.com/v1'}
    chunks = collect(ChatProvider(httpx.MockTransport(handler)), settings)
    assert ''.join(chunk.text for chunk in chunks) == 'Hello' and chunks[-1].finish_reason == 'length'
    assert seen['url'] == 'https://api.anthropic.com/v1/messages'


def test_a_stream_that_never_finishes_is_an_error():
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=sse([
        {'choices': [{'delta': {'content': 'Hel'}}]}])))
    with pytest.raises(DomainError) as error:
        collect(ChatProvider(transport), config('compatible'))
    assert 'ended before' in error.value.message


def test_hosted_providers_need_a_key():
    with pytest.raises(DomainError) as error:
        collect(ChatProvider(httpx.MockTransport(lambda request: httpx.Response(500))), config('openrouter'), key=None)
    assert error.value.status == 409


def test_testing_a_form_lists_models_with_their_reported_limits(tmp_path, clock):
    seen = {}

    def handler(request):
        seen['auth'] = request.headers.get('authorization')
        return httpx.Response(200, json={'data': [
            {'id': 'anthropic/claude-sonnet-5.6', 'name': 'Claude Sonnet 5.6', 'context_length': 200000,
             'top_provider': {'max_completion_tokens': 64000}, 'supported_parameters': ['temperature', 'reasoning']},
            {'id': 'mystery/model'}]})
    app = create_app(tmp_path / 'w' / 'companion.sqlite3', clock=clock, vault=MemoryVault(),
                     provider=ChatProvider(httpx.MockTransport(handler)), life_tasks=False)
    from fastapi.testclient import TestClient

    from companion.identity import CLIENT_HEADER
    with TestClient(app, headers={CLIENT_HEADER: 'workspace'}) as client:
        missing = client.post('/api/models/discover', json={'config': {'provider': 'openrouter'}})
        assert missing.status_code == 409
        result = client.post('/api/models/discover', json={'config': {'provider': 'openrouter'}, 'api_key': 'or'})
        assert result.status_code == 200, result.text
        details = {model['id']: model for model in result.json()['model_details']}
        assert details['anthropic/claude-sonnet-5.6']['context_tokens'] == 200000
        assert details['anthropic/claude-sonnet-5.6']['max_output_tokens'] == 64000
        assert details['mystery/model']['limit_source'] == 'unreported'
        assert seen['auth'] == 'Bearer or'
        # A saved profile's key is reused for its own test, never typed again.
        profile = add(client, {'provider': 'openrouter'}, api_key='saved')
        client.post('/api/models/discover', json={'config': {'provider': 'openrouter'}, 'profile_id': profile['id']})
        assert seen['auth'] == 'Bearer saved'
        assert client.post(f"/api/models/profiles/{profile['id']}/check").status_code == 200


def test_duplicating_a_profile_copies_its_settings_and_key_but_not_its_jobs(client, app):
    local = add(client, LOCAL)
    claude = add(client, {**ANTHROPIC, 'temperature': 0.4}, name='Claude', api_key='sk-ant')
    client.put('/api/models/routes', json={'job': 'drafting', 'profile_id': claude['id']})
    copy = client.post(f"/api/models/profiles/{claude['id']}/duplicate")
    assert copy.status_code == 201
    copy = copy.json()
    assert copy['name'] == 'Claude copy' and copy['config'] == claude['config'] and copy['has_saved_key']
    assert client.post(f"/api/models/profiles/{claude['id']}/duplicate").json()['name'] == 'Claude copy 2'
    assert client.get('/api/models').json()['routes'] == {'chat': local['id'], 'drafting': claude['id']}
    # A new key on the copy asked to be its own leaves the original's alone; deleting one keeps the other's key.
    client.put(f"/api/models/profiles/{copy['id']}", json={'name': 'Claude copy', 'config': copy['config'],
                                                          'api_key': 'sk-other', 'share_key': False,
                                                          'expected_revision': 1})
    client.delete(f"/api/models/profiles/{copy['id']}")
    with app.state.database.connect() as connection:
        assert text_models.key_for(app.state.vault, text_models.config_for(connection, 'drafting')) == 'sk-ant'


def test_a_new_profile_on_the_same_service_reuses_its_saved_key(client, app):
    """A tester's OpenAI key for chat had to be pasted again for recall; one saved key now does both."""
    chat = add(client, {'provider': 'openai', 'model': 'gpt-5'}, api_key='sk-openai')
    recall = add(client, {'provider': 'openai', 'purpose': 'recall', 'model': '', 'embedding_model': 'text-embedding-3-small'})
    second = add(client, {'provider': 'openai', 'model': 'gpt-5-mini'})
    other = add(client, {'provider': 'openrouter', 'model': 'x/y'})
    elsewhere = add(client, {'provider': 'compatible', 'model': 'm', 'base_url': 'https://one.example/v1'})
    assert recall['has_saved_key'] and second['has_saved_key']
    assert not other['has_saved_key'] and not elsewhere['has_saved_key']
    assert list(app.state.vault.secrets.values()) == ['sk-openai']
    with app.state.database.connect() as connection:
        assert text_models.key_for(app.state.vault, text_models.config_for(connection, 'recall')) == 'sk-openai'
    shared = {item['id']: item['key_shared_with'] for item in client.get('/api/models').json()['profiles']}
    assert set(shared[chat['id']]) == {recall['name'], second['name']}
    assert chat['name'] in shared[recall['id']] and shared[other['id']] == []
    # Deleting the profile the key was typed into keeps it for the others.
    client.delete(f"/api/models/profiles/{chat['id']}")
    assert list(app.state.vault.secrets.values()) == ['sk-openai']


def test_a_keyless_profile_picks_up_a_key_saved_later_for_its_service(client, app):
    first = add(client, {'provider': 'openrouter', 'model': 'a/b'})
    add(client, {'provider': 'openrouter', 'model': 'c/d'}, api_key='or-key')
    saved = client.put(f"/api/models/profiles/{first['id']}", json={
        'name': first['name'], 'config': first['config'], 'expected_revision': first['revision']}).json()
    assert saved['has_saved_key']


def test_testing_a_new_form_uses_the_key_saved_for_its_service(client, app):
    add(client, {'provider': 'openrouter', 'model': 'a/b'}, api_key='or-key')
    body = type('Probe', (), {'api_key': None, 'profile_id': None,
                              'config': type('Config', (), {'model_dump': lambda self: {
                                  'provider': 'openrouter', 'base_url': 'https://openrouter.ai/api/v1'}})()})()
    assert text_models.probe_key(app.state.database, app.state.vault, body) == 'or-key'


def test_a_new_key_on_a_shared_profile_replaces_it_for_every_profile_sharing_it(client, app):
    """A rotated key (OpenRouter keys expire) must keep recall and every other job on that service working."""
    chat = add(client, {'provider': 'openai', 'model': 'gpt-5'}, api_key='old')
    recall = add(client, {'provider': 'openai', 'purpose': 'recall', 'model': '', 'embedding_model': 'e'})
    saved = client.put(f"/api/models/profiles/{chat['id']}", json={
        'name': chat['name'], 'config': chat['config'], 'api_key': 'new', 'expected_revision': chat['revision']}).json()
    assert saved['key_shared_with'] == [recall['name']]
    assert list(app.state.vault.secrets.values()) == ['new']
    with app.state.database.connect() as connection:
        assert text_models.key_for(app.state.vault, text_models.config_for(connection, 'recall')) == 'new'


def test_the_conversation_mix_takes_turns_or_picks_at_random_and_each_keeps_its_settings(client, app):
    first = add(client, {'provider': 'openrouter', 'model': 'a/one', 'temperature': 0.2}, name='One', api_key='k')
    second = add(client, {'provider': 'openrouter', 'model': 'b/two', 'temperature': 1.1}, name='Two')
    unfinished = add(client, {'provider': 'openrouter'}, name='Unfinished')
    assert client.put('/api/models/mix', json={'profile_ids': [first['id'], unfinished['id']]}).status_code == 409
    mix = client.put('/api/models/mix', json={'profile_ids': [first['id'], second['id']], 'mode': 'in_turn'}).json()
    assert mix['mix']['chat'] == {'enabled': True, 'mode': 'in_turn', 'profile_ids': [first['id'], second['id']]}
    with app.state.database.connect(write=True) as connection:
        picked = [text_models.reply_config(connection) for _ in range(3)]
        assert [(item['model'], item['temperature']) for item in picked] == [('a/one', 0.2), ('b/two', 1.1), ('a/one', 0.2)]
        # Readiness checks and previews never move the turn on: they read the conversation's own profile.
        assert text_models.config_for(connection, 'chat')['profile_id'] == first['id']
    client.put('/api/models/mix', json={'profile_ids': [first['id'], second['id']], 'mode': 'random'})
    with app.state.database.connect(write=True) as connection:
        assert text_models.reply_config(connection, chooser=lambda rows: rows[-1])['profile_id'] == second['id']
    # Off, or down to one profile, the conversation's profile answers again.
    client.put('/api/models/mix', json={'profile_ids': [first['id'], second['id']], 'enabled': False})
    with app.state.database.connect(write=True) as connection:
        assert text_models.reply_config(connection, chooser=lambda rows: rows[-1])['profile_id'] == first['id']
    client.put('/api/models/mix', json={'profile_ids': [first['id'], second['id']]})
    client.delete(f"/api/models/profiles/{second['id']}")
    assert client.get('/api/models').json()['mix']['chat']['profile_ids'] == [first['id']]
    with app.state.database.connect(write=True) as connection:
        assert text_models.reply_config(connection)['profile_id'] == first['id']


@pytest.mark.parametrize('provider, address, answer', [
    ('anthropic', '/v1/models', httpx.Response(401)),
    ('google', '/v1beta/models', httpx.Response(400, json={'error': {'details': [{'reason': 'API_KEY_INVALID'}]}})),
    # These two list their models to anyone, so the key is asked about by itself.
    ('openrouter', '/api/v1/key', httpx.Response(401)),
    ('nanogpt', '/api/check-balance', httpx.Response(401))])
def test_a_wrong_key_is_said_plainly_beside_the_key_box(tmp_path, clock, monkeypatch, provider, address, answer):
    for name in ('ANTHROPIC', 'GEMINI', 'OPENROUTER', 'NANOGPT'):
        monkeypatch.delenv(f'{name}_API_KEY', raising=False)

    def handler(request):
        return answer if request.url.path == address else httpx.Response(200, json={'data': [{'id': 'a/model'}]})
    app = create_app(tmp_path / 'w' / 'companion.sqlite3', clock=clock, vault=MemoryVault(),
                     provider=ChatProvider(httpx.MockTransport(handler)), life_tasks=False)
    from fastapi.testclient import TestClient

    from companion.identity import CLIENT_HEADER
    with TestClient(app, headers={CLIENT_HEADER: 'workspace'}) as client:
        refused = client.post('/api/models/discover', json={'config': {'provider': provider}, 'api_key': 'wrong'})
        assert refused.json() == {'detail': "That key wasn’t accepted.", 'code': 'key'}
        missing = client.post('/api/models/discover', json={'config': {'provider': provider}})
        assert missing.json() == {'detail': 'Add your API key first.', 'code': 'key'}


def test_a_listed_price_comes_with_the_model():
    listed = model_detail('openrouter', {'id': 'a/b', 'pricing': {'prompt': '0.000002', 'completion': '0.00001'}})
    assert listed['price'] == [2, 10]
    assert 'price' not in model_detail('openrouter', {'id': 'auto', 'pricing': {'prompt': '-1', 'completion': '-1'}})
    assert 'price' not in model_detail('anthropic', {'id': 'claude'})
