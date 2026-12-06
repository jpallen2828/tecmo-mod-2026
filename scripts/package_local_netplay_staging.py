"""Create a private, loopback-only GUI candidate for hands-on staging."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.phase13.compatibility_v3 import runtime_identity
from app.phase13.local_staging import MAC, WINDOWS, validate_local_staging


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    p = argparse.ArgumentParser()
    for name in ('bundle', 'manifest', 'out'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--port', type=int, required=True)
    a = p.parse_args()
    platform = 'windows-x64' if sys.platform == 'win32' else 'macos-x64' if sys.platform == 'darwin' and os.uname().machine == 'x86_64' else None
    expected = WINDOWS if platform == 'windows-x64' else MAC if platform == 'macos-x64' else None
    if expected is None:
        raise ValueError('Unsupported staging platform')
    manifest = json.loads(a.manifest.read_text(encoding='utf8'))
    if sha(a.bundle.read_bytes()) != manifest['payload_sha256']:
        raise ValueError('Payload checksum differs')
    with zipfile.ZipFile(a.bundle) as z:
        names = z.namelist()
        if len(names) != len(set(names)) or set(names) != set(manifest['files']):
            raise ValueError('Payload inventory differs')
        for name in names:
            if sha(z.read(name)) != manifest['files'][name]:
                raise ValueError('Payload file differs: ' + name)
    runtime = manifest['runtime_inventory']
    for name, value in runtime.items():
        if manifest['files'].get('runtime/' + name) != value:
            raise ValueError('Runtime inventory differs from payload')
    actual = (manifest['runtime_platform'], manifest['emulator_sha256'], runtime_identity(runtime))
    if actual != expected or runtime.get(manifest['runtime_executable']) != expected[1]:
        raise ValueError('Payload is not the verified staging runtime')
    manifest.update(online_protocol='tecmo-online-v3', online_endpoint=f'ws://127.0.0.1:{a.port}', local_staging_only=True, release_eligible=False)
    validate_local_staging(manifest)
    a.out = a.out.resolve()
    a.out.mkdir(parents=True, exist_ok=False)
    inputs = a.out / 'inputs'
    inputs.mkdir()
    (inputs / 'version-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf8')
    (a.out / 'LOCAL-STAGING-ONLY.txt').write_text('Private loopback staging build. Not for release or production use.\n', encoding='utf8')
    ui = ROOT / 'assets' / 'phase14'
    for name, expected_hash in manifest['frontend_assets'].items():
        if sha((ui / name).read_bytes()) != expected_hash:
            raise ValueError('Frontend asset differs: ' + name)
    sep = ';' if platform == 'windows-x64' else ':'
    cmd = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--windowed', '--onefile' if platform == 'windows-x64' else '--onedir', '--name', 'Tecmo Mod 2026 STAGING', '--distpath', str(a.out / 'dist'), '--workpath', str(a.out / 'work'), '--specpath', str(a.out), '--paths', str(ROOT), '--add-data', str(a.bundle.resolve()) + sep + '.', '--add-data', str(inputs / 'version-manifest.json') + sep + '.']
    if platform == 'windows-x64':
        cmd += ['--icon', str(ui / 'app.ico'), '--add-data', str(ui / 'app.ico') + sep + '.']
    else:
        from PIL import Image
        Image.open(ui / 'app.ico').save(inputs / 'app.icns', format='ICNS')
        cmd += ['--icon', str(inputs / 'app.icns'), '--osx-bundle-identifier', 'com.tecmomod.tecmo2026.staging']
    for name in ('emblem-512.png', 'helmets', 'plays', 'sounds'):
        cmd += ['--add-data', str(ui / name) + sep + ('phase14' if name.endswith('.png') else 'phase14/' + name)]
    cmd.append(str(ROOT / 'scripts' / 'phase11_entry.py'))
    subprocess.run(cmd, cwd=ROOT, check=True)
    if platform == 'macos-x64':
        app = a.out / 'dist' / 'Tecmo Mod 2026 STAGING.app'
        subprocess.run(['codesign', '--force', '--deep', '--sign', '-', str(app)], check=True)
        subprocess.run(['codesign', '--verify', '--deep', '--strict', str(app)], check=True)
        subprocess.run(['ditto', '-c', '-k', '--sequesterRsrc', '--keepParent', str(app), str(a.out / 'Tecmo-Mac-LOCAL-STAGING.zip')], check=True)
        print('Local staging app:', app)
    else:
        print('Local staging executable:', a.out / 'dist' / 'Tecmo Mod 2026 STAGING.exe')


if __name__ == '__main__':
    main()
