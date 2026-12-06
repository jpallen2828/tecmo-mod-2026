"""Explicitly local, private test policy; this is not a production allowlist."""
from .bridge import validate_endpoint

WINDOWS = ('windows-x64', '7dce78b4ff603f895c529676650fdda90c21ac8651f4bab25e7fe72edcfdbcbc', '7a7069debf54cbaae5930ec018abaa2c5af05ae3210e3de0e5e4626f7b4c407b')
MAC = ('macos-x64', 'a6c4872e4471e4dc09115f3f86d57362ef37e233384f100ffc566fc1e3e25a96', 'c41dc0937a89e191ed753a2fbe3118692e526cf29324694e4eaf33af492c3569')
STAGING_POLICY = {WINDOWS[0]: {WINDOWS[1:]}, MAC[0]: {MAC[1:]}, '__combinations__': {frozenset((WINDOWS, MAC))}}


def validate_local_staging(manifest):
    """Only a private staging build can use the local test policy and endpoint."""
    from urllib.parse import urlsplit
    if manifest.get('local_staging_only') is not True or manifest.get('profile') != 'private' or manifest.get('release_eligible') is not False or manifest.get('online_protocol') != 'tecmo-online-v3':
        raise ValueError('Invalid local staging manifest')
    endpoint = manifest.get('online_endpoint')
    if not isinstance(endpoint, str):
        raise ValueError('Missing local staging endpoint')
    validate_endpoint(endpoint, allow_local_insecure=True)
    parsed = urlsplit(endpoint)
    if parsed.scheme != 'ws' or parsed.hostname != '127.0.0.1' or not parsed.port or parsed.path not in ('', '/') or parsed.query:
        raise ValueError('Staging endpoint must use local loopback')
    return STAGING_POLICY
