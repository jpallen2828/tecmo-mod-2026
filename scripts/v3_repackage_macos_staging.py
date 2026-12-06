"""Build isolated diagnostic payload from a checked private Mac payload and rebuilt emulator.

This makes no release approval and does not modify its input files.
"""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    p = argparse.ArgumentParser()
    for name in ('bundle', 'manifest', 'mesen-app', 'dependencies', 'out'):
        p.add_argument('--' + name, type=Path, required=True)
    a = p.parse_args()
    old = json.loads(a.manifest.read_text())
    if digest(a.bundle.read_bytes()) != old['payload_sha256']:
        raise ValueError('Original payload hash does not match manifest')
    with zipfile.ZipFile(a.bundle) as z:
        names = z.namelist()
        if len(names) != len(set(names)) or set(names) != set(old['files']):
            raise ValueError('Original payload inventory differs')
        files = {name: z.read(name) for name in names}
    if any(digest(files[name]) != value for name, value in old['files'].items()):
        raise ValueError('Original payload contents do not match manifest')
    for name in old['runtime_inventory']:
        del files['runtime/' + name]
    runtime = a.mesen_app / 'Contents' / 'MacOS'
    inventory = {}
    for path in sorted(runtime.rglob('*')):
        if path.is_symlink():
            raise ValueError('Unexpected runtime symlink')
        if path.is_file():
            name = path.relative_to(runtime).as_posix()
            files['runtime/' + name] = path.read_bytes()
            inventory[name] = digest(files['runtime/' + name])
    dependencies = a.dependencies.read_bytes()
    if dependencies not in files['runtime/Mesen.dll']:
        raise ValueError('Dependency archive does not match Mesen.dll')
    with zipfile.ZipFile(a.dependencies) as z:
        for name in ('MesenCore.dylib', 'libSDL2-2.0.0.dylib', 'libHarfBuzzSharp.dylib', 'libSkiaSharp.dylib'):
            data = z.read(name)
            key = 'runtime/' + name
            if key in files and files[key] != data:
                raise ValueError('Conflicting dependency ' + name)
            files[key] = data
            inventory[name] = digest(data)
    a.out.mkdir(parents=True, exist_ok=False)
    bundle = a.out / 'private-payload.zip'
    with zipfile.ZipFile(bundle, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            z.writestr(info, data)
    old.update(payload_sha256=digest(bundle.read_bytes()), files={n: digest(v) for n, v in files.items()},
               runtime_inventory=inventory, emulator_sha256=inventory['Mesen'], online_protocol='tecmo-online-v3', online_endpoint='')
    (a.out / 'version-manifest.json').write_text(json.dumps(old, indent=2) + '\n')
    canonical = json.dumps(inventory, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')
    print(json.dumps({'executable': inventory['Mesen'], 'inventory': digest(canonical), 'entries': len(inventory)}))


if __name__ == '__main__':
    main()
