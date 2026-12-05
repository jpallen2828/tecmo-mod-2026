"""Graphical match setup built on the existing verified session launcher."""
import json,zipfile,sys
import tkinter as tk
from tkinter import ttk,messagebox
from PIL import Image,ImageTk
from app.phase11.core import digest,resource_root
from app.phase12.playbooks import BOOKS
from app.phase12.defaults import DEFAULTS
from .model import COLORS,TEAM_ORDER,TEAM_NAMES,TEAM_COLORS,Selection,book_description,personnel_units,team_card_text

def load_roster(app):
 with zipfile.ZipFile(app.bundle) as z:raw=z.read('runtime/phase12/approved-264.json')
 if digest(raw)!=app.manifest['files']['runtime/phase12/approved-264.json']:raise ValueError('Roster data failed verification')
 return json.loads(raw.decode('utf8'))['entries']

def image(app,name,size):
 path=resource_root()/'phase14'/name
 if not path.exists():
  from pathlib import Path
  path=Path(__file__).resolve().parents[2]/'assets/phase14'/name
 raw=path.read_bytes();expected=app.manifest.get('frontend_assets',{}).get(name)
 if expected and digest(raw)!=expected:raise ValueError('Presentation asset failed verification')
 import io
 picture=Image.open(io.BytesIO(raw)).convert('RGBA');factor=getattr(app,'presentation_scale',1.0);picture.thumbnail(tuple(round(x*factor) for x in size),Image.Resampling.LANCZOS)
 return ImageTk.PhotoImage(picture,master=app.root)

def render_matchup(app,mode):
 try:roster=load_roster(app)
 except (OSError,KeyError,ValueError,zipfile.BadZipFile) as e:messagebox.showerror('Match setup',str(e));return
 state=Selection();active=tk.IntVar(value=1);app.modal=False;app.clear();app.selected=0;app.back_action=app.render_play_modes;app._images=[]
 outer=tk.Frame(app.root,bg=COLORS['background']);outer.pack(fill='both',expand=True,padx=20,pady=10)
 title=tk.Frame(outer,bg=COLORS['background']);title.pack(fill='x')
 app.label(title,'MATCHUP',24,weight='bold',bg=COLORS['background']).pack(side='left')
 subtitle=tk.StringVar();app.label(title,'',11,COLORS['muted'],textvariable=subtitle,bg=COLORS['background']).pack(side='right')
 sides=tk.Frame(outer,bg=COLORS['background']);sides.pack(fill='x',pady=3)
 cards=[]
 for side in (1,2):
  btn=app.button(sides,'',lambda n=side:select_side(n));btn.pack(side='left',fill='x',expand=True,padx=4);cards.append(btn);app.menu_buttons.append(btn)
 grid=tk.Frame(outer,bg=COLORS['background']);grid.pack(fill='x',pady=5);team_buttons={}
 for n,team in enumerate(TEAM_ORDER):
  pic=image(app,'helmets/'+team+'.png',(100,60));app._images.append(pic)
  btn=app.button(grid,team_card_text(team),lambda t=team:choose_team(t));btn.configure(image=pic,compound='top',font=('Segoe UI',9,'bold'),padx=2,pady=2,wraplength=0,justify='center')
  btn.grid(row=n//6,column=n%6,padx=3,pady=3,sticky='nsew');grid.columnconfigure(n%6,weight=1);team_buttons[team]=btn;app.menu_buttons.append(btn)
 footer=tk.Frame(outer,bg=COLORS['background']);footer.pack(side='bottom',fill='x',pady=5)
 if sys.platform=='darwin':
  # Keep the footer reachable while allowing the complete playbook and roster
  # to be viewed on shorter displays or when the window is resized.
  viewport=tk.Frame(outer,bg=COLORS['background']);viewport.pack(fill='both',expand=True)
  scroll=ttk.Scrollbar(viewport,orient='vertical');scroll.pack(side='right',fill='y')
  canvas=tk.Canvas(viewport,bg=COLORS['background'],highlightthickness=0,yscrollcommand=scroll.set)
  canvas.pack(side='left',fill='both',expand=True);scroll.configure(command=canvas.yview)
  body=tk.Frame(canvas,bg=COLORS['background']);window=canvas.create_window((0,0),window=body,anchor='nw')
  body.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
  canvas.bind('<Configure>',lambda e:canvas.itemconfigure(window,width=e.width))
  canvas.bind_all('<MouseWheel>',lambda e:canvas.yview_scroll(-int(e.delta),'units') if canvas.winfo_exists() else None)
  canvas.bind('<Destroy>',lambda e:canvas.unbind_all('<MouseWheel>'))
 else:
  body=tk.Frame(outer,bg=COLORS['background']);body.pack(fill='both',expand=True)
 left=tk.Frame(body,bg=COLORS['panel']);left.pack(side='left',fill='both',expand=True,padx=(3,8))
 right=tk.Frame(body,bg=COLORS['panel']);right.pack(side='left',fill='both',expand=True)
 app.label(left,'OFFENSIVE PLAYBOOK',13,weight='bold',bg=COLORS['panel']).pack(anchor='w',padx=10,pady=(5,0))
 book=tk.StringVar();combo=ttk.Combobox(left,textvariable=book,state='readonly',height=13,font=('Segoe UI',11));combo.pack(fill='x',padx=10,pady=4);app.menu_buttons.append(combo)
 note=tk.StringVar();app.label(left,'',10,COLORS['muted'],textvariable=note,wraplength=530,justify='left',bg=COLORS['panel']).pack(anchor='w',padx=10)
 diagrams=tk.Frame(left,bg=COLORS['panel']);diagrams.pack(fill='both',expand=True,padx=5,pady=3);diagram_labels=[]
 for j in range(4):
  lab=tk.Label(diagrams,bg=COLORS['panel']);lab.grid(row=j//2,column=j%2,padx=2,pady=2);diagram_labels.append(lab)
 app.label(right,'ACTIVE PERSONNEL',13,weight='bold',bg=COLORS['panel']).pack(anchor='w',padx=10,pady=(5,0))
 units=tk.Frame(right,bg=COLORS['panel']);units.pack(fill='both',expand=True,padx=10,pady=3)
 offense_text=tk.StringVar();defense_text=tk.StringVar()
 for heading,variable in (('OFFENSE',offense_text),('DEFENSE',defense_text)):
  column=tk.Frame(units,bg=COLORS['panel']);column.pack(side='left',fill='both',expand=True,anchor='n')
  app.label(column,heading,10,COLORS['muted'],weight='bold',bg=COLORS['panel']).pack(anchor='w')
  app.label(column,'',10,COLORS['text'],textvariable=variable,justify='left',anchor='nw',bg=COLORS['panel']).pack(anchor='nw')
 def start():
  b1=state.resolved(1);b2=DEFAULTS[state.team2] if mode=='cpu' else state.resolved(2)
  app.start_game(False,(state.team1,b1,state.team2,b2,mode))
 for text,fn in (('START GAME',start),('BACK',app.render_play_modes)):
  b=app.button(footer,text,fn);b.configure(pady=10);b.pack(side='left',fill='x',expand=True,padx=3);app.menu_buttons.append(b)
 def select_side(side):active.set(side);refresh()
 def choose_team(team):
  try:state.team(active.get(),team)
  except ValueError:messagebox.showinfo('Team already selected','Choose a different team for each side.');return
  refresh()
 def choose_book(event=None):
  index=combo.current();side=active.get()
  if 0<=index<=12 and not (mode=='cpu' and side==2):state.book(side,None if index==0 else index-1)
  refresh()
 combo.bind('<<ComboboxSelected>>',choose_book)
 def refresh():
  side=active.get();team=getattr(state,'team'+str(side));selected=state.resolved(side)
  subtitle.set(('PLAYER 1' if side==1 else ('CPU' if mode=='cpu' else 'PLAYER 2'))+' • SELECT A TEAM AND PLAYBOOK')
  for i,button in enumerate(cards,1):
   t=getattr(state,'team'+str(i));who='PLAYER 1' if i==1 else ('CPU' if mode=='cpu' else 'PLAYER 2')
   button.configure(text=who+'    '+TEAM_NAMES[t]+'    •    '+BOOKS[state.resolved(i)],bg=TEAM_COLORS[t] if i==side else COLORS['panel'])
  for t,button in team_buttons.items():button.configure(highlightthickness=2,highlightbackground=TEAM_COLORS[t] if t==team else COLORS['panel'])
  options=['Recommended: '+BOOKS[DEFAULTS[team]]]+[name+' — '+book_description(i) for i,name in enumerate(BOOKS)]
  combo.configure(values=options,state='disabled' if mode=='cpu' and side==2 else 'readonly');choice=getattr(state,'book'+str(side));combo.current(0 if choice is None else choice+1)
  note.set(book_description(selected)+'    |    '+('2 RB / 1 WR' if selected==5 else '1 RB / 2 WR')+('    |    RECOMMENDED' if selected==DEFAULTS[team] else ''))
  offense,defense=personnel_units(roster,team,selected)
  offense_text.set('\n'.join(f'{role}  {player}' for role,player in offense));defense_text.set('\n'.join(f'{role}  {player}' for role,player in defense))
  app._play_images=[]
  for j,label in enumerate(diagram_labels):
   pic=image(app,f'plays/{selected:02}-{j}.png',(155,99));app._play_images.append(pic);label.configure(image=pic)
 refresh();app.highlight()
