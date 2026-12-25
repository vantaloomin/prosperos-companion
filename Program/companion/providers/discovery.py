"""Normalize provider-reported model metadata; absent limits are never guessed.

Copied from prosperos-study server/providers/discovery.py at bbcbde4. Changes: no LM Studio native
model list.
"""
import httpx

from companion.errors import DomainError, require
from companion.providers.capabilities import EFFORTS
from companion.providers.discovery_errors import (
    address_hint,
    fetch_model_page,
    key_problem,
    key_refused,
    response_problem,
)
from companion.providers.requests import NEEDS_KEY, headers_for


def token_limit(*values):
    return next((value for value in values if type(value) is int and value > 0), None)


def model_detail(provider, item):
    identifier = item.get('id') or item.get('name')
    if not isinstance(identifier, str) or not identifier.strip():
        return None
    if provider == 'google':
        if 'generateContent' not in item.get('supportedGenerationMethods', []):
            return None
        identifier = identifier.removeprefix('models/')
    top = item.get('top_provider') if isinstance(item.get('top_provider'), dict) else {}
    context = token_limit(item.get('context_length'), item.get('max_model_len'), item.get('max_context_length'),
                          item.get('inputTokenLimit'), item.get('max_input_tokens'), top.get('context_length'))
    output = token_limit(item.get('outputTokenLimit'), item.get('max_output_tokens'),
                         item.get('max_tokens'), top.get('max_completion_tokens'))
    label = item.get('displayName') or item.get('display_name') or item.get('name') or identifier
    return {'id': identifier, 'name': str(label), 'context_tokens': context, 'max_output_tokens': output,
            'limit_source': 'provider' if context or output else 'unreported', **reported_capabilities(item),
            **reported_price(item)}


def reported_capabilities(item):
    result = {}
    supported = item.get('supported_parameters')
    if isinstance(supported, list):
        result['supported_parameters'] = [key for key in supported if isinstance(key, str)][:100]
    reasoning = item.get('reasoning')
    efforts = reasoning.get('supported_efforts') if isinstance(reasoning, dict) else None
    if isinstance(efforts, list):
        result['supported_efforts'] = [key for key in EFFORTS if key in efforts]
    return result


def reported_price(item):
    """Dollars per million tokens in and out, from services that list a price with each model (OpenRouter)."""
    pricing = item.get('pricing')
    try:
        price = [round(float(pricing[part]) * 1_000_000, 4) for part in ('prompt', 'completion')]
    except (TypeError, KeyError, ValueError):
        return {}
    return {'price': price} if min(price) >= 0 else {}


def page_parameters(provider, data):
    if provider == 'google' and data.get('nextPageToken'):
        return {'pageSize': 1000, 'pageToken': data['nextPageToken']}
    if provider == 'anthropic' and data.get('has_more'):
        require(bool(data.get('last_id')), 'The service returned an invalid model page.', 502)
        return {'limit': 1000, 'after_id': data['last_id']}
    return None


def rows_for(provider, data):
    if provider == 'kobold':
        return [{'id': data.get('result')}]
    rows = data.get('models' if provider == 'google' else 'data')
    require(isinstance(rows, list), 'The service returned an invalid model list.', 502)
    return rows


def require_test_key(config, key):
    if config['provider'] in NEEDS_KEY and not key:
        raise DomainError('Add your API key first.', 409, 'key')


async def check_open_list_key(client, config, key):
    """OpenRouter and NanoGPT list their models to anyone, so a wrong key would pass the test and fail in the first
    reply. Each is asked about the key itself first; only a refusal counts, never an outage."""
    if config['provider'] == 'openrouter':
        ask = client.build_request('GET', f"{config['base_url'].rstrip('/')}/key",
                                   headers={'Authorization': f'Bearer {key}'})
    elif config['provider'] == 'nanogpt':
        ask = client.build_request('POST', 'https://nano-gpt.com/api/check-balance', headers={'x-api-key': key or ''})
    else:
        return
    try:
        response = await client.send(ask)
    except httpx.RequestError:
        return  # The model list right after says what is wrong with the connection.
    if key_refused(response):
        raise key_problem(config)


async def discover_models(client, config, key):
    provider = config['provider']
    params = {'pageSize': 1000} if provider == 'google' else {}
    models = {}
    for _ in range(20):
        response, data = await fetch_model_page(client, config, headers_for(config, key), params)
        try:
            add_models(models, provider, rows_for(provider, data))
            params = page_parameters(provider, data)
        except DomainError as error:
            raise response_problem(config, response, error.message, address_hint(config)) from error
        if not params:
            break
    return {'available': True, 'models': list(models), 'model_details': list(models.values()), 'generated': False,
            'note': discovery_note(models, params)}


def discovery_note(models, more_pages):
    if more_pages:
        return 'Model list is incomplete; enter an ID manually if needed.'
    if not models:
        return ('Connected, but the service returned no usable models. Load or enable a text-generation model '
                'in the service, then test again, or enter its ID manually.')
    return 'Connection checked without generating text. Unreported limits remain manual.'


def add_models(models, provider, rows):
    for item in rows:
        if isinstance(item, dict):
            detail = model_detail(provider, item)
            if detail:
                models[detail['id']] = detail
