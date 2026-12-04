"""Phase 13 private-room protocol primitives. No ROM bytes cross this protocol."""
from __future__ import annotations
import base64, hashlib, hmac, json, secrets
from app.phase12.playbooks import TEAMS
PROTOCOL='tecmo-online-v2'
MAX_MESSAGE=65536
MAX_CONTROL=4096
IDENTITIES=('protocol_version','application_compatibility','game_version','base_sha256','branding_sha256','roster_sha256','rb2_metadata_sha256','library_sha256','emulator_sha256','emulator_source_revision','startup_sha256','graphics_manifest_sha256')
HASH_FIELDS={x for x in IDENTITIES if x.endswith('_sha256')}

def token():return base64.urlsafe_b64encode(secrets.token_bytes(24)).decode('ascii').rstrip('=')
# 16 independent base-32 symbols provide 80 bits; grouping is presentation only.
FRIEND_ALPHABET='23456789ABCDEFGHJKLMNPQRSTUVWXYZ'
def friend_code():
 raw=''.join(secrets.choice(FRIEND_ALPHABET) for _ in range(16))
 return '-'.join(raw[i:i+4] for i in range(0,16,4))
def validate_token(value):
 if not isinstance(value,str) or len(value)>40:raise ValueError('Invalid friend code')
 raw=''.join(c for c in value.upper() if c not in ' -')
 if len(raw)!=16 or any(c not in FRIEND_ALPHABET for c in raw):raise ValueError('Invalid friend code')
 return '-'.join(raw[i:i+4] for i in range(0,16,4))
def parse_control(data):
 if not isinstance(data,str) or len(data.encode('utf8'))>MAX_CONTROL:raise ValueError('Invalid control message')
 try:obj=json.loads(data)
 except (ValueError,TypeError) as exc:raise ValueError('Invalid control JSON') from exc
 if not isinstance(obj,dict) or not isinstance(obj.get('type'),str):raise ValueError('Invalid control object')
 return obj
def validate_identity(obj):
 if not isinstance(obj,dict) or set(obj)!=set(IDENTITIES):raise ValueError('Invalid identity fields')
 for key,value in obj.items():
  if not isinstance(value,str) or len(value)>80 or not value:raise ValueError('Invalid identity value')
  if key in HASH_FIELDS and (len(value)!=64 or any(c not in '0123456789abcdef' for c in value)):raise ValueError('Invalid hash')
 return dict(obj)
def validate_selection(team,book):
 if type(team) is not str or team not in TEAMS or type(book) is not int or not 0<=book<12:raise ValueError('Invalid team or playbook')
 return {'team':team,'playbook':book}
def canonical(data):return json.dumps(data,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def config_digest(config):return hashlib.sha256(canonical(config).encode('ascii')).hexdigest()
