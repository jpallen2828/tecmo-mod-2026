# LAN multiplayer

## Why

Internet multiplayer relays traffic through the public room service even when both players are on the same home network. The guest emulator also buffers host frames; the present core can increase its buffer after a stall. The host therefore may feel more responsive than the guest. LAN mode removes the public internet relay from the gameplay path, but it does not remove the emulator's guest buffer or guarantee zero input delay.

## Implementation

The online menu now offers separate host and join options for LAN play. The host shares a LAN code containing a private IPv4 address, an ephemeral port, a randomly generated room certificate secret, and a room code. The host runs the existing v3 room coordinator locally on the selected private interface and loopback, with TLS and a per-session certificate. The guest derives and trusts only the certificate specified by the shared secret. Only the local host can create rooms; the guest joins using the room code. Neither the invite nor game traffic is sent to the internet room service. No router port forwarding or firewall rule is installed by the app. The user may need to allow it on their private Windows network.

Ethernet and Wi-Fi can communicate if the router bridges them and permits peer connections. Guest Wi-Fi, device isolation, host firewalls, or selecting the wrong interface can prevent LAN play. Both devices must run a LAN-capable build. Existing v3 internet rooms and the verified emulator and content identities remain intact.

## Verification and limitations

- A real two-emulator headless test created an encrypted LAN room, applied both controller inputs, and matched emulator state hashes. On a single PC the peer round trip was 1 ms over LAN versus 110 ms through the public relay in a separate run; these are not end-to-end input latency measurements or predictions of another network.
- Automated tests cover invite parsing, private address restrictions, certificate trust failure, private interface and localhost behavior, correct host-only room creation, clipboard autojoin, normal internet behavior, controller preservation and previous regressions.
- The packaged Windows build is tested headlessly. A physical Ethernet-to-Wi-Fi match, physical controllers, visual/audio behavior, and Windows ARM emulation still need user testing. The existing Intel macOS build does not include this LAN change; the Mac VM was unreachable during this work. Internet cross-platform play remains available through the existing release.
