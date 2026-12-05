from app.phase11.ui import initial_window_size

def test_default_window_is_taller_on_large_display():
    assert initial_window_size(3840,2160)==(1440,1120)

def test_default_window_fits_common_smaller_displays():
    assert initial_window_size(1920,1080)==(1440,1000)
    assert initial_window_size(1280,720)==(1200,640)
