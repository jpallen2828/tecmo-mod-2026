"""Validated client-side lobby messages and compatibility checks."""
from __future__ import annotations
import json
from .bridge import connect_retry
from .protocol import PROTOCOL,canonical,parse_control,validate_identity,validate_selection,validate_token
from .compatibility_v3 import PROTOCOL_V3,validate_v3

class RoomClient:
 def __init__(self,ws,role,invite=None,protocol=PROTOCOL,approved=None):self.ws=ws;self.role=role;self.invite=invite;self.locked=False;self.protocol=protocol;self.approved=approved or {}
 @classmethod
 async def host(cls,url,allow_local_insecure=False,ssl_context=None,on_retry=None,protocol=PROTOCOL,approved=None,no_proxy=False):
  ws=await (connect_retry(url,allow_local_insecure,ssl_context,on_retry,deadline_seconds=15,no_proxy=True) if no_proxy else connect_retry(url,allow_local_insecure,ssl_context,on_retry))
  try:
   if protocol not in (PROTOCOL,PROTOCOL_V3):raise ValueError('Unsupported protocol')
   await ws.send(canonical({'type':'create','protocol':protocol}));reply=parse_control(await ws.recv())
   if reply.get('type')=='error':raise ValueError(str(reply.get('message','Room service unavailable'))[:160])
   if set(reply)!={'type','protocol','role','invite'} or reply['type']!='created' or reply['role']!='host' or reply['protocol']!=protocol:raise ValueError('Invalid room creation response')
   return cls(ws,'host',validate_token(reply['invite']),protocol,approved)
  except BaseException:await ws.close();raise
 @classmethod
 async def join(cls,url,invite,allow_local_insecure=False,ssl_context=None,on_retry=None,protocol=PROTOCOL,approved=None,no_proxy=False):
  invite=validate_token(invite);ws=await (connect_retry(url,allow_local_insecure,ssl_context,on_retry,deadline_seconds=15,no_proxy=True) if no_proxy else connect_retry(url,allow_local_insecure,ssl_context,on_retry))
  try:
   if protocol not in (PROTOCOL,PROTOCOL_V3):raise ValueError('Unsupported protocol')
   await ws.send(canonical({'type':'join','protocol':protocol,'invite':invite}));reply=parse_control(await ws.recv())
   if reply.get('type')=='error':raise ValueError(reply.get('message','Room unavailable'))
   if reply!={'type':'joined','role':'guest','protocol':protocol}:raise ValueError('Invalid room join response')
   return cls(ws,'guest',invite,protocol,approved)
  except BaseException:await ws.close();raise
 async def selection(self,team,playbook):
  if self.locked:raise ValueError('Match is locked')
  item=validate_selection(team,playbook);await self.ws.send(canonical({'type':'selection',**item}))
 async def identity(self,value):
  if self.locked:raise ValueError('Match is locked')
  identity=validate_v3(value,self.approved) if self.protocol==PROTOCOL_V3 else validate_identity(value)
  await self.ws.send(canonical({'type':'identity','identity':identity}))
 async def ready(self,value):
  if self.locked or type(value) is not bool:raise ValueError('Invalid readiness')
  await self.ws.send(canonical({'type':'ready','ready':value}))
 async def prepared(self,config):
  if self.locked or not isinstance(config,dict):raise ValueError('Invalid prepared match')
  await self.ws.send(canonical({'type':'prepared','configuration':config}))
 async def receive(self):
  obj=parse_control(await self.ws.recv());kind=obj['type']
  if kind=='selection_rejected' and set(obj)=={'type','message'} and isinstance(obj['message'],str):return obj
  if kind=='error':raise ValueError(str(obj.get('message','Room error'))[:160])
  if kind=='closed':raise ConnectionError('Opponent disconnected or room closed')
  if kind!='state' or set(obj)!={'type','connected','selections','ready','verified','identity_mismatches','relay'}:raise ValueError('Invalid room status')
  if type(obj['relay']) is not bool or type(obj['verified']) is not bool or not isinstance(obj['identity_mismatches'],list):raise ValueError('Invalid room status')
  if set(obj['connected'])!={'host','guest'} or any(type(v) is not bool for v in obj['connected'].values()):raise ValueError('Invalid participant status')
  for role,value in obj['selections'].items():
   if role not in ('host','guest') or set(value)!={'team','playbook'}:raise ValueError('Invalid selection')
   validate_selection(value['team'],value['playbook'])
  if len(obj['selections'])==2 and obj['selections']['host']['team']==obj['selections']['guest']['team']:raise ValueError('Duplicate teams')
  if any(role not in ('host','guest') or type(v) is not bool for role,v in obj['ready'].items()):raise ValueError('Invalid readiness')
  self.locked=obj['relay'];return obj
 async def close(self):await self.ws.close()
