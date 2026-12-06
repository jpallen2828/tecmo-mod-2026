"""Presentation-only data and deterministic selection state."""
from dataclasses import dataclass
from app.phase12.playbooks import TEAMS,BOOKS
from app.phase12.defaults import DEFAULTS
COLORS={'background':'#081522','navy':'#0D2138','panel':'#152B43','border':'#30485F','accent':'#FA7B24','text':'#FFFFFF','muted':'#AABBCD','success':'#65C994','error':'#F47D7D'}
TEAM_NAMES={'DEN':'Denver Broncos','BUF':'Buffalo Bills','JAX':'Jacksonville Jaguars','NYJ':'New York Jets','CIN':'Cincinnati Bengals','BAL':'Baltimore Ravens','SF':'San Francisco 49ers','SEA':'Seattle Seahawks','CHI':'Chicago Bears','DET':'Detroit Lions','GB':'Green Bay Packers','MIN':'Minnesota Vikings'}
TEAM_PARTS={team:name.rsplit(' ',1) for team,name in TEAM_NAMES.items()}

def team_card_text(team):
 city,nickname=TEAM_PARTS[team]
 return team+'\n'+city+'\n'+nickname

TEAM_ORDER=('DEN','BUF','JAX','NYJ','CIN','BAL','SF','SEA','CHI','DET','GB','MIN')
TEAM_COLORS={'DEN':'#FB4F14','BUF':'#397BDE','JAX':'#31A9A4','NYJ':'#499770','CIN':'#FB7B2C','BAL':'#9A78D2','SF':'#D74042','SEA':'#63C943','CHI':'#F47735','DET':'#47A8E5','GB':'#E6C64B','MIN':'#A68DD2'}
def presentation_scale(width,height):
 if width<=0 or height<=0:raise ValueError('Invalid display dimensions')
 return max(1.0,min(1.55,width/1920,height/1080))
def book_description(index):
 if index==5:return 'Dual RB • 2 run / 2 pass'
 if index in (1,7):return 'Pass heavy • 1 run / 3 pass'
 return 'Balanced • 2 run / 2 pass'
OFFENSE_STANDARD=('QB','RB1','WR1','WR2','TE','OL1','OL2','OL3','OL4')
OFFENSE_DUAL_RB=('QB','RB1','RB2','WR1','TE','OL1','OL2','OL3','OL4')
DEFENSE=('DL1','DL2','DL3','LB1','LB2','LB3','LB4','DB1','DB2')

def personnel_units(roster,team,book):
 lookup={r['role']:r['player'] for r in roster if r['team']==team}
 offense=OFFENSE_DUAL_RB if book==5 else OFFENSE_STANDARD
 def unit(roles):
  return tuple((role,lookup[role]) for role in roles)
 return unit(offense),unit(DEFENSE)

def active_personnel(roster,team,book):
 offense,defense=personnel_units(roster,team,book)
 return 'OFFENSE\n'+'\n'.join(f'{role}  {player}' for role,player in offense)+'\n\nDEFENSE\n'+'\n'.join(f'{role}  {player}' for role,player in defense)

def personnel_text_columns(roster,team,book):
 """Format each nine-player unit identically for either side of the lobby."""
 offense,defense=personnel_units(roster,team,book)
 return tuple('\n'.join(f'{role}  {player}' for role,player in unit) for unit in (offense,defense))
@dataclass
class Selection:
 team1:str='DEN'
 team2:str='JAX'
 book1:int|None=None
 book2:int|None=None
 def team(self,side,value):
  if side not in (1,2) or value not in TEAMS:raise ValueError('Invalid team')
  if value==getattr(self,'team'+str(3-side)):raise ValueError('Both sides must choose different teams')
  setattr(self,'team'+str(side),value);setattr(self,'book'+str(side),None)
 def book(self,side,index):
  if side not in (1,2) or (index is not None and (type(index) is not int or not 0<=index<len(BOOKS))):raise ValueError('Invalid playbook')
  setattr(self,'book'+str(side),index)
 def resolved(self,side):
  book=getattr(self,'book'+str(side));return DEFAULTS[getattr(self,'team'+str(side))] if book is None else book

def clipboard_friend_code(value):
 from app.phase13.protocol import validate_token
 try:return validate_token(value)
 except (TypeError,ValueError):return None

def friendly_online_error(message):
 text=str(message).lower()
 if 'friend code' in text:return 'That friend code is invalid. Check it and try again.'
 if 'room unavailable' in text:return 'That room is unavailable or the code has expired.'
 if 'mismatch' in text:return 'The games do not match or lost synchronization. Both players should use the same build.'
 if 'disconnect' in text or 'closed' in text:return 'Your friend disconnected or the room closed.'
 if 'too many' in text or 'busy' in text:return 'The online service is busy. Please try again shortly.'
 return 'Unable to connect to the online service. Please try again.'
