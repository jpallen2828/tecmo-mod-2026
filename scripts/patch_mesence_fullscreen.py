"""Apply the checked fullscreen-exit patch to a disposable MesenCE source tree."""
from pathlib import Path
import sys

root = Path(sys.argv[1])


def replace_once(path, old, new):
    path = root / path
    data = path.read_bytes()
    newline = b'\r\n' if b'\r\n' in data else b'\n'
    old, new = old.replace(b'\n', newline), new.replace(b'\n', newline)
    if data.count(new) == 1:
        return
    if data.count(old) != 1:
        raise SystemExit('Unexpected MesenCE source in ' + str(path))
    path.write_bytes(data.replace(old, new, 1))


replace_once('UI/Utilities/CommandLineHelper.cs',
    b'\t\tif(Fullscreen) {\n\t\t\twnd.ToggleFullscreen();\n\t\t}',
    b'\t\tif(Fullscreen) {\n\t\t\twnd.ToggleFullscreen();\n\t\t\tFullscreen = false; // This startup request must not recur on later loads.\n\t\t}')

replace_once('UI/Windows/MainWindow.axaml.cs',
    b'\t\tprivate void OnPreviewKeyDown(object? sender, KeyEventArgs e)\n\t\t{\n',
    b'\t\tprivate void OnPreviewKeyDown(object? sender, KeyEventArgs e)\n\t\t{\n'
    b'\t\t\tif(e.Key == Key.Escape && e.KeyModifiers == KeyModifiers.None && WindowState == WindowState.FullScreen) {\n'
    b'\t\t\t\tToggleFullscreen();\n\t\t\t\te.Handled = true;\n\t\t\t\treturn;\n\t\t\t}\n')

replace_once('UI/Utilities/MouseManager.cs',
    b'\t\tprivate DateTime _lastMouseMove = DateTime.Now;\n',
    b'\t\tprivate DateTime _lastMouseMove = DateTime.Now;\n'
    b'\t\tprivate bool _tecmoLeftDown;\n'
    b'\t\tprivate DateTime _tecmoLastClick = DateTime.MinValue;\n'
    b'\t\tprivate PixelPoint _tecmoLastClickPosition;\n')

if b'windowScreenRect.Contains(mousePos)' not in (root / 'UI/Utilities/MouseManager.cs').read_bytes():
 replace_once('UI/Utilities/MouseManager.cs',
    b'\t\t\tPixelPoint mousePos = new PixelPoint(mouseState.XPosition, mouseState.YPosition);\n\n'
    b'\t\t\tif(_wnd.IsActive && (_mainMenu.IsPointerOver',
    b'\t\t\tPixelPoint mousePos = new PixelPoint(mouseState.XPosition, mouseState.YPosition);\n'
    b'\t\t\tbool newLeftClick = mouseState.LeftButton && !_tecmoLeftDown;\n'
    b'\t\t\t_tecmoLeftDown = mouseState.LeftButton;\n'
    b'\t\t\tif(_wnd.WindowState != WindowState.FullScreen) {\n'
    b'\t\t\t\t_tecmoLastClick = DateTime.MinValue;\n'
    b'\t\t\t} else if(newLeftClick && _wnd.IsActive && rendererScreenRect.Contains(mousePos) && !IsPointerInMenu()) {\n'
    b'\t\t\t\tDateTime now = DateTime.UtcNow;\n'
    b'\t\t\t\tif((now - _tecmoLastClick).TotalMilliseconds <= 500 && Math.Abs(mousePos.X - _tecmoLastClickPosition.X) <= 8 && Math.Abs(mousePos.Y - _tecmoLastClickPosition.Y) <= 8) {\n'
    b'\t\t\t\t\t_tecmoLastClick = DateTime.MinValue;\n'
    b'\t\t\t\t\t_wnd.ToggleFullscreen();\n'
    b'\t\t\t\t} else {\n'
    b'\t\t\t\t\t_tecmoLastClick = now;\n'
    b'\t\t\t\t\t_tecmoLastClickPosition = mousePos;\n'
    b'\t\t\t\t}\n'
    b'\t\t\t}\n\n'
    b'\t\t\tif(_wnd.IsActive && (_mainMenu.IsPointerOver')

replace_once('UI/Utilities/MouseManager.cs',
    b'\t\t\tbool newLeftClick = mouseState.LeftButton && !_tecmoLeftDown;\n',
    b'\t\t\tPixelRect windowScreenRect = new PixelRect(_wnd.PointToScreen(new Point()), PixelSize.FromSize(_wnd.ClientSize, LayoutHelper.GetLayoutScale(_wnd) / InputApi.GetPixelScale()));\n'
    b'\t\t\tbool newLeftClick = mouseState.LeftButton && !_tecmoLeftDown;\n')
replace_once('UI/Utilities/MouseManager.cs',
    b'newLeftClick && _wnd.IsActive && rendererScreenRect.Contains(mousePos) && !IsPointerInMenu()',
    b'newLeftClick && _wnd.IsActive && windowScreenRect.Contains(mousePos) && !IsPointerInMenu()')
