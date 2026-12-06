# Windows–macOS netplay status

The v1.5 Windows and Intel Mac applications support friend-code games through the public v3 room service. The owner confirmed Windows–Mac play with the staging builds. A headless test of the exact paired emulator runtimes subsequently connected through the public service, exchanged both players' inputs, and produced matching state hashes at multiple points. Separate v2 rooms remain available for older clients; both peers need v1.5 for a cross-platform game.

The approved Windows runtime inventory SHA-256 is `7a7069debf54cbaae5930ec018abaa2c5af05ae3210e3de0e5e4626f7b4c407b`; the paired Intel Mac inventory is `c41dc0937a89e191ed753a2fbe3118692e526cf29324694e4eaf33af492c3569`. These checks establish compatibility with the tested builds; a client-reported identity is not proof against a malicious client.

The public service runs commit `fa81e5c110faf30205066289c2c80ed9b62352cc`. Room creation has been verified for both v2 and v3. The previous deployment commit `f596428d4434a870cdb09a63f826c185f89d193d` is available for rollback. The source and prior experimental work remain in the repository history.

Automated tests exercised friend-code autojoin, input settings migration, package startup, and runtime compatibility. Visual and audio checks, physical controllers, and input persistence after a full operating-system reboot require a person to operate the apps.
