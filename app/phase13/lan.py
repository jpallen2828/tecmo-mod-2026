"""Private, encrypted room service for two devices on the same LAN."""
from __future__ import annotations

import datetime
import hashlib
import ipaddress
import re
import socket
import ssl
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.x509.oid import NameOID
from websockets.asyncio.server import serve

from .protocol import MAX_MESSAGE, token, validate_token

_SECRET = re.compile(r'^[A-Za-z0-9_-]{32}$')
_LAN_NETWORKS = tuple(ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','169.254.0.0/16','127.0.0.0/8'))


@dataclass(frozen=True)
class LanInvite:
    address: str
    port: int
    secret: str = field(repr=False)
    room: str = field(repr=False)

    def encode(self):
        return f'LAN1:{self.address}:{self.port}:{self.secret}:{self.room}'


def parse_lan_invite(value):
    if not isinstance(value,str) or len(value)>160:raise ValueError('Invalid LAN code')
    parts=value.strip().split(':')
    if len(parts)!=5 or parts[0].upper()!='LAN1':raise ValueError('Invalid LAN code')
    try:
        address=ipaddress.ip_address(parts[1]);port=int(parts[2])
    except ValueError as exc:raise ValueError('Invalid LAN address') from exc
    if not isinstance(address,ipaddress.IPv4Address) or not any(address in net for net in _LAN_NETWORKS) or not 1<=port<=65535:
        raise ValueError('Invalid LAN address')
    if not _SECRET.fullmatch(parts[3]):raise ValueError('Invalid LAN code')
    return LanInvite(str(address),port,parts[3],validate_token(parts[4]))


def local_address():
    # UDP connect selects the local route without sending any data.
    candidates=[]
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as probe:
            probe.connect(('192.0.2.1',9));candidates.append(probe.getsockname()[0])
    except OSError:pass
    try:candidates.extend(item[4][0] for item in socket.getaddrinfo(socket.gethostname(),None,socket.AF_INET,socket.SOCK_STREAM))
    except OSError:pass
    for value in candidates:
        address=ipaddress.ip_address(value)
        if isinstance(address,ipaddress.IPv4Address) and not address.is_loopback and any(address in n for n in _LAN_NETWORKS):return str(address)
    raise OSError('Could not find a private network address for LAN play')


def certificate(secret,address):
    if not _SECRET.fullmatch(secret):raise ValueError('Invalid LAN secret')
    ip=ipaddress.IPv4Address(address)
    seed=hashlib.sha256(b'tecmo-lan-certificate-v1\0'+secret.encode('ascii')).digest()
    key=Ed25519PrivateKey.from_private_bytes(seed)
    name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'Tecmo LAN')])
    serial=int.from_bytes(hashlib.sha256(seed+ip.packed).digest()[:20],'big')>>1 or 1
    cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
          .serial_number(serial).not_valid_before(datetime.datetime(2020,1,1))
          .not_valid_after(datetime.datetime(2050,1,1))
          .add_extension(x509.BasicConstraints(ca=True,path_length=None),critical=True)
          .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip),x509.IPAddress(ipaddress.IPv4Address('127.0.0.1'))]),critical=False)
          .sign(key,algorithm=None))
    return (cert.public_bytes(serialization.Encoding.PEM),
            key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))


def client_context(secret,address):
    cert,_=certificate(secret,address)
    # Trust only this room's certificate, not unrelated system-wide CAs.
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(cadata=cert.decode('ascii'))
    context.minimum_version=ssl.TLSVersion.TLSv1_2
    return context


class LanServers:
    def __init__(self,servers):self.servers=servers
    def close(self):
        for server in self.servers:server.close()
    async def wait_closed(self):
        for server in self.servers:await server.wait_closed()


async def start_lan_server(home,approved,address=None):
    from services.phase13.server import RoomServer
    address=address or local_address();secret=token();cert,key=certificate(secret,address)
    # The key exists only while OpenSSL loads it. The temporary directory is
    # private to this session and removed before accepting network requests.
    with tempfile.TemporaryDirectory(prefix='tecmo-lan-',dir=Path(home)) as tmp:
        cert_path=Path(tmp)/'cert.pem';key_path=Path(tmp)/'key.pem'
        cert_path.write_bytes(cert);key_path.write_bytes(key)
        context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.minimum_version=ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(str(cert_path),str(key_path))
    engine=RoomServer(v3_approved=approved,local_host_only=True)
    options=dict(ssl=context,compression=None,max_size=MAX_MESSAGE,max_queue=8)
    # Listen only on the selected private interface and localhost, never on
    # every network interface. The host creates its room over localhost.
    first=await serve(engine.handler,address,0,**options);servers=[first]
    port=first.sockets[0].getsockname()[1]
    try:
        if address!='127.0.0.1':servers.append(await serve(engine.handler,'127.0.0.1',port,**options))
    except BaseException:
        first.close();await first.wait_closed();raise
    return LanServers(servers),address,port,secret,client_context(secret,address)
