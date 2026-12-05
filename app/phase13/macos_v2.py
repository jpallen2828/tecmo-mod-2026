"""Pinned Intel Mac runtime for same-build play through the v2 room service."""
from .compatibility_v3 import runtime_identity, verify_runtime

# This pair identifies the locally built MesenCE app including the controller
# main-queue patch and all embedded native libraries. Changing either requires
# a new reviewed build and synchronization tests, not a manifest-only edit.
EXECUTABLE_SHA256 = 'a6c4872e4471e4dc09115f3f86d57362ef37e233384f100ffc566fc1e3e25a96'
RUNTIME_SHA256 = '92f8c3bd1d9cdee349d04789db99d2deca28837f7b738a8633ec9f80c77735cb'
COMPATIBILITY = 'mac-v2-' + RUNTIME_SHA256

def verify_macos_runtime(root, executable, inventory, emulator_sha):
    if executable != 'Mesen' or emulator_sha != EXECUTABLE_SHA256 or not isinstance(inventory, dict) or inventory.get(executable) != EXECUTABLE_SHA256:
        raise ValueError('Unapproved macOS online emulator')
    if runtime_identity(inventory) != RUNTIME_SHA256:
        raise ValueError('Unapproved macOS online runtime')
    verify_runtime(root, inventory, RUNTIME_SHA256)
    return COMPATIBILITY
