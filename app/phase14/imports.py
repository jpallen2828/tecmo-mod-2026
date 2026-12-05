"""Derive the original playbook library from a user-supplied verified ROM.

This is infrastructure only: a public build still needs a separately authorized
branding patch and distribution-cleared graphical assets.
"""
from pathlib import Path
from app.phase12.playbooks import extract_library,LIBRARY_SHA,sha

def derive_playbooks(original:Path,destination:Path):
 original=Path(original).resolve(strict=True);destination=Path(destination).resolve()
 if original==destination:raise ValueError('The original ROM cannot be overwritten')
 data=original.read_bytes();library=extract_library(data)
 if sha(library)!=LIBRARY_SHA:raise ValueError('Derived playbook library failed verification')
 destination.parent.mkdir(parents=True,exist_ok=True)
 with destination.open('xb') as f:f.write(library)
 return {'sha256':LIBRARY_SHA,'length':len(library)}
