# Windows emulator DLL isolation

## Problem and evidence

A Windows laptop reported `WinError 5` while the launcher was replacing `MesenCore.dll` during resource preparation. The same preparation path is used for offline and online games, so online errors can conceal this local failure. A controlled test showed that the separate controller-setup executable extracts a different `MesenCore.dll` into its portable home. Windows can refuse a replacement when that destination is still loaded or otherwise inaccessible; the screenshot alone does not establish which process or policy caused the denial.

## Change

The updated Windows v3 launcher uses a new runtime directory derived from the same verified emulator inventory. It copies existing controller settings into that directory without altering the old one, so a locked old DLL does not prevent the new runtime from being prepared. The controller-setup executable runs in a separate portable subdirectory and its saved NES input settings are copied back after its successful OK exit. The verified gameplay runtime, game content, v3 protocol, and approved online identities remain unchanged.

## Verification and limits

- Windows regression suite: 97 passed, 12 skipped, and 12 subtests passed.
- A Windows file-sharing test held the old mismatched core open while the updated launcher prepared the new runtime and preserved controller settings.
- A real, headless controller emulator ran from the separate directory, wrote its own distinct core, and left the gameplay core unchanged. Automated tests covered saved and cancelled controller mapping changes.
- The packaged 1.5.1 Windows candidate passed headless gameplay, graphics, and two-emulator online tests through the public WSS room service; both controller inputs and a synchronized frame were verified.
- The candidate has not been tested on the affected ARM laptop, with a physical controller, or after a physical system reboot. Other access problems, including permissions or security-software interference affecting the new directory, are not ruled out.
