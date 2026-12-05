# macOS port verification

Status applies to the Intel Monterey development build. A checked item names the evidence and scope; unchecked items are not release claims. Private ROMs, generated builds and local profile data remain outside Git.

- [x] Original ROM and prepared game SHA-256 match the checked release identities; prepared graphics match their manifest.
- [x] Clean native Intel build on Monterey 12.6.1 with the active Apple 13.4 command-line tools, .NET 8 and SDL2, using `scripts/macos_build_mesence.sh`. Initial source archive matches the release checksum.
- [x] Prepared game runs for 600 frames in MesenCE's headless test runner; this is not a gameplay or visual test.
- [x] Local GameController framework can be loaded and polled without a window; button-to-action mapping has a unit test. No physical device was attached for that check.
- [x] Private dev02 package passed the headless self-test from a fresh profile and after relocating its ZIP. Repeated preparation preserved a synthetic save and controller mapping. The revised dev04 package passed the fresh-profile self-test; its ZIP relocation still needs repeating.
- [ ] App startup, emulator exit and launcher shutdown under normal graphical use.
- [ ] HD pack loading and representative rendering: headless checks show different screen-buffer checksums when enabled, including in a prepared match; visible correctness remains unverified. Enabled checksums varied across runs.
- [ ] CPU, local multiplayer and tournament startup; same playbook and duplicate-team selection; team, roster, ratings, player appearance and dual-RB behavior. Headless CPU and local prepared match startup passed; the two-instance relay test used the same playbook for both sides.
- [ ] Physical USB controller enumeration, complete bindings, onboarding persistence and keyboard input.
- [ ] Audio, fullscreen and windowed parent application.
- [ ] Friend-code connection and real emulator synchronization passed for two Mac processes through both local and production relays with a test-only Windows filename workaround. Windows-to-Mac play remains unverified. Production service must not be changed without approval.
- [ ] Windows client regressions on Windows and Windows-to-Windows compatibility.
- [ ] Final packaged distribution installation, launch and clean shutdown on Monterey.
- [ ] Apple Silicon build and test on appropriate hardware.
- [ ] Review all bundled library licenses, source obligations, deployment target, signing and notarization. Development builds are private, are not Developer ID signed, and are not notarized.

Project instructions prohibit GUI and desktop automation. Visual, audio and physical-controller checks require a person to operate the app. The development app disables online until the platform-specific identity design is implemented and verified.
