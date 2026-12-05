#!/bin/sh
# Build a disposable MesenCE source tree with SDL beside its extracted core.
set -eu
if [ "$(uname -s)" != Darwin ] || [ "$#" -ne 1 ]; then
    echo 'Usage: macos_build_mesence.sh /path/to/mesence-source' >&2
    exit 2
fi
source_dir=$(cd "$1" && pwd)
for tool in clang++ make dotnet sdl2-config otool install_name_tool; do
    command -v "$tool" >/dev/null 2>&1 || { echo "Missing required tool: $tool" >&2; exit 1; }
done
[ -f "$source_dir/Makefile" ] && [ -f "$source_dir/UI/UI.csproj" ] || { echo 'Not a MesenCE source directory' >&2; exit 1; }
# On a default case-insensitive Mac filesystem, the UI directory collides
# with the upstream ui target; force the target without forcing recompilation.
makefile=$(mktemp "${TMPDIR:-/tmp}/tecmo-make.XXXXXXXX")
trap 'rm -f "$makefile"' EXIT HUP INT TERM
printf '.PHONY: all ui core\n' > "$makefile"
export MACOSX_DEPLOYMENT_TARGET="${MACOSX_DEPLOYMENT_TARGET:-12.0}"
python3 "$(dirname "$0")/macos_patch_mesence.py" "$source_dir"
cd "$source_dir"
make -j "${TECMO_BUILD_JOBS:-4}" -f Makefile -f "$makefile" core
case "$(uname -m)" in x86_64) arch=x64 ;; arm64) arch=arm64 ;; *) echo 'Unsupported architecture' >&2; exit 1 ;; esac
core="InteropDLL/obj.osx-$arch/MesenCore.dylib"
sdl="$(sdl2-config --prefix)/lib/libSDL2-2.0.0.dylib"
[ -f "$core" ] && [ -f "$sdl" ] || { echo 'Missing compiled core or SDL2 library' >&2; exit 1; }
old_sdl=$(otool -L "$core" | awk '/libSDL2-2\.0\.0\.dylib/ {print $1}')
[ -n "$old_sdl" ] || { echo 'SDL2 dependency not found in core' >&2; exit 1; }
if [ "$old_sdl" != '@loader_path/libSDL2-2.0.0.dylib' ]; then
    install_name_tool -change "$old_sdl" '@loader_path/libSDL2-2.0.0.dylib' "$core"
fi
# The upstream project embeds UI/Dependencies in Mesen.dll and extracts the
# libraries into its writable home directory before loading the core.
target=UI/Dependencies/libSDL2-2.0.0.dylib
if [ -e "$target" ]; then echo "Refusing to overwrite $target" >&2; exit 1; fi
cp -L "$sdl" "$target"
trap 'rm -f "$makefile" "$target"' EXIT HUP INT TERM
install_name_tool -id '@loader_path/libSDL2-2.0.0.dylib' "$target"
make -f Makefile -f "$makefile" ui
