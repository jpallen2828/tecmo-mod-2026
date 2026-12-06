"""Checked immutable runtime inventory for the approved Windows emulator."""
from pathlib import Path
from zipfile import ZipFile,BadZipFile
from app.phase11.core import digest
from .compatibility_v3 import runtime_identity

WINDOWS_EXECUTABLE_SHA='11157893f2a95a68605dc0622dbc6566168c6da7e4c37cd3534a3c7b1d7b33da'
WINDOWS_DEPENDENCIES_SHA='3a64e0fbfed46e4f43e419021d817c6a655db62dcc6a755775b47e8f17c0f2c2'
WINDOWS_NATIVE_SHA={
 'MesenCore.dll':'bce66b5ec66bda1af005f4f974659a7e561cf59b1e796403b6773298b7b9500d',
 'libHarfBuzzSharp.dll':'eb76238c9e8e41d44b5a5b18167c4c5b39ca5db4277af5dbe92d730f0fc14a7d',
 'libSkiaSharp.dll':'9a0d95e8caaa852c70d085af6a40a744242172ad9ea3fd6bc7599875a8a1dbcd',
 'libwinpthread-1.dll':'196fc30f4baa39f4b8090466cc7fd79df387cb1b70b3b57d00c298de6ba75d6a',
}

def verified_windows_runtime(executable,dependencies):
    """Return checked native DLL bytes and full immutable inventory.

    Known IDs identify the previous approved release; this does not assert
    that any macOS build is compatible with it.
    """
    executable=Path(executable);dependencies=Path(dependencies)
    if digest(executable.read_bytes())!=WINDOWS_EXECUTABLE_SHA:raise ValueError('Windows emulator does not match the reviewed release')
    if digest(dependencies.read_bytes())!=WINDOWS_DEPENDENCIES_SHA:raise ValueError('Windows native dependency archive differs from the reviewed release')
    try:
        with ZipFile(dependencies) as z:
            if len(z.namelist())!=len(set(z.namelist())):raise ValueError('Duplicate dependency archive members')
            binaries={name:z.read(name) for name in WINDOWS_NATIVE_SHA}
    except (BadZipFile,KeyError) as exc:raise ValueError('Missing or invalid Windows native dependencies') from exc
    if any(digest(binaries[name])!=expected for name,expected in WINDOWS_NATIVE_SHA.items()):raise ValueError('Windows native dependency identity differs')
    inventory={'Mesen.exe':WINDOWS_EXECUTABLE_SHA,**WINDOWS_NATIVE_SHA}
    return binaries,inventory,runtime_identity(inventory)
