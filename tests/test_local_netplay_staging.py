import pytest
from app.phase13.local_staging import validate_local_staging, STAGING_POLICY


def test_local_staging_requires_private_nonrelease_and_loopback():
    manifest = dict(local_staging_only=True, profile='private', release_eligible=False,
                    online_protocol='tecmo-online-v3', online_endpoint='ws://127.0.0.1:18767')
    assert validate_local_staging(manifest) is STAGING_POLICY
    for field, value in [('profile', 'public'), ('release_eligible', True),
                         ('online_protocol', 'tecmo-online-v2'), ('online_endpoint', 'ws://example.com:18767'),
                         ('online_endpoint', 'wss://example.com'), ('online_endpoint', 'ws://127.0.0.1:18767/?token=x')]:
        with pytest.raises(ValueError):
            validate_local_staging(dict(manifest, **{field: value}))


def test_staging_runtime_paths_separate_equal_executables_with_different_libraries(tmp_path):
    from app.phase11.core import runtime_for_manifest
    base = {'local_staging_only':True, 'online_protocol':'tecmo-online-v3', 'emulator_sha256':'a'*64}
    one = dict(base, runtime_inventory={'Mesen':'a'*64, 'Mesen.dll':'b'*64})
    two = dict(base, runtime_inventory={'Mesen':'a'*64, 'Mesen.dll':'c'*64})
    assert runtime_for_manifest(tmp_path, one) != runtime_for_manifest(tmp_path, two)
    assert runtime_for_manifest(tmp_path, dict(one, local_staging_only=False)) != runtime_for_manifest(tmp_path, dict(two, local_staging_only=False))
    assert runtime_for_manifest(tmp_path, dict(base, online_protocol='tecmo-online-v2')) == tmp_path/'runtime'/('mesen-2.2.1-'+'a'*64)


def test_confirmed_staging_pair_is_in_reviewed_service_policy():
    from app.phase13.compatibility_v3 import APPROVED_RUNTIMES
    from app.phase13.local_staging import MAC, WINDOWS
    assert WINDOWS[1:] in APPROVED_RUNTIMES['windows-x64']
    assert MAC[1:] in APPROVED_RUNTIMES['macos-x64']
    assert frozenset((WINDOWS, MAC)) in APPROVED_RUNTIMES['__combinations__']
