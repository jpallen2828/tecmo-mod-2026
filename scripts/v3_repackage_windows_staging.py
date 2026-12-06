"""Replace only the emulator in a checked private Windows staging payload."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    p = argparse.ArgumentParser()
    for name in ('bundle', 'manifest', 'emulator', 'out'):
        p.add_argument('--' + name, type=Path, required=True)
    a = p.parse_args()
    manifest = json.loads(a.manifest.read_text(encoding='utf8'))
    if digest(a.bundle.read_bytes()) != manifest['payload_sha256']:
        raise ValueError('Original payload hash differs')
    with zipfile.ZipFile(a.bundle) as z:
        names = z.namelist()
        if len(names) != len(set(names)) or set(names) != set(manifest['files']):
            raise ValueError('Original payload inventory differs')
        files = {name: z.read(name) for name in names}
    if any(digest(files[name]) != value for name, value in manifest['files'].items()):
        raise ValueError('Original payload content differs')
    if manifest['runtime_platform'] != 'windows-x64' or manifest['runtime_executable'] != 'Mesen.exe':
        raise ValueError('Unexpected runtime platform')
    files['runtime/Mesen.exe'] = a.emulator.read_bytes()
    manifest['emulator_sha256'] = digest(files['runtime/Mesen.exe'])
    manifest['runtime_inventory']['Mesen.exe'] = manifest['emulator_sha256']
    a.out.mkdir(parents=True, exist_ok=False)
    bundle = a.out / 'private-payload.zip'
    with zipfile.ZipFile(bundle, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            z.writestr(info, data)
    manifest.update(payload_sha256=digest(bundle.read_bytes()), files={name: digest(data) for name, data in files.items()}, online_endpoint='')
    (a.out / 'version-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf8')
    canonical = json.dumps(manifest['runtime_inventory'], sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')
    print(json.dumps({'executable': manifest['emulator_sha256'], 'inventory': digest(canonical)}))


if __name__ == '__main__':
    main()
