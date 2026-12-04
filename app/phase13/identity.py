"""Stable local identities used for future online compatibility checks."""
from app.phase11.core import BASE_SHA,ROM_SHA,GAME_VERSION,EMULATOR_SHA,digest
from app.phase12.playbooks import LIBRARY_SHA,MASTER_SHA,METADATA_SHA
from .protocol import validate_identity,PROTOCOL
SOURCE_REVISION='20ba206cef5ba207c21203176d02cb9f43dda9fb'
APP_COMPATIBILITY='tecmo-app-netplay-v2'
def online_identity(graphics_manifest_sha,startup,emulator_sha=EMULATOR_SHA):
 return validate_identity({'protocol_version':PROTOCOL,'application_compatibility':APP_COMPATIBILITY,'game_version':GAME_VERSION,'base_sha256':BASE_SHA,
  'branding_sha256':ROM_SHA,'roster_sha256':MASTER_SHA,'rb2_metadata_sha256':METADATA_SHA,'library_sha256':LIBRARY_SHA,
  'emulator_sha256':emulator_sha,'emulator_source_revision':SOURCE_REVISION,'startup_sha256':digest(startup),
  'graphics_manifest_sha256':graphics_manifest_sha})
