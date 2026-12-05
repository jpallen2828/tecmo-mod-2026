# macOS port handoff and progress

## Status — 2026-12-05

Work is on local branch `codex/macos-port`, based on release tag `v1.4.0` at `b33f8a72bc58bc43f3072045ff8108e6adcd5652`. The authoritative repository is https://github.com/jpallen2828/tecmo-mod-2026. Do not push, merge, publish, or upload sensitive files without the owner's approval. The Windows working tree contains extensive pre-existing changes and must not be reset, cleaned, or overwritten. The approved Windows standalone build remains available in the original project at `builds/release/v1-4-0-candidate3/dist/Tecmo-Mod-2026-Windows-x64.exe`.

The host is Windows 11 x64. The requested VM is running macOS Monterey 12.6.1 on Intel x86-64 under VMware Workstation. VMware Tools reports the guest address; Remote Login is reachable, but authentication and the Mac username still need to be established. No VMware shared folder was configured when inspected. Do not place private keys, credentials, ROMs or local configuration in Git or public artifacts. The user authorized the existing Windows game release previously, but the current port request explicitly prohibits publishing copyrighted ROMs or proprietary assets.

## Completed foundation

- Dedicated worktree and branch, preserving the existing project and releases.
- Shared launcher now selects `~/Library/Application Support/Tecmo Mod 2026` on macOS while retaining the existing Windows location.
- The session lock uses Windows `msvcrt` on Windows and nonblocking `fcntl.flock` on POSIX. The POSIX call structure is tested with a mock only; actual macOS locking has not been tested yet.
- Windows source-checkout tests: 60 passed, 11 skipped, 12 subtests passed. The test fixture blocks Tk windows and dialogs. No macOS build, GUI or actual hardware test has been run.

## Source and required local inputs

Clone the existing repository at the v1.4.0 release and transfer the local branch as a Git bundle; no second repository is required. The repository includes the approved roster records, RB2 metadata, checked game edit plan, frontend artwork, graphics pack, MesenCE changes (`patches/mesence/phase15-complete.patch`), networking sources, and build instructions. The full original/modified ROMs and executables are excluded from source control. The builder needs authorized access to the original canonical NES Tecmo Bowl (USA) PRG0 ROM (SHA-256 `9ca84d709f96fa50ceaa4b3bdc36ff63f7d711c31a596937c8c70797a8df729f`); never overwrite it, publish it or commit it. `python scripts/phase15_prepare_release.py --base <original-rom>` reconstructs the checked approved game and graphics under the checkout's ignored `builds/` directory. The complete release executable is a Windows binary and cannot be reused as a macOS emulator.

The existing customized MesenCE source revision is `20ba206cef5ba207c21203176d02cb9f43dda9fb`; the corresponding source archive is attached to the v1.4.0 GitHub release. Upstream MesenCE includes a macOS `make` target and expects a C++17 compiler, SDL2 and .NET 8; the upstream CI macOS images are newer than Monterey, so Monterey SDK and deployment compatibility must be verified on the actual guest. A working Mac must build both the patched native core and UI, preserve the HD edge clipping fix and custom netplay/controller setup patches, and package SDL2 and all required libraries with an appropriate GPL source and notices. Intel x86-64 is the first target; Apple Silicon and universal packaging remain unverified.

## Known port work

1. `app/phase11/core.py` currently prepares and verifies `runtime/Mesen.exe`, uses the Windows setup executable and assumes a Windows runtime bundle. Add a real macOS package, executable permission preservation, correct resource paths, robust child-process handling, and `.app` layout; verify clean extraction and shutdown. The existing Windows build path must remain unchanged.
2. `app/phase14/input.py` uses WinMM/XInput; implement and verify real macOS controller enumeration and bindings, while preserving keyboard input and emulator controller configuration. Do not silently replace it with a no-op.
3. `scripts/phase11_package.py` is Windows/PyInstaller-specific. Build a real `.app` with icon, SDL/native libraries, exact approved resources and executable modes, and a distributable ZIP or DMG. Do not claim signing or notarization. Resolve Monterey and SDK minimums on the VM without disabling system security.
4. Cross-platform multiplayer is not currently compatible: `app/phase13/identity.py` and the deployed `tecmo-online-v2` server compare the SHA-256 of each OS-specific emulator executable for exact equality. Windows and macOS binaries cannot have the same byte identity. Design a versioned, validated compatibility mechanism and corresponding Windows client/service rollout without weakening content checks or disrupting current users. Do not claim compatibility until real Windows-to-Mac synchronized gameplay is tested.
5. Verify all 12 teams, roster identities, RB2/playbooks, title and HD pack behavior, CPU/local gameplay, audio, keyboard, physical USB controller, settings, startup/shutdown, friend-code handshake and real cross-platform synchronization. Distinguish controlled tests from real hardware and graphics tests.

## Immediate Mac steps once secure access is available

1. Authenticate with a dedicated SSH key or use a private VMware shared folder; do not disclose a password in chat. Transfer the Git bundle and the user's original ROM directly and privately, not through a public repository or release.
2. On macOS, clone `https://github.com/jpallen2828/tecmo-mod-2026.git`, `cd` into the clone, then fetch the transferred bundle's `codex/macos-port` branch and check it out. Confirm the source commit and inspect `git status`.
3. Check `sw_vers`, `uname -m`, `xcode-select -p`, `clang --version`, `python3 --version`, `dotnet --info`, and SDL2 availability. Install only compatible unprivileged dependencies as appropriate; ask before privileged changes.
4. Privately transfer the user's canonical ROM, check its SHA-256, and run the checked preparation script. Never store it in Git.
5. Apply/inspect the pinned MesenCE source and patches, compile on Monterey, and continue the implementation and actual headless verification. Update this document as work proceeds.

The source bundle is a transfer artifact, not a backup or release. Existing backups are managed only through the user's Restic system.
