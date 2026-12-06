"""Strict compatibility primitives for a future versioned netplay rollout.

This module is not wired to the v2 service. Callers must supply an explicit,
reviewed allowlist of complete emulator runtime identities before use.
"""
from __future__ import annotations
import hashlib
from pathlib import Path
from .protocol import HASH_FIELDS, IDENTITIES, canonical

PROTOCOL_V3='tecmo-online-v3'
PLATFORMS=frozenset(('windows-x64','macos-x64','macos-arm64'))
V3_FIELDS=frozenset(IDENTITIES)|{'platform','runtime_sha256'}
# Individual runtime pins and explicit cross-platform pairs are maintained
# separately; a pin alone does not imply compatibility with another build.
APPROVED_RUNTIMES={
    'windows-x64':frozenset({(
        '11157893f2a95a68605dc0622dbc6566168c6da7e4c37cd3534a3c7b1d7b33da',
        'fbb388ef67462f646a1dde06a2549561a6085e0027f7f5ffc9ebcaa2715614c1',
    ),(
        '7dce78b4ff603f895c529676650fdda90c21ac8651f4bab25e7fe72edcfdbcbc',
        '7a7069debf54cbaae5930ec018abaa2c5af05ae3210e3de0e5e4626f7b4c407b',
    )}),
    # The transferred private Mac candidate inventory was independently
    # verified. Individual pinning does not approve any cross-platform pair.
    'macos-x64':frozenset({(
        'a6c4872e4471e4dc09115f3f86d57362ef37e233384f100ffc566fc1e3e25a96',
        '92f8c3bd1d9cdee349d04789db99d2deca28837f7b738a8633ec9f80c77735cb',
    ),(
        'a6c4872e4471e4dc09115f3f86d57362ef37e233384f100ffc566fc1e3e25a96',
        'c41dc0937a89e191ed753a2fbe3118692e526cf29324694e4eaf33af492c3569',
    )}),
    # The owner confirmed a real match, and the exact pair also produced
    # matching frame hashes through the isolated Windows/Mac staging relay.
    '__combinations__':frozenset({frozenset((
        ('windows-x64','7dce78b4ff603f895c529676650fdda90c21ac8651f4bab25e7fe72edcfdbcbc','7a7069debf54cbaae5930ec018abaa2c5af05ae3210e3de0e5e4626f7b4c407b'),
        ('macos-x64','a6c4872e4471e4dc09115f3f86d57362ef37e233384f100ffc566fc1e3e25a96','c41dc0937a89e191ed753a2fbe3118692e526cf29324694e4eaf33af492c3569'),
    ))}),
}

def runtime_identity(inventory):
    """Hash a verified name-to-SHA256 emulator runtime inventory."""
    if not isinstance(inventory,dict) or not inventory:raise ValueError('Empty emulator runtime inventory')
    for name,value in inventory.items():
        if not isinstance(name,str) or not name or name.startswith('/') or '\\' in name or any(p in ('','.','..') for p in name.split('/')):
            raise ValueError('Invalid runtime path')
        if not isinstance(value,str) or len(value)!=64 or any(c not in '0123456789abcdef' for c in value):raise ValueError('Invalid runtime hash')
    return hashlib.sha256(canonical(inventory).encode('ascii')).hexdigest()

def validate_v3(identity,approved):
    if not isinstance(identity,dict) or set(identity)!=V3_FIELDS:raise ValueError('Invalid v3 identity fields')
    for key,value in identity.items():
        if not isinstance(value,str) or not value or len(value)>80:raise ValueError('Invalid identity value')
        if key in HASH_FIELDS or key=='runtime_sha256':
            if len(value)!=64 or any(c not in '0123456789abcdef' for c in value):raise ValueError('Invalid hash')
    if identity['protocol_version']!=PROTOCOL_V3 or identity['platform'] not in PLATFORMS:raise ValueError('Unsupported protocol or platform')
    # Both executable and full runtime are explicitly approved as a pair.
    pair=(identity['emulator_sha256'],identity['runtime_sha256'])
    if pair not in approved.get(identity['platform'],frozenset()):raise ValueError('Unapproved platform runtime')
    return dict(identity)

def verify_runtime(root,inventory,expected):
    """Verify every declared immutable file before using its inventory hash."""
    if runtime_identity(inventory)!=expected:raise ValueError('Runtime inventory identity differs')
    root=Path(root).resolve()
    for name,sha in inventory.items():
        path=root.joinpath(*name.split('/'))
        if any(p.is_symlink() for p in (path,*path.parents) if p!=root and root in p.parents):
            raise ValueError('Symlink in runtime path')
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=sha:
            raise ValueError('Runtime file identity differs: '+name)
    return expected

def compatible_v3(left,right,approved):
    a=validate_v3(left,approved);b=validate_v3(right,approved)
    platform_fields={'platform','runtime_sha256','emulator_sha256'}
    def build(identity):return (identity['platform'],identity['emulator_sha256'],identity['runtime_sha256'])
    first,second=build(a),build(b)
    # A reviewed individual runtime does not imply it is deterministic with
    # every other reviewed runtime. Different builds need a reviewed pair.
    if first!=second and frozenset((first,second)) not in approved.get('__combinations__',frozenset()):return False
    return all(a[k]==b[k] for k in V3_FIELDS-platform_fields)

def compatible_configurations_v3(left,right,approved):
    """Permit only the validated platform-specific identity fields to differ."""
    if not isinstance(left,dict) or not isinstance(right,dict):return False
    a=left.get('online_identity');b=right.get('online_identity')
    if not compatible_v3(a,b,approved):return False
    if left.get('emulator_sha256')!=a['emulator_sha256'] or right.get('emulator_sha256')!=b['emulator_sha256']:return False
    def shared(config):
        result=dict(config);identity=dict(result.pop('online_identity'))
        result.pop('emulator_sha256',None)
        for key in ('platform','runtime_sha256','emulator_sha256'):identity.pop(key)
        result['online_identity']=identity
        return result
    return shared(left)==shared(right)
