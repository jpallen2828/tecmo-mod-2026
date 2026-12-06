# macOS port verification

Status applies to the Intel Monterey development build. A checked item names the evidence and scope; unchecked items are not release claims. Private ROMs, generated builds and local profile data remain outside Git.

- [x] Original ROM and prepared game SHA-256 match the checked release identities; prepared graphics match their manifest.
- [x] Clean native Intel build on Monterey 12.6.1 with the active Apple 13.4 command-line tools, .NET 8 and SDL2, using `scripts/macos_build_mesence.sh`. Initial source archive matches the release checksum.
- [x] Prepared game runs for 600 frames in MesenCE's headless test runner; this is not a gameplay or visual test.
- [x] Local GameController framework can be loaded and polled without a window; button-to-action mapping has a unit test. No physical device was attached for that check.
- [x] Private dev07 package passed the headless self-test after relocating its ZIP, including Tcl 9.0.4. Repeated preparation of dev02 preserved a synthetic save and controller mapping.
- [ ] App startup, emulator exit and launcher shutdown under normal graphical use.
- [ ] HD pack loading and representative rendering: headless checks show different screen-buffer checksums when enabled, including in a prepared match; visible correctness remains unverified. Enabled checksums varied across runs.
- [ ] CPU, local multiplayer and tournament startup; same playbook and duplicate-team selection; team, roster, ratings, player appearance and dual-RB behavior. Headless CPU and local prepared match startup passed; checked data preparation for all 12 teams, same playbooks, dual-RB projection, deterministic match data and duplicate-team rejection. Physical gameplay remains unverified.
- [ ] Physical USB controller enumeration, complete bindings, onboarding persistence and keyboard input.
- [ ] Audio, fullscreen and windowed parent application.
- [ ] Friend-code connection and real emulator synchronization passed for two Mac processes through both local and production v2 relays with a test-only Windows filename workaround. Two Mac instances also passed the locally allowlisted v3 relay without that workaround. Windows-to-Mac play remains unverified. Production service must not be changed without approval.
- [ ] The later dev13 package enables a pinned Mac-only v2 identity without the filename workaround. Its runtime inventory, dual-RB match preparation and duplicate-team rejection were checked, but this package has not passed a live relay or two-emulator synchronization test: the present sandbox denies loopback bind and DNS. Earlier relay results do not validate dev13.
- [ ] Windows client regressions on Windows and Windows-to-Windows compatibility.
- [ ] Final packaged distribution installation, launch and clean shutdown on Monterey.
- [ ] Apple Silicon build and test on appropriate hardware.
- [ ] Review all bundled library licenses, source obligations, deployment target, signing and notarization. Development builds are private, are not Developer ID signed, and are not notarized.

Project instructions prohibit GUI and desktop automation. Visual, audio and physical-controller checks require a person to operate the app. The v1.5 Windows and Intel Mac builds use the deployed v3 service for cross-platform play; older v2 clients continue to use separate rooms. The owner confirmed staging gameplay, and a headless test of the exact Windows and Mac emulator runtimes passed through the public service with matching state hashes.

Apple Silicon investigation: the MesenCE source has an arm64 target, but the current package is x86-64 only and its Python, .NET, SDL and native dependencies would also need arm64 builds. Apple says arm64 cannot be run or debugged on an Intel Mac ([Apple documentation](https://developer.apple.com/documentation/apple-silicon/building-a-universal-macos-binary)). No Apple Silicon execution has been verified.
