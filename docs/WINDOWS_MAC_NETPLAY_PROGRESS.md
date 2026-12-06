# Windows–macOS netplay integration progress

## Current update

The owner confirmed online play on both platforms through staging. SSH access is now working with host verification. The pinned Windows runtime inventory is `7a7069debf54cbaae5930ec018abaa2c5af05ae3210e3de0e5e4626f7b4c407b` and the paired Intel Mac inventory is `c41dc0937a89e191ed753a2fbe3118692e526cf29324694e4eaf33af492c3569`. The owner-confirmed staging setup and headless emulator synchronization do not establish that the public service has v3 enabled. The production service was last observed accepting v2 and rejecting v3; deploy the reviewed service image and repeat live checks before announcing availability. Earlier sections are retained as a historical record.

## Status

The Mac source bundle was verified at commit `062b6d146cc7ecdb96bda8d835099674a86e012a` and imported into the isolated `codex/windows-mac-netplay` worktree. Existing Windows work, v1.4.0, and production service remain untouched. The original handoff describes prior Mac milestones and is not current in every detail.

The private Mac dev13 archive transferred by the owner was independently checked: its nested app archive, manifest and payload hashes match, and all 235 immutable runtime entries match their inventory. Mac executable SHA-256 `a6c4872e4471e4dc09115f3f86d57362ef37e233384f100ffc566fc1e3e25a96`; runtime inventory SHA-256 `92f8c3bd1d9cdee349d04789db99d2deca28837f7b738a8633ec9f80c77735cb`. The actual packaged Mac candidate uses v2 and cannot join a Windows v3 room.

The previously released Windows emulator and its embedded core, HarfBuzz, Skia and winpthread binaries were independently verified and inventoried. Executable SHA-256 `11157893f2a95a68605dc0622dbc6566168c6da7e4c37cd3534a3c7b1d7b33da`; five-file inventory SHA-256 `fbb388ef67462f646a1dde06a2549561a6085e0027f7f5ffc9ebcaa2715614c1`. The updated Windows packager includes and verifies the native DLLs for v3 instead of validating only the executable. No pair of different builds is approved for production: pinning the two builds individually does not imply deterministic cross-platform equivalence.

The Mac and Windows package manifests match on game version, prepared game, emulator source revision, graphics manifest, original playbook library, approved roster and RB2 metadata. This is identity evidence, not proof of cross-platform gameplay or protection against a malicious client. V2 and v3 rooms remain separate; the v3 server requires an explicit allowlist and combination policy, and its Dockerfile includes the shared compatibility module.

## Executed checks

- Source checkout: 77 passed, 11 skipped, 12 subtests passed. The Mac executable-permission test checks mode bits only on platforms that implement POSIX execute permissions.
- Real WebSocket socket tests: approved synthetic Windows/Mac identities negotiated the same playbook, prepared matching configurations and passed relay data; v2 joining v3 and unapproved combinations were rejected. These identity fixtures do not imply real Windows–Mac emulator compatibility.
- Private Windows candidate `builds/phase14/v3-windows-staging-v3/dist/Tecmo Mod 2026.exe`, SHA-256 `6b8a4fab726d4f33323f94507ebe48a17c592f0d40ad548f93f368841e29f1e8`, passed an isolated headless self-test with CPU/local startup, two actual Windows emulator processes, v3 local WebSocket relay, dual-RB playbooks, both controller input values and matched frame hash. This staging candidate has no production endpoint and is not a public release or a normal network-ready build.
- The first v3 self-test exposed an empty local-server policy and failed; `selftest_online` now uses the built-in reviewed policy for its local server. The next candidate passed.

## Remaining work and deployment

1. Obtain/build a private Mac v3 staging candidate and confirm its exact immutable inventory. The transferred dev13 is v2-only. Mac SSH key authentication is still unavailable, so coordinate with the owner or Mac Codex.
2. Use a staging-only explicit Windows/Mac runtime-pair policy and run real cross-platform emulator gameplay, controller assignments, repeated state checks, scoring and disconnect/reconnect tests. Do not add a production pair until the exact two builds have passed. Physical controller, audio and visual checks require the owner because desktop automation is prohibited.
3. Review client/server compatibility policy, prevent v2 regressions, and prepare a production-ready candidate with a real endpoint only after successful staging. Client-reported identifiers cannot attest a hostile remote peer.
4. The candidate server defaults to v2-only without a v3 policy. Before any production change, prepare exact service configuration, same approved policy, deployment and rollback commands, then request owner approval. Both v3 peers must update; old v2 clients remain supported in v2 rooms. Do not deploy, merge, push or publish without approval.

## Staging handoff update

The owner supplied a private v3 Mac staging archive. Its source bundle matches commit `062b6d146cc7ecdb96bda8d835099674a86e012a`; nested app ZIP SHA-256 is `5ca1e8418af8bd9ea75079e771b255a5783d23130a3bcc2e6a71aa4a9a59f494`. Its manifest, payload, and 235-file inventory independently match the previously recorded Mac runtime identity. Its own README states that the policy is empty and endpoint blank; it is intentionally not ready to connect and must be rebuilt with an explicitly staging-only policy. It does not establish Windows–Mac interoperability.

Added an opt-in `--v3-approved-builtins` server option to use the same trusted policy as clients; without that flag or an explicit policy file the server still accepts v2 only. No distinct runtime combination is approved by default. Added `scripts/v3_staging_peer.py` and `scripts/v3_staging_peer_selftest.py` for an isolated, loopback-only (or securely tunneled) real-emulator test. The first diagnostic harness tried to compare guest-side applied-input counters and old frame samples; the emulator exposes applied-input observation on the host and retains only recent frame hashes. The harness was corrected to check host-observed inputs and request the same recent frame on both peers. Two real Windows emulator processes then passed (`APPLIED 8 128`, matching frame hashes, clean exits).

For a real cross-platform test, use a temporary staging-only allowlist combining the two verified runtime triples, never the production policy. A localhost-bound staging relay can be shared across the machines via a verified SSH tunnel; each client connects to its own loopback endpoint. The Mac and Windows clients need code/policy that accepts their exact local runtime identities. After real synchronized gameplay, review and pin the actual pair before preparing a production rollout. SSH host-key verification was completed, but the Mac still rejects the dedicated public key, so the owner has been asked to fix access or coordinate a Mac-side test. Production service has not been touched.
