import asyncio
import ssl
from pathlib import Path

import pytest
from websockets.asyncio.client import connect

from app.phase13.client import RoomClient
from app.phase13.compatibility_v3 import APPROVED_RUNTIMES, PROTOCOL_V3
from app.phase13.lan import LanInvite, certificate, client_context, local_address, parse_lan_invite, start_lan_server
from app.phase13.protocol import token


def test_lan_code_roundtrip_and_scope():
    secret=token();ticket=LanInvite('192.168.1.25',50123,secret,'ABCD-EFGH-JKLM-NPQR')
    assert parse_lan_invite(ticket.encode())==ticket
    assert secret not in repr(ticket) and ticket.room not in repr(ticket)
    for bad in ('','LAN1:8.8.8.8:443:'+secret+':ABCD-EFGH-JKLM-NPQR',
                'LAN1:192.168.1.1:0:'+secret+':ABCD-EFGH-JKLM-NPQR',
                'LAN1:192.168.1.1:22:bad:ABCD-EFGH-JKLM-NPQR'):
        with pytest.raises(ValueError):parse_lan_invite(bad)


def test_room_certificate_depends_on_secret_and_address():
    secret=token();cert,key=certificate(secret,'192.168.1.25')
    assert (cert,key)==certificate(secret,'192.168.1.25')
    assert cert!=certificate(token(),'192.168.1.25')[0]
    assert cert!=certificate(secret,'192.168.1.26')[0]


def test_lan_address_falls_back_to_private_interface_without_default_route(monkeypatch):
    from app.phase13 import lan
    def no_route(*args,**kwargs):raise OSError('No route')
    monkeypatch.setattr(lan.socket,'socket',no_route)
    monkeypatch.setattr(lan.socket,'gethostname',lambda:'local')
    monkeypatch.setattr(lan.socket,'getaddrinfo',lambda *args:[(None,None,None,None,('127.0.0.1',0)),(None,None,None,None,('192.168.5.7',0))])
    assert lan.local_address()=='192.168.5.7'


def test_encrypted_lan_room_and_wrong_secret_rejected(tmp_path):
    async def run():
        server,address,port,secret,context=await start_lan_server(tmp_path,APPROVED_RUNTIMES,'127.0.0.1')
        url=f'wss://127.0.0.1:{port}/';host=None;guest=None
        try:
            assert not list(Path(tmp_path).glob('tecmo-lan-*'))
            with pytest.raises((ssl.SSLError,ConnectionError,OSError)):
                async with connect(url,ssl=client_context(token(),address),proxy=None,open_timeout=3):pass
            host=await RoomClient.host(url,ssl_context=context,no_proxy=True,protocol=PROTOCOL_V3)
            ticket=parse_lan_invite(LanInvite(address,port,secret,host.invite).encode())
            guest=await RoomClient.join(url,ticket.room,ssl_context=client_context(ticket.secret,address),no_proxy=True,protocol=PROTOCOL_V3)
            assert guest.invite==host.invite
        finally:
            if guest:await guest.close()
            if host:await host.close()
            server.close();await server.wait_closed()
    asyncio.run(run())


def test_private_interface_accepts_guest_but_not_remote_host(tmp_path):
    try:address=local_address()
    except OSError:pytest.skip('No private network interface available')
    async def run():
        server,ip,port,secret,context=await start_lan_server(tmp_path,APPROVED_RUNTIMES,address)
        host=None;guest=None
        try:
            with pytest.raises(ValueError,match='local host'):
                await RoomClient.host(f'wss://{ip}:{port}/',ssl_context=context,no_proxy=True,protocol=PROTOCOL_V3)
            host=await RoomClient.host(f'wss://127.0.0.1:{port}/',ssl_context=context,no_proxy=True,protocol=PROTOCOL_V3)
            guest=await RoomClient.join(f'wss://{ip}:{port}/',host.invite,ssl_context=context,no_proxy=True,protocol=PROTOCOL_V3)
            assert guest.invite==host.invite
        finally:
            if guest:await guest.close()
            if host:await host.close()
            server.close();await server.wait_closed()
    asyncio.run(run())
