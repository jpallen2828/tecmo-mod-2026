"""Deterministic, checked Phase 12 match ROM preparation.

The game launcher must not expose these matches until startup and gameplay
validation are complete. The original library is supplied as checked bytes,
not read from a user's installation path.
"""
from __future__ import annotations
import hashlib

BASE_SHA='9ca84d709f96fa50ceaa4b3bdc36ff63f7d711c31a596937c8c70797a8df729f'
BRANDED_SHA='8e2690bab1ab63152ed187be02a16e74f2d82a95ed3ba692b98d3347ac4df971'
LIBRARY_SHA='e75194ee2eb8eb52fc6188855a1b24ba65879918087707f678be2bf2c1e93d97'
MASTER_SHA='5c276e99c9996280aa3bd2bdff4e656667184027756e07b0f58b06f029d307b0'
METADATA_SHA='3b859449e983752fd9cf8ecae09e93111f9068358d82797d88244181b7c64798'
TEAMS={'BUF':0,'BAL':1,'JAX':2,'DEN':3,'SEA':4,'NYJ':5,'CIN':6,'SF':7,'DET':8,'GB':9,'CHI':10,'MIN':11}
BOOKS=('Indianapolis','Miami','Cleveland','Denver','Seattle','Los Angeles Raiders','Washington','San Francisco','Dallas','New York Giants','Chicago','Minnesota')
ART=0x8908; ART_LEN=248; DESC=0x18010; DESC_LEN=32
NAMES=0x3028; RECORDS=0xeea4; DATA=0xea0c

def sha(b): return hashlib.sha256(b).hexdigest()

def extract_library(original):
    if sha(original)!=BASE_SHA: raise ValueError('Original ROM identity mismatch')
    return original[DESC:DESC+12*DESC_LEN]+original[ART:ART+12*ART_LEN]

def prepare_match(baseline,library,library_sha,config,metadata,master):
    if sha(baseline)!=BRANDED_SHA: raise ValueError('Branded ROM identity mismatch')
    if len(library)!=12*(DESC_LEN+ART_LEN) or library_sha!=LIBRARY_SHA or sha(library)!=LIBRARY_SHA: raise ValueError('Original playbook library identity mismatch')
    if len(config)!=2 or config[0][0]==config[1][0]: raise ValueError('Select two distinct teams')
    if any(t not in TEAMS or type(b) is not int or not 0<=b<12 for t,b in config): raise ValueError('Invalid team or playbook')
    rows={x['team']:x for x in metadata}; alts={x['team']:x for x in master['entries'] if x['role']=='RB2'}
    if len(metadata)!=12 or set(rows)!=set(TEAMS) or set(alts)!=set(TEAMS): raise ValueError('Incomplete RB2 data')
    out=bytearray(baseline); used=set(); changes=[]
    def put(off,data,purpose):
        span=set(range(off,off+len(data)))
        if off<16 or off+len(data)>len(out) or used.intersection(span): raise ValueError('Invalid or overlapping edit')
        used.update(span);out[off:off+len(data)]=data
        changes.append({'offset':off,'length':len(data),'expected_sha256':sha(baseline[off:off+len(data)]),'replacement_sha256':sha(data),'purpose':purpose})
    for team,book in config:
        g=TEAMS[team];start=12*DESC_LEN
        put(DESC+g*DESC_LEN,library[book*DESC_LEN:(book+1)*DESC_LEN],team+' play descriptor')
        put(ART+g*ART_LEN,library[start+book*ART_LEN:start+(book+1)*ART_LEN],team+' play diagrams')
        if book!=5: continue
        row=rows[team]; alt=alts[team]
        if row['player']!=alt['player'] or row['appearance'] not in ('dark','light') or type(row['jersey']) is not int or not 0<=row['jersey']<=99: raise ValueError('Invalid RB2 identity or metadata')
        for dest,src,role in ((0,1,'TE'),(4,0,'WR1')):
            name=NAMES+(g*21+src)*16;rec=RECORDS+(g*21+src)*16;data=DATA+g*96+src*4
            put(NAMES+(g*21+dest)*16,baseline[name:name+16],team+' '+role+' name')
            display=bytearray(baseline[rec:rec+16]);display[13]=dest
            put(RECORDS+(g*21+dest)*16,display,team+' '+role+' display')
            put(DATA+g*96+dest*4,baseline[data:data+4],team+' '+role+' attributes')
        full=row['rom_full_name'].center(16).encode('ascii');surname=row['rom_surname'].ljust(8).encode('ascii')
        if len(full)!=16 or len(surname)!=8: raise ValueError('Invalid RB2 name')
        put(NAMES+(g*21+1)*16,full,team+' RB2 name')
        rec=RECORDS+(g*21+4)*16;display=bytearray(baseline[rec:rec+16]);n=row['jersey'];display[0]=(n//10)*16+n%10;display[1:9]=surname;display[13]=1;display[14:16]=b'RB'
        put(RECORDS+(g*21+1)*16,display,team+' RB2 display; statistics inherited pending verification')
        attrs=bytearray(baseline[DATA+g*96+8:DATA+g*96+12]);v=alt['ratings']
        expected={'initial_speed','acceleration_delay','maximum_speed','hitting_power','special'}
        if set(v)!=expected or any(type(v[k]) is not int or not 0<=v[k]<=(15 if k in ('initial_speed','acceleration_delay','special') else 255) for k in v): raise ValueError('Invalid approved RB2 ratings')
        attrs[0]=v['acceleration_delay']*16+v['initial_speed'];attrs[1]=v['maximum_speed'];attrs[2]=v['hitting_power'];attrs[3]=(attrs[3]&0x70)|v['special']|(0x80 if row['appearance']=='dark' else 0)
        put(DATA+g*96+4,attrs,team+' RB2 approved ratings and approximate appearance')
    return bytes(out),changes
