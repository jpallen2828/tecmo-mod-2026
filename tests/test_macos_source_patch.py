"""The pinned HD-pack source must reject the first out-of-range pixel."""
from pathlib import Path
import subprocess
import sys


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'macos_patch_mesence.py'


def test_nearby_tile_and_sprite_bounds_are_fixed_idempotently(tmp_path):
    controller = tmp_path / 'MacOS' / 'MacOSKeyManager.mm'
    controller.parent.mkdir()
    controller.write_bytes(b'\tif(@available(macOS 11.3, *)) {\r\n\t\tGCController.shouldMonitorBackgroundEvents = YES;\r\n\t}')
    conditions = tmp_path / 'Core' / 'NES' / 'HdPacks' / 'HdPackConditions.h'
    conditions.parent.mkdir(parents=True)
    old = b'pixelIndex > NesConstants::ScreenPixelCount'
    new = b'pixelIndex >= NesConstants::ScreenPixelCount'
    conditions.write_bytes(old + b'\n' + old)
    for _ in range(2):
        subprocess.run([sys.executable, str(SCRIPT), str(tmp_path)], check=True)
        assert conditions.read_bytes().count(new) == 2
        assert old not in conditions.read_bytes()


def test_unexpected_graphics_source_is_rejected(tmp_path):
    controller = tmp_path / 'MacOS' / 'MacOSKeyManager.mm'
    controller.parent.mkdir()
    controller.write_bytes(b'\tif(@available(macOS 11.3, *)) {\r\n\t\tGCController.shouldMonitorBackgroundEvents = YES;\r\n\t}')
    conditions = tmp_path / 'Core' / 'NES' / 'HdPacks' / 'HdPackConditions.h'
    conditions.parent.mkdir(parents=True)
    conditions.write_bytes(b'pixelIndex > NesConstants::ScreenPixelCount')
    result = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path)], capture_output=True)
    assert result.returncode != 0
    assert b'Unexpected Mesen graphics source' in result.stderr
