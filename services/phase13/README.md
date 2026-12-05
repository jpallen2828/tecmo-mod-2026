# Phase 13 private room service

The Windows app requires a WebSocket service URL. No public service is bundled or deployed. Each player makes an outbound WSS connection; no player port forwarding is required. Invite codes are secrets: share them privately. The server sees IP addresses and match metadata and relays emulator traffic; TLS protects traffic in transit, not from the server operator.

## Local test

Install Python 3 and `python -m pip install websockets==15.0.1`, then from the project root run:

```
python -m services.phase13.server --host 127.0.0.1 --port 8765 --local-insecure
```

Use `ws://127.0.0.1:8765` only for a same-machine test. The app rejects insecure non-loopback endpoints.

## Public deployment, after authorization

1. Provision a host with a public DNS name and a valid, renewable TLS certificate. Open only the chosen TLS port in the host firewall. Install Python 3 and `websockets==15.0.1` in a dedicated virtual environment; copy `services/__init__.py`, `services/phase13/`, `app/phase13/__init__.py`, `app/phase13/protocol.py`, `app/phase13/compatibility_v3.py`, `app/phase12/__init__.py`, and `app/phase12/playbooks.py` with the same directory structure. The repository is the authoritative source; exclude the game, ROMs, emulator and private keys from deployments.
2. Run the included `tecmo-room.service` under a dedicated unprivileged account after adjusting paths, DNS certificate paths and port. Direct TLS is terminated by Python, minimum TLS 1.2. The private key must be readable only by that account or its authorized group. Automate certificate renewal and restart the service after renewal. Alternatively, terminate TLS in a correctly configured WebSocket-capable reverse proxy and run the backend in `--local-insecure` loopback mode; ensure the backend is never exposed publicly. If using a proxy, enforce per-client rate limits there because the backend sees the proxy IP.
3. Configure both applications with the same `wss://YOUR-DOMAIN:8765` endpoint. Host creates a private room and sends the code privately. Guest joins, each player chooses a distinct team and playbook, then both ready. Compatibility mismatches stop startup.
4. On two separate computers and networks, verify controls, possession changes, passing, scoring, a complete game, graphics, latency, guest disconnect and recovery. Internet operation, capacity and actual costs remain unverified until this test is performed.

The relay is stateful and single-process: use one instance, no load balancer or multi-instance scaling without shared room routing. No accounts, persistence or matchmaking. Each room handles at most two clients; messages and queues are bounded, room lifetime is limited, and unsolicited large/malformed messages are rejected. A room can end on restart or network loss; reconnection is not implemented. Do not log invite codes or payloads. Monitor connection counts, memory, bandwidth, certificate expiry and errors; provision bandwidth based on real games, not a claimed free tier. The local measurements in the findings are diagnostic rather than a production sizing guarantee.
