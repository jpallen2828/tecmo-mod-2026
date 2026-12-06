# macOS port status

Tecmo Mod 2026 v1.5 includes an Intel macOS application and a Windows application in the same repository. The Mac build targets Monterey, is ad-hoc signed, and is not notarized. Apple Silicon and universal packaging have not been verified.

Windows–Mac friend-code multiplayer uses the deployed v3 room service and an explicitly approved pair of emulator runtimes. The owner confirmed a staging match. The exact Windows and Mac runtimes also passed a headless connection through the public service, exchanged inputs, and produced matching frame hashes at multiple points. The service continues to accept older v2 clients in separate rooms; v2 and v3 cannot join each other. See `docs/MACOS_NETPLAY_V3.md` and `docs/WINDOWS_MAC_NETPLAY_PROGRESS.md` for the compatibility policy and test evidence.

Controller mappings are saved in the platform's application-data directory and carried forward between compatible runtime installations. Package self-tests and isolated process-restart tests passed; visual presentation, audio, physical controller operation, and retention after a full computer restart require manual checks under the project rules.

The MesenCE source revision is `20ba206cef5ba207c21203176d02cb9f43dda9fb`. The release provides corresponding Windows and Mac emulator source and dependency notices. Builds use authorized local game resources and checked edit plans; never overwrite the canonical original or commit ROMs, credentials, private keys, executables, or local configuration to Git. The earlier port handoff and experiments remain available in repository history.
