"""Administrator-owned API-to-person identity binding; no model-facing writer."""
import hashlib
import json


def validate(value):
    if not isinstance(value, dict) or set(value) != {'version', 'api_owner'} or value['version'] != 1:
        raise ValueError('Invalid identity binding')
    owner = value['api_owner']
    if not isinstance(owner, dict) or set(owner) != {'platform', 'sender_id'}:
        raise ValueError('Invalid identity owner')
    for key in ('platform', 'sender_id'):
        text = owner[key]
        if not isinstance(text, str) or not text.strip() or len(text) > 200 or any(ord(c) < 32 for c in text):
            raise ValueError('Invalid identity owner')
    if owner['platform'] in {'api_server', 'unknown'}:
        raise ValueError('API binding must name an existing personal identity')
    return value


def resolve(state_root, kwargs, private_scope):
    # API authentication belongs to Hermes. The canonical gateway binds its
    # authenticated API actor as api_server/api/dm. Legacy unbound API calls fail closed.
    if (str(kwargs.get('platform') or '') != 'api_server' or kwargs.get('sender_id') != 'api'
            or private_scope is None or private_scope[:2] != ('api_server', 'api')):
        return None
    path = state_root / 'identity-bindings.json'
    try:
        with path.open('rb') as stream:
            body = stream.read(65537)
    except FileNotFoundError:
        return None
    if len(body) > 65536:
        raise ValueError('Invalid identity binding')
    value = validate(json.loads(body))
    owner = value['api_owner']
    return hashlib.sha256(f"{owner['platform']}:{owner['sender_id']}".encode()).hexdigest()[:24]
