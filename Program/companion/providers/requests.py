"""Request bodies for each provider's own API.

Adapted from prosperos-study server/providers/requests.py at bbcbde4. Changes: requests carry the
Companion's conversation (a system text and alternating messages) instead of one prompt and one
input, and the LM Studio native protocol is not offered.
"""
import re
from urllib.parse import quote

from companion.errors import require
from companion.prompt_pieces import pieces
from companion.providers.capabilities import SAMPLING, request_reasoning
from companion.providers.config import NEEDS_KEY

# Anthropic and Gemini require the conversation to open with the user's turn.
OPENING = '(The conversation so far.)'


def headers_for(config: dict, key: str | None) -> dict:
    headers = {'Content-Type': 'application/json'}
    if config['provider'] == 'anthropic':
        headers.update({'x-api-key': key or '', 'anthropic-version': '2023-06-01'})
    elif config['provider'] == 'google':
        headers['x-goog-api-key'] = key or ''
    elif key:
        headers['Authorization'] = f'Bearer {key}'
    return headers


def data_url(part: dict) -> str:
    return f"data:{part['media_type']};base64,{part['data']}"


# A message's content is text, or a list of text and image parts (companion/pictures.py) in each API's form.
PARTS = {
    'openai': lambda part: {'type': 'input_text', 'text': part['text']} if part['type'] == 'text'
    else {'type': 'input_image', 'image_url': data_url(part)},
    'anthropic': lambda part: {'type': 'text', 'text': part['text']} if part['type'] == 'text'
    else {'type': 'image', 'source': {'type': 'base64', 'media_type': part['media_type'], 'data': part['data']}},
    'chat': lambda part: {'type': 'text', 'text': part['text']} if part['type'] == 'text'
    else {'type': 'image_url', 'image_url': {'url': data_url(part)}},
    'google': lambda part: {'text': part['text']} if part['type'] == 'text'
    else {'inline_data': {'mime_type': part['media_type'], 'data': part['data']}},
}


def content_for(api: str, content):
    return content if isinstance(content, str) else [PARTS[api](part) for part in content]


# Anthropic caches only what a request marks: the system prompt, and the conversation up to the message being
# answered, which the next reply starts with too (the app sends what changes per reply with that message).
CACHED = {'type': 'ephemeral'}
# A companion's own prompt is kept for an hour instead of five minutes, since people leave a chat and come back. It
# costs more to write, which pays only together with the cut in pieces (a tester's 235 replies, 2026-12-24).
KEPT = {'type': 'ephemeral', 'ttl': '1h'}


def marked(content, api: str) -> list:
    parts = [PARTS[api]({'type': 'text', 'text': content})] if isinstance(content, str) else list(content)
    return [*parts[:-1], {**parts[-1], 'cache_control': CACHED}] if parts else parts


def marked_system(system: str, api: str) -> list:
    """The system prompt with a mark at the end of each of its pieces (companion/prompt_pieces.py)."""
    cut = pieces(system)
    if len(cut) == 1:
        return marked(system, api)
    return [{**PARTS[api]({'type': 'text', 'text': piece}), 'cache_control': KEPT} for piece in cut]


def cache_marks(turns: list[dict], api: str) -> list[dict]:
    """The turn before the latest one marked as the end of the cacheable part."""
    if len(turns) < 2:
        return turns
    return [*turns[:-2], {**turns[-2], 'content': marked(turns[-2]['content'], api)}, turns[-1]]


def explicit_cache(config: dict) -> bool:
    """Claude needs marks to cache; other models on OpenRouter cache on their own."""
    return config['provider'] == 'anthropic' or (config['provider'] == 'openrouter'
                                                 and str(config.get('model', '')).startswith('anthropic/'))


def sampling(config: dict) -> dict:
    return {key: config[key] for key in SAMPLING[config['provider']] if config.get(key) is not None}


def alternating(messages: list[dict]) -> list[dict]:
    """Merge consecutive turns by the same speaker and open with the user's turn."""
    result = []
    for message in messages:
        if result and result[-1]['role'] == message['role'] and isinstance(message['content'], str) \
                and isinstance(result[-1]['content'], str):
            result[-1] = {'role': message['role'], 'content': result[-1]['content'] + '\n\n' + message['content']}
        else:
            result.append({'role': message['role'], 'content': message['content']})
    if not result or result[0]['role'] != 'user':
        result.insert(0, {'role': 'user', 'content': OPENING})
    return result


def transcript(system: str, messages: list[dict]) -> str:
    """One prompt for adapters without a message format (Kobold, Codex CLI)."""
    turns = [f"{'User' if message['role'] == 'user' else 'Assistant'}: {message['content']}" for message in messages]
    return '\n\n'.join([system, *turns, 'Assistant:'])


# From GPT-5.6 on, OpenAI keeps the instructions and everything up to the newest message, or up to the marks a request
# sets, and charges for what it writes. The newest message carries notes that change every time, so without marks the
# conversation was written again for every reply and never read back. Marks go on parts of messages, never in
# `instructions`; older models refuse them.
OPENAI_MARKS_FROM = (5, 6)
OPENAI_MODEL = re.compile(r'gpt-(\d+)(?:\.(\d+))?(?![\d.])')
BREAKPOINT = {'prompt_cache_breakpoint': {'mode': 'explicit'}}
# How many of the user's turns before the latest one are marked: the one the last request wrote up to, and the next.
MARKED_TURNS = 2


def openai_marks(model: str) -> bool:
    found = OPENAI_MODEL.match(model)
    return bool(found) and (int(found[1]), int(found[2] or 0)) >= OPENAI_MARKS_FROM


def openai_marked(system: str, turns: list[dict]) -> dict:
    """The prompt as a developer message, marked at the end of each of its pieces, and the conversation marked at the
    user's turns before the latest one."""
    text = PARTS['openai']
    opening = {'role': 'developer', 'content': [{**text({'type': 'text', 'text': piece}), **BREAKPOINT}
                                                for piece in pieces(system)]}
    said = [index for index, turn in enumerate(turns[:-1]) if turn['role'] == 'user'][-MARKED_TURNS:]
    turns = list(turns)
    for index in said:
        content = turns[index]['content']
        parts = [text({'type': 'text', 'text': content})] if isinstance(content, str) else content
        turns[index] = {**turns[index], 'content': [*parts[:-1], {**parts[-1], **BREAKPOINT}]}
    return {'input': [opening, *turns], 'prompt_cache_options': {'mode': 'explicit'}}


def openai_request(config: dict, system: str, messages: list[dict]) -> tuple[str, dict]:
    turns = [{'role': message['role'], 'content': content_for('openai', message['content'])} for message in messages]
    prompt = openai_marked(system, turns) if openai_marks(config['model']) else {'instructions': system, 'input': turns}
    body = {'model': config['model'], **prompt,
            'max_output_tokens': config['max_output_tokens'], 'store': False, 'stream': True, **sampling(config)}
    if config.get('reasoning_effort'):
        body['reasoning'] = {'effort': config['reasoning_effort']}
    if config.get('response_verbosity'):
        body['text'] = {'verbosity': config['response_verbosity']}
    return '/responses', body


def anthropic_request(config: dict, system: str, messages: list[dict]) -> tuple[str, dict]:
    turns = [{**turn, 'content': content_for('anthropic', turn['content'])} for turn in alternating(messages)]
    body = {'model': config['model'], 'system': marked_system(system, 'anthropic'),
            'messages': cache_marks(turns, 'anthropic'),
            'max_tokens': config['max_output_tokens'], 'stream': True, **sampling(config)}
    mode = config.get('thinking_mode')
    if mode:
        body['thinking'] = {'type': {'off': 'disabled', 'budget': 'enabled', 'adaptive': 'adaptive'}[mode]}
        if mode == 'budget':
            body['thinking']['budget_tokens'] = config['thinking_budget_tokens']
    if config.get('reasoning_effort'):
        body['output_config'] = {'effort': config['reasoning_effort']}
    return '/messages', body


def chat_request(config: dict, system: str, messages: list[dict]) -> tuple[str, dict]:
    turns = [{**message, 'content': content_for('chat', message['content'])} for message in messages]
    opening = {'role': 'system', 'content': system}
    if explicit_cache(config):
        turns, opening = cache_marks(turns, 'chat'), {**opening, 'content': marked_system(system, 'chat')}
    body = {'model': config['model'], 'messages': [opening, *turns],
            config.get('output_token_parameter', 'max_tokens'): config['max_output_tokens'],
            'stream': True, **sampling(config)}
    if config['provider'] == 'openrouter':
        body['provider'] = {'allow_fallbacks': False, 'require_parameters': True}
        if reasoning := request_reasoning(config):
            body['reasoning'] = reasoning
    elif config.get('reasoning_effort'):
        body['reasoning_effort'] = config['reasoning_effort']
    if config.get('compatible_thinking') is not None:
        body['chat_template_kwargs'] = {'enable_thinking': config['compatible_thinking']}
    if config['provider'] in {'openrouter', 'nanogpt', 'local', 'compatible'}:
        body['stream_options'] = {'include_usage': True}
    return '/chat/completions', body


def kobold_request(config: dict, system: str, messages: list[dict]) -> tuple[str, dict]:
    options = sampling(config)
    if 'repetition_penalty' in options:
        options['rep_pen'] = options.pop('repetition_penalty')
    return '/generate', {'prompt': transcript(system, messages), 'max_length': config['max_output_tokens'],
                         'max_context_length': config['context_tokens'], **options}


def google_request(config: dict, system: str, messages: list[dict]) -> tuple[str, dict]:
    model = quote(config['model'].removeprefix('models/'), safe='')
    options = {'maxOutputTokens': config['max_output_tokens'], **sampling(config)}
    for source, target in [('top_p', 'topP'), ('top_k', 'topK')]:
        if source in options:
            options[target] = options.pop(source)
    if config.get('thinking_mode'):
        options['thinkingConfig'] = {'thinkingBudget': 0 if config['thinking_mode'] == 'off'
                                     else config['thinking_budget_tokens']}
    elif config.get('reasoning_effort'):
        options['thinkingConfig'] = {'thinkingLevel': config['reasoning_effort']}
    contents = [{'role': 'user' if message['role'] == 'user' else 'model',
                 'parts': [{'text': message['content']}] if isinstance(message['content'], str)
                 else content_for('google', message['content'])} for message in alternating(messages)]
    return f'/models/{model}:streamGenerateContent?alt=sse', {
        'systemInstruction': {'parts': [{'text': system}]}, 'contents': contents, 'generationConfig': options}


REQUESTS = {'openai': openai_request, 'anthropic': anthropic_request, 'openrouter': chat_request,
            'nanogpt': chat_request, 'local': chat_request, 'compatible': chat_request,
            'kobold': kobold_request, 'google': google_request}


def validate_key(provider: str, key: str | None):
    if provider in NEEDS_KEY:
        require(bool(key), 'This model profile needs an API key. Add it in Settings > Models or set the '
                'provider environment variable.', 409)
