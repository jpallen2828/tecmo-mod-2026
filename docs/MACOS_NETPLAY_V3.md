# Cross-platform netplay v3

The Windows and Intel macOS v1.5 builds use the public v3 room service. The owner confirmed a staging match, and a headless test of the exact released emulator runtimes connected through the public service, exchanged inputs, and produced matching state hashes at several frames. V2 rooms remain available for older Windows clients, but v2 and v3 peers cannot join the same room.

Each v3 peer identifies its platform, executable SHA-256, and the SHA-256 of a canonical inventory of immutable runtime files. Clients and service verify against reviewed individual identities and an explicit approved Windows–Mac combination. Game content and match configuration checks remain in place. A client-reported identity is not proof against a malicious client; TLS, relay validation, and game-state comparison remain necessary.

The service Dockerfile enables the shared built-in policy via `--v3-approved-builtins`. An operator can alternatively supply a reviewed policy with `--v3-allowlist`. Without either option the service accepts v2 only. The service deployment must include `app/phase13/compatibility_v3.py`. The currently deployed service commit is `fa81e5c110faf30205066289c2c80ed9b62352cc`; the prior service commit `f596428d4434a870cdb09a63f826c185f89d193d` is available for rollback.

Graphical appearance, audio, physical controllers and a full operating-system reboot require manual verification under the project rules.
