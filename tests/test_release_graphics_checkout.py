import hashlib
import pytest
from scripts.phase15_prepare_release import verified_graphics_bytes

def test_checked_crlf_asset_is_restored_from_lf_checkout(tmp_path):
    path=tmp_path/'hires.txt';path.write_bytes(b'first\nsecond\n')
    expected=hashlib.sha256(b'first\r\nsecond\r\n').hexdigest()
    assert verified_graphics_bytes(path,expected)==b'first\r\nsecond\r\n'
    path.write_bytes(b'changed\n')
    with pytest.raises(ValueError):verified_graphics_bytes(path,expected)
