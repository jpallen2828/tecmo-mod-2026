"""Native Windows parent menu; emulator windows are opened only on user action."""
import ctypes
import json
import threading
import time
import tkinter as tk
from tkinter import filedialog,messagebox,ttk
from .core import APP_VERSION,GAME_VERSION,ROM_SHA,SettingsStore,GameSession,ResourceError,prepare,resource_root,translate_settings

NAVY='#08182d'; PANEL='#102945'; ORANGE='#f47721'; WHITE='#f6f8fc'; MUTED='#abc0d2'

class Application:
    def __init__(self,home,manifest,bundle):
        self.home=home;self.manifest=manifest;self.bundle=bundle;self.store=SettingsStore(home)
        self.settings=self.store.load();self.session=GameSession(lockfile=home/'game-session.lock');self.resources=None;self.busy=False;self.modal=False
        self.root=tk.Tk();self.root.title('Tecmo Mod 2026');self.root.configure(bg=NAVY);self.root.geometry('940x720');self.root.minsize(720,560)
        try:self.root.iconbitmap(str(resource_root()/'app.ico'))
        except tk.TclError:pass
        self.root.protocol('WM_DELETE_WINDOW',self.close);self.root.bind('<Up>',lambda e:self.move(-1) if not isinstance(e.widget,ttk.Combobox) else None);self.root.bind('<Down>',lambda e:self.move(1) if not isinstance(e.widget,ttk.Combobox) else None);self.root.bind('<Return>',lambda e:self.activate() if not isinstance(e.widget,ttk.Combobox) else None)
        self.selected=0;self.menu_buttons=[];self.gamepad_last=0;self.xinput=self.load_xinput();self.render_main()
        if self.store.warning:self.status.set(self.store.warning)
        self.root.after(100,self.poll_gamepad)

    def clear(self):
        for widget in self.root.winfo_children():widget.destroy()
        self.menu_buttons=[]

    def label(self,parent,text,size=12,color=WHITE,**kw):
        return tk.Label(parent,text=text,bg=kw.pop('bg',NAVY),fg=color,font=('Segoe UI',size,kw.pop('weight','normal')),**kw)

    def button(self,parent,text,callback):
        return tk.Button(parent,text=text,command=callback,bg=PANEL,fg=WHITE,activebackground=ORANGE,activeforeground=NAVY,
                         relief='flat',bd=0,cursor='hand2',font=('Segoe UI',14,'bold'),padx=18,pady=10,takefocus=True)

    def render_main(self):
        self.modal=False;self.clear();self.selected=0
        outer=tk.Frame(self.root,bg=NAVY);outer.pack(fill='both',expand=True,padx=40,pady=20)
        self.label(outer,'TECMO MOD',34,weight='bold').pack(pady=(15,0))
        self.label(outer,'2 0 2 6   E D I T I O N',13,ORANGE,weight='bold').pack(pady=(0,20))
        tk.Frame(outer,bg=ORANGE,height=3).pack(fill='x',padx=60,pady=(0,20))
        menu=tk.Frame(outer,bg=NAVY);menu.pack(fill='both',expand=True,padx=60)
        actions=[('PLAY GAME',self.render_play_modes),('ONLINE MULTIPLAYER',self.online),('SETTINGS',self.render_settings),('CREDITS',self.render_credits),('EXIT GAME',self.close)]
        for text,action in actions:
            b=self.button(menu,text,action);b.pack(fill='x',pady=4);self.menu_buttons.append(b)
        self.status=tk.StringVar(value='Ready  â€¢  Arrow keys / Enter  â€¢  Gamepad D-pad / A')
        self.label(outer,'',10,MUTED,textvariable=self.status).pack(side='bottom',pady=(8,0))
        self.highlight()

    def move(self,n):
        if self.modal or not self.menu_buttons:return
        self.selected=(self.selected+n)%len(self.menu_buttons);self.highlight()
    def focus_control(self,control):
        if control in self.menu_buttons:
            self.selected=self.menu_buttons.index(control);self.highlight()
    def highlight(self):
        for i,b in enumerate(self.menu_buttons):
            if isinstance(b,ttk.Combobox):
                if i==self.selected:b.focus_set()
            else:b.configure(bg=ORANGE if i==self.selected else PANEL,fg=NAVY if i==self.selected else WHITE)
    def activate(self):
        if not self.modal and self.menu_buttons:
            control=self.menu_buttons[self.selected]
            if isinstance(control,ttk.Combobox):control.focus_set();control.event_generate('<Alt-Down>')
            else:control.invoke()
    def online(self):
        if not self.manifest.get('online_protocol'):
            messagebox.showinfo('Online multiplayer','Online multiplayer is planned for a future update.');return
        self.modal=True;self.clear();self.selected=0
        frame=tk.Frame(self.root,bg=NAVY);frame.pack(fill='both',expand=True,padx=60,pady=30)
        self.label(frame,'ONLINE MULTIPLAYER',23,weight='bold').pack(pady=15)
        for text,callback in (('HOST GAME',lambda:self.render_online('host')),('JOIN FRIEND',lambda:self.render_online('guest')),('BACK',self.render_main)):
            self.button(frame,text,callback).pack(fill='x',pady=5)

    def render_online(self,role='guest'):
        from app.phase12.playbooks import BOOKS,TEAMS
        from app.phase12.defaults import DEFAULTS
        import zipfile
        from .core import digest
        try:
            with zipfile.ZipFile(self.bundle) as z:raw=z.read('runtime/phase12/approved-264.json')
            if digest(raw)!=self.manifest['files']['runtime/phase12/approved-264.json']:raise ValueError('Roster data failed verification')
            roster=json.loads(raw)['entries']
        except (OSError,KeyError,ValueError,zipfile.BadZipFile) as exc:
            messagebox.showerror('Online multiplayer',str(exc));return
        self.modal=True;self.clear();self.selected=0
        f=tk.Frame(self.root,bg=NAVY);f.pack(fill='both',expand=True,padx=45,pady=15)
        self.label(f,'ONLINE MULTIPLAYER',23,weight='bold').pack(anchor='w')
        endpoint=self.manifest.get('online_endpoint')
        invite=tk.StringVar();team=tk.StringVar(value='DEN' if role=='host' else 'JAX');book=tk.StringVar();status=tk.StringVar(value='Connecting to online services...' if role=='host' else 'Enter your friend code.')
        opponent=tk.StringVar(value='Opponent: waiting');invite_label=tk.StringVar(value='Friend code: —');personnel=tk.StringVar()
        if role=='guest':
            self.label(f,'FRIEND CODE',10,MUTED).pack(anchor='w',pady=(6,0))
            tk.Entry(f,textvariable=invite,font=('Segoe UI',11)).pack(fill='x')
        self.label(f,'YOUR TEAM',10,MUTED).pack(anchor='w',pady=(4,0))
        team_combo=ttk.Combobox(f,textvariable=team,state='readonly',values=list(TEAMS),height=12,font=('Segoe UI',11));team_combo.pack(fill='x')
        self.label(f,'YOUR PLAYBOOK',10,MUTED).pack(anchor='w',pady=(4,0))
        book_combo=ttk.Combobox(f,textvariable=book,state='readonly',height=13,font=('Segoe UI',11));book_combo.pack(fill='x')
        def book_label(i):
            return BOOKS[i]+' — '+('Dual RB • 2 run / 2 pass' if i==5 else ('1 run / 3 pass' if i in (1,7) else '2 run / 2 pass'))
        def set_books():
            values=['Recommended: '+book_label(DEFAULTS[team.get()])]+[book_label(i) for i in range(len(BOOKS))]
            book_combo.configure(values=values);book_combo.current(0)
        set_books();self.label(f,'',10,MUTED,textvariable=personnel,wraplength=820,justify='left').pack(anchor='w',pady=(4,0));self.label(f,'',10,MUTED,textvariable=opponent).pack(anchor='w',pady=(3,0));self.label(f,'',10,MUTED,textvariable=invite_label).pack(anchor='w')
        self.label(f,'',10,ORANGE,textvariable=status,wraplength=820,justify='left').pack(anchor='w',pady=5)
        row=tk.Frame(f,bg=NAVY);row.pack(fill='x',pady=4)
        state={'controller':None,'role':None,'latest':None,'generation':object(),'playing':False,'connected':False,'invite':None,'team_touched':False,'last_error':None};generation=state['generation']
        def choice():
            index=book_combo.current();return DEFAULTS[team.get()] if index<=0 else index-1
        def update_personnel():
            lookup={r['role']:r['player'] for r in roster if r['team']==team.get()}
            if choice()==5:personnel.set(f"RB1 {lookup['RB1']} • RB2 {lookup['RB2']} • WR1 {lookup['WR1']} • WR2 {lookup['WR2']} sits")
            else:personnel.set(f"RB1 {lookup['RB1']} • WR1 {lookup['WR1']} • WR2 {lookup['WR2']}")
        update_personnel()
        def selection_changed(event=None):
            update_personnel()
            ctl=state['controller'];latest=state['latest'];other='guest' if state['role']=='host' else 'host'
            if ctl and latest and latest['selections'].get(other,{}).get('team')==team.get():
                messagebox.showinfo('Team already selected','The other player has selected that team. Choose a different team.')
                own=latest['selections'].get(state['role'])
                if own:team.set(own['team']);set_books()
                return
            if ctl:ctl.submit('selection',team.get(),choice())
        def team_changed(event=None):state['team_touched']=True;set_books();selection_changed()
        team_combo.bind('<<ComboboxSelected>>',team_changed);book_combo.bind('<<ComboboxSelected>>',selection_changed)
        def ready():
            ctl=state['controller'];latest=state['latest']
            if not ctl or not latest or not latest['verified'] or len(latest['selections'])!=2:return
            ctl.submit('ready',not latest['ready'].get(state['role'],False))
        def copy_code():
            if state['invite']:
                self.root.clipboard_clear();self.root.clipboard_append(state['invite']);status.set('Friend code copied.')
        def back():
            state['generation']=None
            if state['controller']:state['controller'].cancel()
            self.render_main()
        def update(kind,data):
            if state['generation'] is not generation:return
            if kind=='status':status.set(data['message'])
            elif kind=='room':
                state['connected']=True;state['role']=data['role'];state['invite']=data.get('invite')
                if state['invite']:invite_label.set('Friend code: '+state['invite'])
                status.set('Waiting for your friend...');host_button.configure(state='disabled');join_button.configure(state='disabled')
            elif kind=='selection_rejected':
                status.set(data['message'])
                if data.get('selection'):
                    team.set(data['selection']['team']);set_books();book_combo.current(data['selection']['playbook']+1);update_personnel()
            elif kind=='state':
                latest=data['state'];state['latest']=latest;other='guest' if state['role']=='host' else 'host';selection=latest['selections'].get(other)
                opponent.set('Opponent: '+(selection['team']+' — '+book_label(selection['playbook']) if selection else 'waiting'))
                if latest['identity_mismatches']:status.set('Compatibility mismatch: '+', '.join(latest['identity_mismatches']))
                elif latest['verified']:status.set('Connected. Review selections and ready up.')
                else:status.set('Waiting for both selections and compatibility verification…')
                ready_button.configure(state='normal' if latest['verified'] and len(latest['selections'])==2 else 'disabled',text='UNREADY' if latest['ready'].get(state['role']) else 'READY')
            elif kind=='latency':status.set('Opponent round-trip: '+str(data['milliseconds'])+' ms (not total input latency).')
            elif kind=='playing':
                state['playing']=True;status.set('Connected. Game in progress.');self.root.withdraw()
            elif kind=='error':state['last_error']=data['message'];status.set(data['message'])
            elif kind=='finished':
                self.online_controller=None
                self.root.deiconify();self.root.lift();state['controller']=None
                host_button.configure(state='normal');join_button.configure(state='normal');ready_button.configure(state='disabled')
                if state['playing']:
                    messagebox.showinfo('Online game ended',state['last_error'] or 'The online session ended.');self.render_main()
        def begin(role):
            if state['controller']:return
            address=endpoint
            try:
                if not address:raise ValueError('Online service is temporarily unavailable. Please try again later.')
                from app.phase13.bridge import validate_production_endpoint
                validate_production_endpoint(address)
                if role=='guest':
                    from app.phase13.protocol import validate_token
                    validate_token(invite.get())
            except ValueError as exc:messagebox.showerror('Online multiplayer',str(exc));return
            status.set('Preparing verified game…');host_button.configure(state='disabled');join_button.configure(state='disabled')
            if role=='guest' and not state['team_touched']:
                team.set('JAX');set_books();update_personnel()
            selected_team=team.get();selected_book=choice();entered_invite=invite.get().strip()
            def task():
                try:
                    result=prepare(self.home,self.bundle,self.manifest)
                    from app.phase13.coordinator import OnlineCoordinator
                    def notify(kind,data):
                        try:self.root.after(0,lambda:update(kind,data))
                        except RuntimeError:pass
                    ctl=OnlineCoordinator(self.home,result,self.manifest,self.settings,notify)
                    def launch():
                        if state['generation'] is not generation:return
                        state['controller']=ctl;self.online_controller=ctl;state['role']=role;ctl.start(address,role,entered_invite,selected_team,selected_book)
                    self.root.after(0,launch)
                except Exception as exc:
                    message=str(exc);self.root.after(0,lambda:update('error',{'message':message}));self.root.after(0,lambda:update('finished',{}))
            threading.Thread(target=task,daemon=True).start()
        host_button=self.button(row,'HOST GAME',lambda:begin('host'));host_button.configure(font=('Segoe UI',10,'bold'),pady=5);
        if role=='host':host_button.pack(side='left',padx=3)
        join_button=self.button(row,'JOIN GAME',lambda:begin('guest'));join_button.configure(font=('Segoe UI',10,'bold'),pady=5)
        if role=='guest':join_button.pack(side='left',padx=3)
        ready_button=self.button(row,'READY',ready);ready_button.configure(font=('Segoe UI',10,'bold'),pady=5,state='disabled');ready_button.pack(side='left',padx=3)
        copy_button=self.button(row,'COPY FRIEND CODE',copy_code);copy_button.configure(font=('Segoe UI',10,'bold'),pady=5)
        if role=='host':copy_button.pack(side='left',padx=3)
        self.button(row,'BACK',back).pack(side='left',padx=3)
        if role=='host' and endpoint:self.root.after(0,lambda:begin('host'))
        elif not endpoint:status.set('Online service is temporarily unavailable. Please try again later.')


    def render_settings(self):
        self.modal=True;self.clear();f=tk.Frame(self.root,bg=NAVY);f.pack(fill='both',expand=True,padx=55,pady=30)
        self.label(f,'SETTINGS',26,weight='bold').pack(anchor='w',pady=(0,14))
        vals={k:tk.BooleanVar(value=self.settings[k]) for k in ('fullscreen','integer_scale','mute','enhanced_graphics')}
        names={'fullscreen':'Fullscreen gameplay','integer_scale':'Integer scaling in fullscreen','mute':'Mute audio','enhanced_graphics':'Enhanced team graphics'}
        for k in vals:
            tk.Checkbutton(f,text=names[k],variable=vals[k],bg=NAVY,fg=WHITE,activebackground=NAVY,activeforeground=WHITE,selectcolor=PANEL,font=('Segoe UI',13)).pack(anchor='w',pady=3)
        volume=tk.IntVar(value=self.settings['volume']);self.label(f,'Volume',12).pack(anchor='w',pady=(8,0))
        tk.Scale(f,from_=0,to=100,orient='horizontal',variable=volume,length=300,bg=NAVY,fg=WHITE,highlightthickness=0,troughcolor=PANEL).pack(anchor='w')
        self.label(f,'Aspect ratio',12).pack(anchor='w',pady=(8,0));aspect=tk.StringVar(value=self.settings['aspect'])
        ttk.Combobox(f,textvariable=aspect,values=('NoStretching','Standard','Auto'),state='readonly',width=24).pack(anchor='w')
        def save():
            try:
                value={k:v.get() for k,v in vals.items()};value.update(volume=volume.get(),aspect=aspect.get())
                self.settings=self.store.save(value)
                if self.resources:translate_settings(self.resources[2],self.settings)
                self.render_main();self.status.set('Settings saved.')
            except (OSError,ValueError,ResourceError) as exc:messagebox.showerror('Settings',str(exc))
        def restore():
            from .core import DEFAULTS,restore_emulator_settings
            try:
                self.settings=DEFAULTS.copy();self.store.save(self.settings)
                runtime=self.resources[2] if self.resources else self.home/'runtime'/'mesen-2.2.1'
                if runtime.exists():restore_emulator_settings(runtime,self.settings)
                self.render_settings()
            except (OSError,ResourceError) as exc:messagebox.showerror('Settings',str(exc))
        row=tk.Frame(f,bg=NAVY);row.pack(fill='x',pady=16)
        self.button(row,'SAVE',save).pack(side='left',padx=(0,8));self.button(row,'RESTORE DEFAULTS',restore).pack(side='left',padx=8)
        self.button(row,'BACK',self.render_main).pack(side='left',padx=8)
        self.button(f,'CONFIGURE PLAYER 1 / PLAYER 2',lambda:self.start_game(True)).pack(anchor='w',pady=4)
        self.label(f,'Opens the game in windowed mode. In MesenCE choose Settings â†’ NES â†’ Input,\nconfigure each controller port, and close the game to return here.',10,MUTED,justify='left').pack(anchor='w',pady=6)

    def render_credits(self):
        self.modal=True;self.clear();f=tk.Frame(self.root,bg=NAVY);f.pack(fill='both',expand=True,padx=55,pady=30)
        self.label(f,'CREDITS',26,weight='bold').pack(anchor='w',pady=(0,20))
        text=('Tecmo Mod 2026\nProject direction, team and player decisions: James\n\n'
              'Emulation: Mesen Community Edition 2.2.1\nCopyright Â© 2014â€“2026 Sour and MesenCE contributors\nGPL-3.0-or-later; source: github.com/nesdev-org/MesenCE\n\n'
              'Team helmet artwork: supplied project references; redistribution rights unresolved.\n'
              'The original Tecmo Bowl game and NFL team marks belong to their respective owners.\n\n'
              f'Application {APP_VERSION}  â€¢  Game data {GAME_VERSION}\nROM SHA-256 {ROM_SHA}\n'
              f"Graphics pack SHA-256 {self.manifest['graphics_pack_sha256']}\n"
              'This local private build is not a public release.')
        self.label(f,text,11,MUTED,justify='left',anchor='nw',wraplength=780).pack(anchor='w',fill='both',expand=True)
        self.button(f,'BACK',self.render_main).pack(anchor='w')

    def render_play_modes(self):
        if 'runtime/phase12/playbooks.bin' not in self.manifest['files']:
            self.start_game(False);return
        self.modal=False;self.clear();self.selected=0
        f=tk.Frame(self.root,bg=NAVY);f.pack(fill='both',expand=True,padx=55,pady=30)
        self.label(f,'PLAY GAME',26,weight='bold').pack(anchor='w',pady=(0,20))
        for text,action in [('PLAY VS CPU',lambda:self.render_matchup('cpu')),('LOCAL MULTIPLAYER',lambda:self.render_matchup('local')),('ORIGINAL GAME / TOURNAMENT',lambda:self.start_game(False)),('BACK',self.render_main)]:
            b=self.button(f,text,action);b.pack(fill='x',pady=5);self.menu_buttons.append(b)
        self.status=tk.StringVar(value='Arrow keys / Enter  •  Gamepad D-pad / A')
        self.label(f,'',10,MUTED,textvariable=self.status).pack(pady=10);self.highlight()

    def render_matchup(self,mode):
        import zipfile
        from .core import digest
        from app.phase12.playbooks import BOOKS,TEAMS
        from app.phase12.defaults import DEFAULTS,REASONS
        try:
            with zipfile.ZipFile(self.bundle) as z:
                raw=z.read('runtime/phase12/approved-264.json')
            if digest(raw)!=self.manifest['files']['runtime/phase12/approved-264.json']:raise ValueError('Roster data failed verification')
            master=json.loads(raw)['entries']
        except (OSError,KeyError,ValueError,zipfile.BadZipFile) as exc:
            messagebox.showerror('Match setup',str(exc));return
        teams=list(TEAMS)
        team_names={'BUF':'Buffalo Bills','BAL':'Baltimore Ravens','JAX':'Jacksonville Jaguars','DEN':'Denver Broncos',
                    'SEA':'Seattle Seahawks','NYJ':'New York Jets','CIN':'Cincinnati Bengals','SF':'San Francisco 49ers',
                    'DET':'Detroit Lions','GB':'Green Bay Packers','CHI':'Chicago Bears','MIN':'Minnesota Vikings'}
        team_by_name={v:k for k,v in team_names.items()}
        values={'team1':'DEN','team2':'JAX','book1':None,'book2':None}
        self.modal=False;self.clear();self.selected=0
        f=tk.Frame(self.root,bg=NAVY);f.pack(fill='both',expand=True,padx=45,pady=15)
        self.label(f,'PLAY VS CPU' if mode=='cpu' else 'LOCAL MULTIPLAYER',23,weight='bold').pack(anchor='w')
        self.label(f,'Choose teams and playbooks from the dropdowns. Teams must be different.',10,MUTED).pack(anchor='w',pady=(0,5))
        rows={};details=tk.StringVar()
        def book_label(book):
            suffix='Dual RB • 2 run / 2 pass' if book==5 else ('1 run / 3 pass' if book in (1,7) else '2 run / 2 pass')
            return BOOKS[book]+' — '+suffix
        def refresh():
            for i in (1,2):
                team=values['team'+str(i)]
                rows['team'+str(i)].configure(values=[team_names[t] for t in teams])
                rows['team'+str(i)].set(team_names[team])
                options=['Recommended: '+book_label(DEFAULTS[team])]+[book_label(b) for b in range(12)]
                choice=values['book'+str(i)];index=0 if choice is None else choice+1
                rows['book'+str(i)].configure(values=options);rows['book'+str(i)].current(index)
            lines=[]
            for i in (1,2):
                team=values['team'+str(i)];book=values['book'+str(i)];book=DEFAULTS[team] if book is None else book
                lookup={r['role']:r['player'] for r in master if r['team']==team}
                if book==5: personnel=f"RB1 {lookup['RB1']}  •  RB2 {lookup['RB2']}  •  WR1 {lookup['WR1']}  •  WR2 {lookup['WR2']} sits"
                else: personnel=f"RB1 {lookup['RB1']}  •  WR1 {lookup['WR1']}  •  WR2 {lookup['WR2']}"
                lines.append(team+': '+personnel)
                if values['book'+str(i)] is None:lines.append('Recommended: '+REASONS[team])
            details.set('\n'.join(lines))
        def change_team(i):
            team=team_by_name.get(rows['team'+str(i)].get())
            if team is None:refresh();return
            if team==values['team'+str(3-i)]:
                messagebox.showinfo('Team already selected',f'{team_names[team]} is already selected for the other side. Choose a different team.')
                refresh();return
            values['team'+str(i)]=team;values['book'+str(i)]=None;refresh()
        def change_book(i):
            index=rows['book'+str(i)].current()
            if 0<=index<=12:values['book'+str(i)]=None if index==0 else index-1
            refresh()
        for key,title in [('team1','PLAYER 1 TEAM'),('book1','PLAYER 1 PLAYBOOK'),('team2',('CPU' if mode=='cpu' else 'PLAYER 2')+' TEAM'),('book2',('CPU' if mode=='cpu' else 'PLAYER 2')+' PLAYBOOK')]:
            row=tk.Frame(f,bg=NAVY);row.pack(fill='x',pady=3)
            self.label(row,title,11,weight='bold',width=20,anchor='w').pack(side='left')
            control=ttk.Combobox(row,state='readonly',font=('Segoe UI',11),takefocus=True,height=12 if key.startswith('team') else 13)
            control.pack(side='left',fill='x',expand=True);rows[key]=control
            i=int(key[-1]);control.bind('<<ComboboxSelected>>',lambda event,k=key,n=i:change_team(n) if k.startswith('team') else change_book(n))
            if key!='book2' or mode=='local':
                self.menu_buttons.append(control);control.bind('<FocusIn>',lambda event,c=control:self.focus_control(c))
            else:control.configure(state='disabled')
        self.label(f,'',10,MUTED,textvariable=details,justify='left',wraplength=820).pack(anchor='w',pady=8)
        def start():
            b1=DEFAULTS[values['team1']] if values['book1'] is None else values['book1']
            b2=DEFAULTS[values['team2']] if mode=='cpu' or values['book2'] is None else values['book2']
            self.start_game(False,(values['team1'],b1,values['team2'],b2,mode))
        for label,action in [('START GAME',start),('BACK',self.render_play_modes)]:
            b=self.button(f,label,action);b.configure(pady=5);b.pack(fill='x',pady=2);self.menu_buttons.append(b);b.bind('<FocusIn>',lambda event,c=b:self.focus_control(c))
        self.status=tk.StringVar(value='Tab moves between controls • Gamepad: up/down selects, left/right changes choices.')
        self.label(f,'',10,MUTED,textvariable=self.status).pack(pady=4);refresh();self.highlight()

    def start_game(self,configure,match=None):
        if self.busy or (self.session.process and self.session.poll() is None):return
        base=None
        if 'game/patch.json' in self.manifest['files'] and not (self.home/'builds'/'game'/'tecmo2026-branding-uniforms.nes').exists():
            selected=filedialog.askopenfilename(title='Choose your original Tecmo Bowl (USA) ROM',filetypes=[('NES ROM','*.nes'),('All files','*.*')])
            if not selected:return
            from pathlib import Path
            base=Path(selected)
        if configure:
            messagebox.showinfo('Controller configuration','MesenCE will open in windowed mode. Choose Settings â†’ NES â†’ Input, configure Port 1 and Port 2, then close MesenCE to return. Bind your connected USB or gamepad device in MesenCE.')
        self.busy=True
        if hasattr(self,'status'):self.status.set('Preparing verified game and graphicsâ€¦')
        def task():
            try:
                result=prepare(self.home,self.bundle,self.manifest,base)
                script=None
                if match is not None:
                    from app.phase12.session import prepare_session
                    exe,rom,runtime=result
                    match_rom,script,config,edits=prepare_session(self.home,rom,runtime,*match,self.manifest['graphics_manifest_sha256'])
                    result=(exe,match_rom,runtime)
                self.root.after(0,lambda:self.launch_prepared(result,configure,script))
            except Exception as exc:
                msg=str(exc);self.root.after(0,lambda:self.failed(msg))
        threading.Thread(target=task,daemon=True).start()

    def launch_prepared(self,result,configure,script=None):
        self.resources=result
        try:
            self.session.start(*result,self.settings,configure=configure,script=script);self.launch_time=time.monotonic();self.busy=False;self.root.withdraw();self.root.after(250,self.poll_session)
        except ResourceError as exc:self.failed(str(exc))
    def failed(self,msg):
        self.busy=False;self.root.deiconify();messagebox.showerror('Could not start game',msg)
    def poll_session(self):
        code=self.session.poll()
        if code is None:self.root.after(250,self.poll_session);return
        self.root.deiconify();self.root.lift()
        if code!=0 or time.monotonic()-self.launch_time<2:
            messagebox.showerror('Game ended',f'MesenCE exited early or reported an error (code {code}). Check the game and controller settings.')
        self.render_main();self.status.set('Returned from game.')
    def close(self):
        if self.busy:
            messagebox.showinfo('Preparing game','Please wait for game preparation to finish.');return
        if self.session.process and self.session.poll() is None:
            messagebox.showinfo('Game running','Close the game window to return to the menu before exiting.');return
        if getattr(self,'online_controller',None):self.online_controller.cancel()
        self.root.destroy()
    @staticmethod
    def load_xinput():
        for dll in ('xinput1_4','xinput9_1_0'):
            try:return ctypes.WinDLL(dll)
            except (OSError,AttributeError):pass
        return None
    def poll_gamepad(self):
        if self.xinput and not self.modal and self.root.state()!='withdrawn':
            class Pad(ctypes.Structure):_fields_=[('buttons',ctypes.c_ushort),('lt',ctypes.c_byte),('rt',ctypes.c_byte),('lx',ctypes.c_short),('ly',ctypes.c_short),('rx',ctypes.c_short),('ry',ctypes.c_short)]
            class State(ctypes.Structure):_fields_=[('packet',ctypes.c_uint),('pad',Pad)]
            state=State();buttons=0
            for idx in range(4):
                if self.xinput.XInputGetState(idx,ctypes.byref(state))==0:buttons=state.pad.buttons;break
            pressed=buttons & ~self.gamepad_last;self.gamepad_last=buttons
            if pressed&1:self.move(-1)
            if pressed&2:self.move(1)
            if pressed&0x000c and self.menu_buttons:
                control=self.menu_buttons[self.selected]
                if isinstance(control,ttk.Combobox):
                    options=control.cget('values');step=-1 if pressed&0x0004 else 1
                    if options:control.current((control.current()+step)%len(options));control.event_generate('<<ComboboxSelected>>')
            if pressed&0x1000:self.activate()
        self.root.after(100,self.poll_gamepad)
    def run(self):self.root.mainloop()
