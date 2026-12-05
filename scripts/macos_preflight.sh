#!/bin/sh
# Read-only macOS build-environment check. No windows or privileged changes.
set -u
if [ "$(uname -s)" != Darwin ]; then echo 'This check requires macOS.' >&2; exit 2; fi
printf 'Architecture: '; uname -m
printf 'macOS: '; sw_vers -productVersion
printf 'Xcode developer directory: '; xcode-select -p 2>/dev/null || echo 'not installed'
for command in git clang make python3 dotnet brew pkg-config; do
 if command -v "$command" >/dev/null 2>&1; then printf '%s: %s\n' "$command" "$(command -v "$command")"; else printf '%s: unavailable\n' "$command"; fi
done
if command -v clang >/dev/null 2>&1; then clang --version | head -n 1; fi
if command -v python3 >/dev/null 2>&1; then python3 -c 'import sys; print("Python:",sys.version.split()[0]); import tkinter; print("Tk:", tkinter.Tcl().eval("info patchlevel"))' || echo 'Python/Tk import unavailable'; fi
if command -v dotnet >/dev/null 2>&1; then dotnet --version || true; fi
if command -v pkg-config >/dev/null 2>&1 && pkg-config --exists sdl2; then printf 'SDL2: '; pkg-config --modversion sdl2; else echo 'SDL2 pkg-config entry: unavailable'; fi
