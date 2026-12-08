"""Native Windows parent menu; emulator windows are opened only on user action."""
import ctypes
import json
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog,messagebox,ttk
from .core import APP_VERSION,GAME_VERSION,ROM_SHA,SettingsStore,GameSession,ResourceError,prepare,resource_root,translate_settings,needs_controller_onboarding,runtime_settings_path,requires_original_import

NAVY='#081522'; PANEL='#152b43'; ORANGE='#fa7b24'; NEON_GREEN='#39ff14'; WHITE='#ffffff'; MUTED='#aabbcd'

def mac_button_background(color):
    return color if color in (ORANGE,NEON_GREEN) else '#eeeeee'

class MacButton(ttk.Button):
    """A themed button whose colors do not depend on Aqua's native palette."""
    serial=0
    def __init__(self,parent,**kw):
        type(self).serial+=1
        self.style_name=f'Tecmo{self.serial}.TButton'
        self._padx=18;self._pady=10;self._background='#eeeeee';self._border='#7d8790'
        self._style=ttk.Style(parent)
        super().__init__(parent,style=self.style_name,**kw)
        self._update_style()
    def _update_style(self):
        selected=self._background in (ORANGE,NEON_GREEN)
        self._style.configure(self.style_name,background=self._background,foreground='#000000',
                              bordercolor=self._border,lightcolor=self._background,darkcolor=self._background,
                              padding=(self._padx,self._pady))
        self._style.map(self.style_name,background=[('disabled','#d0d0d0'),('pressed',self._background if selected else '#f5a252'),('active',self._background if selected else '#ffce9d')],
                        foreground=[('disabled','#454545'),('pressed','#000000'),('active','#000000')])
    def configure(self,cnf=None,**kw):
        if cnf is not None:return super().configure(cnf,**kw)
        if 'bg' in kw:self._background=mac_button_background(kw.pop('bg'))
        kw.pop('fg',None)
        if 'highlightbackground' in kw:self._border=kw.pop('highlightbackground')
        kw.pop('highlightthickness',None);kw.pop('wraplength',None);kw.pop('justify',None)
        if 'padx' in kw:self._padx=kw.pop('padx')
        if 'pady' in kw:self._pady=kw.pop('pady')
        if 'font' in kw:self._style.configure(self.style_name,font=kw.pop('font'))
        self._update_style()
        return super().configure(**kw)

def initial_window_size(screen_width,screen_height):
    """Use a taller normal window while keeping it within typical displays."""
    return min(1440,max(900,screen_width-80)),min(1120,max(600,screen_height-80))

class Application:
    def __init__(self,home,manifest,bundle):
        self.home=home;self.manifest=manifest;self.bundle=bundle;self.store=SettingsStore(home);self.configuring=False;self.back_action=None
        marker=home/'first-run.json';pending=home/'first-run-pending.json'
        self.new_install=needs_controller_onboarding(home,self.store.path)
        if self.new_install:
            from .core import atomic_write
            atomic_write(pending,b'{"controller_setup":"pending","version":2}\n')
        self.settings=self.store.load();self.session=GameSession(lockfile=home/'game-session.lock');self.resources=None;self.busy=False;self.modal=False;self.closing=False
        self.root=tk.Tk();self.root.title('Tecmo Mod 2026');self.root.configure(bg=NAVY);width,height=initial_window_size(self.root.winfo_screenwidth(),self.root.winfo_screenheight());self.root.geometry(f'{width}x{height}');self.root.minsize(900,600)
        self.root.bind('<Escape>',self.escape_fullscreen)
        self.presentation_scale=1.0
        style=ttk.Style(self.root);style.theme_use('clam');style.configure('TCombobox',fieldbackground=PANEL,background=PANEL,foreground=WHITE,arrowcolor=ORANGE,selectbackground=PANEL,selectforeground=WHITE)
        if sys.platform=='darwin':
            style.map('TCombobox',fieldbackground=[('disabled','#34495e'),('readonly',PANEL)],foreground=[('disabled','#ffffff'),('readonly',WHITE)],selectbackground=[('readonly',PANEL)],selectforeground=[('readonly',WHITE)])
            style.configure('Tecmo.TCheckbutton',background=PANEL,foreground=WHITE,indicatorcolor='#eeeeee')
            style.map('Tecmo.TCheckbutton',background=[('active',PANEL),('disabled',PANEL)],foreground=[('disabled','#aabbcd'),('active',WHITE)])
            self.root.option_add('*TCombobox*Listbox.background',PANEL);self.root.option_add('*TCombobox*Listbox.foreground',WHITE)
            self.root.option_add('*TCombobox*Listbox.selectBackground',ORANGE);self.root.option_add('*TCombobox*Listbox.selectForeground','#000000')
        try:self.root.iconbitmap(str(resource_root()/'app.ico'))
        except tk.TclError:pass
        self.root.protocol('WM_DELETE_WINDOW',self.close);self.root.bind('<Up>',lambda e:self.move(-1) if not isinstance(e.widget,ttk.Combobox) else None);self.root.bind('<Down>',lambda e:self.move(1) if not isinstance(e.widget,ttk.Combobox) else None);self.root.bind('<Return>',lambda e:self.activate() if not isinstance(e.widget,(ttk.Combobox,tk.Entry)) else None)
        from app.phase14.input import platform_gamepad
        self.generic_gamepad=platform_gamepad(runtime_settings_path(self.home,self.manifest))
        self.selected=0;self.menu_buttons=[];self.gamepad_last=0;self.xinput=self.load_xinput();self.render_splash()
        self.root.after(100,self.poll_gamepad)

    def escape_fullscreen(self,event=None):
        if self.back_action:self.back_action()
    def render_splash(self):
        self.modal=True;self.clear();self.root.configure(bg=NAVY)
        f=tk.Frame(self.root,bg=NAVY);f.place(relx=.5,rely=.5,anchor='center')
        try:
            from app.phase14.matchup import image
            self._splash=image(self,'emblem-512.png',(240,240));tk.Label(f,image=self._splash,bg=NAVY).pack()
        except (OSError,ValueError):pass
        self.label(f,'TECMO MOD',32,weight='bold').pack(pady=(15,0));self.label(f,'2026 EDITION',14,ORANGE,weight='bold').pack()
        self.root.after(700,self.finish_splash)
    def finish_splash(self):
        if self.manifest.get('profile')=='public' and requires_original_import(self.home,self.manifest):
            self.begin_original_import();return
        self.finish_onboarding()
    def finish_onboarding(self):
        if self.new_install and not (self.home/'first-run.json').exists():self.render_welcome()
        else:self.render_main()
    def begin_original_import(self):
        messagebox.showinfo('Original game required','Choose your lawfully obtained Tecmo Bowl (USA) PRG0 ROM. The original file will not be changed.')
        selected=filedialog.askopenfilename(title='Choose your original Tecmo Bowl (USA) ROM',filetypes=[('NES ROM','*.nes'),('All files','*.*')])
        if not selected:self.render_main();return
        from pathlib import Path
        self.modal=True
        def task():
            try:
                result=prepare(self.home,self.bundle,self.manifest,Path(selected))
                if not self.closing:self.root.after(0,lambda:self.original_import_finished(result))
            except Exception as exc:
                msg=str(exc)
                if not self.closing:self.root.after(0,lambda:self.original_import_failed(msg))
        threading.Thread(target=task,daemon=True).start()
    def original_import_finished(self,result):
        self.resources=result;self.finish_onboarding()
    def original_import_failed(self,msg):
        self.render_main();messagebox.showerror('Could not import original game',msg)
    def render_welcome(self):
        self.modal=False;self.clear();self.selected=0;self.back_action=None
        f=tk.Frame(self.root,bg=NAVY);f.pack(expand=True,fill='both',padx=70,pady=50)
        self.label(f,'WELCOME TO TECMO MOD 2026',28,weight='bold').pack(pady=20)
        self.label(f,'Set up your controllers now, or skip and configure them later in Settings.',14,MUTED,wraplength=800).pack(pady=15)
        def skip():
            from .core import atomic_write
            atomic_write(self.home/'first-run.json',b'{"controller_setup":"skipped"}\n');self.new_install=False;self.render_main()
        for text,action in [('CONFIGURE CONTROLLERS',lambda:self.start_game(True)),('SKIP FOR NOW',skip)]:
            b=self.button(f,text,action);b.pack(fill='x',pady=5);self.menu_buttons.append(b)
        self.highlight()

    def clear(self):
        for widget in self.root.winfo_children():widget.destroy()
        self.menu_buttons=[];self._online_team_var=None;self._online_opponent_team=None

    def label(self,parent,text,size=12,color=WHITE,**kw):
        return tk.Label(parent,text=text,bg=kw.pop('bg',NAVY),fg=color,font=('Segoe UI',size,kw.pop('weight','normal')),**kw)

    def button(self,parent,text,callback):
        def activate():
            self.play_menu_sound('confirm');callback()
        if sys.platform=='darwin':
            button=MacButton(parent,text=text,command=activate,takefocus=True)
            button.configure(font=('Segoe UI',14,'bold'))
            return button
        return tk.Button(parent,text=text,command=activate,bg=PANEL,fg=WHITE,activebackground=ORANGE,activeforeground=NAVY,
                         relief='flat',bd=0,cursor='hand2',font=('Segoe UI',14,'bold'),padx=18,pady=10,takefocus=True)

    def checkbutton(self,parent,**kw):
        if sys.platform=='darwin':
            for key in ('bg','fg','selectcolor','activebackground','activeforeground','font'):kw.pop(key,None)
            return ttk.Checkbutton(parent,style='Tecmo.TCheckbutton',**kw)
        return tk.Checkbutton(parent,**kw)

    def play_menu_sound(self,name):
        if not self.settings.get('menu_sounds',True):return
        try:
            path=resource_root()/'phase14'/'sounds'/(name+'.wav')
            if not path.is_file():return
            if sys.platform=='darwin':
                previous=getattr(self,'menu_sound_process',None)
                if previous and previous.poll() is None:previous.terminate()
                self.menu_sound_process=subprocess.Popen(['/usr/bin/afplay',str(path)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            else:
                import winsound
                winsound.PlaySound(str(path),winsound.SND_FILENAME|winsound.SND_ASYNC|winsound.SND_NODEFAULT)
        except (OSError,ImportError,RuntimeError):pass

    def render_main(self):
        self.modal=False;self.clear();self.selected=0;self.back_action=None
        outer=tk.Frame(self.root,bg=NAVY);outer.pack(fill='both',expand=True,padx=40,pady=20)
        header=tk.Frame(outer,bg=NAVY);header.pack(fill='x',pady=(0,12))
        try:
            from app.phase14.matchup import image
            self._main_logo=image(self,'emblem-512.png',(120,120));tk.Label(header,image=self._main_logo,bg=NAVY).pack(side='left',padx=(0,20))
        except (OSError,ValueError):pass
        identity=tk.Frame(header,bg=NAVY);identity.pack(side='left')
        self.label(identity,'TECMO MOD',34,weight='bold').pack(anchor='w')
        self.label(identity,'2026 EDITION  •  CLASSIC FOOTBALL. MODERN ERA.',12,ORANGE,weight='bold').pack(anchor='w')
        tk.Frame(outer,bg=ORANGE,height=3).pack(fill='x',pady=(0,12))
        menu=tk.Frame(outer,bg=NAVY);menu.pack(fill='both',expand=True)
        actions=[('PLAY NOW',self.render_play_modes),('ONLINE MULTIPLAYER',self.online),('TOURNAMENT',lambda:self.start_game(False)),('SETTINGS',self.render_settings),('CONFIGURE CONTROLLERS',lambda:self.start_game(True)),('CREDITS',self.render_credits),('EXIT GAME',self.close)]
        for text,action in actions:
            b=self.button(menu,text,action);b.configure(pady=9);b.pack(fill='x',pady=3);self.menu_buttons.append(b)
        self.status=tk.StringVar(value='Arrow keys / Enter  •  Gamepad D-pad / A')
        self.label(outer,'',10,MUTED,textvariable=self.status).pack(side='bottom',pady=(8,0));self.highlight()

    def move(self,n):
        if self.modal or not self.menu_buttons:return
        self.selected=(self.selected+n)%len(self.menu_buttons);self.play_menu_sound('move');self.highlight()
    def focus_control(self,control):
        if control in self.menu_buttons:
            self.selected=self.menu_buttons.index(control);self.highlight()
    def highlight(self):
        for i,b in enumerate(self.menu_buttons):
            if isinstance(b,(ttk.Combobox,ttk.Checkbutton)):
                if i==self.selected:b.focus_set()
            elif getattr(b,'_tecmo_team',None) and getattr(self,'_online_team_var',None) is not None:
                chosen=b._tecmo_team==self._online_team_var.get()
                opponent=b._tecmo_team==getattr(self,'_online_opponent_team',None)
                b.configure(bg=ORANGE if chosen else NEON_GREEN if opponent else PANEL,fg=NAVY if chosen or opponent else WHITE)
            else:b.configure(bg=ORANGE if i==self.selected else PANEL,fg=NAVY if i==self.selected else WHITE)
    def activate(self):
        if not self.modal and self.menu_buttons:
            control=self.menu_buttons[self.selected]
            if isinstance(control,ttk.Combobox):control.focus_set();control.event_generate('<Alt-Down>')
            else:control.invoke()
    def online(self):
        if not self.manifest.get('online_protocol'):
            messagebox.showerror('Online multiplayer','Online configuration is missing from this installation. Please reinstall the app.');return
        self.modal=False;self.clear();self.selected=0;self.back_action=self.render_main
        frame=tk.Frame(self.root,bg=NAVY);frame.pack(fill='both',expand=True,padx=60,pady=30)
        self.label(frame,'ONLINE MULTIPLAYER',23,weight='bold').pack(pady=15)
        for text,callback in (('HOST GAME',lambda:self.render_online('host')),('JOIN FRIEND',lambda:self.render_online('guest')),('HOST LAN GAME',lambda:self.render_online('host',lan=True)),('JOIN LAN GAME',lambda:self.render_online('guest',lan=True)),('BACK',self.render_main)):
            button=self.button(frame,text,callback);button.pack(fill='x',pady=5);self.menu_buttons.append(button)
        self.highlight()

    def render_online(self,role='guest',lan=False):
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
        self.modal=False;self.clear();self.selected=0;self.back_action=getattr(self,'online',self.render_main)
        if sys.platform=='darwin':
            outer=tk.Frame(self.root,bg=NAVY);outer.pack(fill='both',expand=True,padx=45,pady=15)
            row=tk.Frame(outer,bg=NAVY);row.pack(side='bottom',fill='x',pady=4)
            viewport=tk.Frame(outer,bg=NAVY);viewport.pack(fill='both',expand=True)
            scroll=ttk.Scrollbar(viewport,orient='vertical');scroll.pack(side='right',fill='y')
            canvas=tk.Canvas(viewport,bg=NAVY,highlightthickness=0,yscrollcommand=scroll.set)
            canvas.pack(side='left',fill='both',expand=True);scroll.configure(command=canvas.yview)
            f=tk.Frame(canvas,bg=NAVY);window=canvas.create_window((0,0),window=f,anchor='nw')
            f.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
            canvas.bind('<Configure>',lambda e:canvas.itemconfigure(window,width=e.width))
        else:
            f=tk.Frame(self.root,bg=NAVY);f.pack(fill='both',expand=True,padx=45,pady=15)
        self.label(f,'LAN MULTIPLAYER' if lan else 'ONLINE MULTIPLAYER',23,weight='bold').pack(anchor='w')
        endpoint=self.manifest.get('online_endpoint')
        invite=tk.StringVar();team=tk.StringVar(value='DEN' if role=='host' else 'JAX');book=tk.StringVar();status=tk.StringVar(value=('Starting LAN lobby...' if lan else 'Connecting to online services...') if role=='host' else ('Enter the LAN code.' if lan else 'Enter your friend code.'))
        opponent=tk.StringVar(value='Opponent: waiting');invite_label=tk.StringVar(value='Friend code: —');personnel=tk.StringVar();online_offense=tk.StringVar();online_defense=tk.StringVar();friend_offense=tk.StringVar();friend_defense=tk.StringVar()
        if role=='guest':
            self.label(f,'LAN CODE' if lan else 'FRIEND CODE',10,MUTED).pack(anchor='w',pady=(6,0))
            entry=tk.Entry(f,textvariable=invite,font=('Segoe UI',15),bg=PANEL,fg=WHITE,insertbackground=WHITE);entry.pack(fill='x')
            def paste_code(event=None):
                try:
                    if lan:
                        from app.phase13.lan import parse_lan_invite
                        value=parse_lan_invite(self.root.clipboard_get()).encode()
                    else:
                        from app.phase14.model import clipboard_friend_code
                        value=clipboard_friend_code(self.root.clipboard_get())
                    if value:invite.set(value)
                except (tk.TclError,ValueError):pass
            entry.bind('<Button-1>',paste_code)
        self.label(f,'YOUR TEAM',10,MUTED).pack(anchor='w',pady=(4,0))
        team_combo=ttk.Combobox(f,textvariable=team,state='readonly',values=list(TEAMS),height=12,font=('Segoe UI',11));team_combo.pack(fill='x')
        if self.manifest.get('frontend_assets'):
            from app.phase14.matchup import image
            from app.phase14.model import TEAM_ORDER,TEAM_NAMES
            team_combo.pack_forget();team_grid=tk.Frame(f,bg=NAVY);team_grid.pack(fill='x');self._online_images=[];self._online_team_var=team
            for index,code in enumerate(TEAM_ORDER):
                pic=image(self,'helmets/'+code+'.png',(65,38));self._online_images.append(pic)
                def choose_team(value=code):
                    team.set(value);team_changed()
                card=self.button(team_grid,code,choose_team);card._tecmo_team=code;card.configure(image=pic,compound='top',font=('Segoe UI',9,'bold'),padx=2,pady=1);card.grid(row=index//6,column=index%6,padx=2,pady=2,sticky='nsew');team_grid.columnconfigure(index%6,weight=1);self.menu_buttons.append(card)
        self.label(f,'YOUR PLAYBOOK',10,MUTED).pack(anchor='w',pady=(4,0))
        book_combo=ttk.Combobox(f,textvariable=book,state='readonly',height=13,font=('Segoe UI',11));book_combo.pack(fill='x');self.menu_buttons.append(book_combo)
        diagram_labels=[]
        if self.manifest.get('frontend_assets'):
            diagram_row=tk.Frame(f,bg=NAVY);diagram_row.pack(fill='x',pady=2)
            for _ in range(4):
                item=tk.Label(diagram_row,bg=NAVY);item.pack(side='left',expand=True);diagram_labels.append(item)
        def book_label(i):
            return BOOKS[i]+' — '+('Dual RB • 2 run / 2 pass' if i==5 else ('1 run / 3 pass' if i in (1,7) else '2 run / 2 pass'))
        def set_books():
            values=['Recommended: '+book_label(DEFAULTS[team.get()])]+[book_label(i) for i in range(len(BOOKS))]
            book_combo.configure(values=values);book_combo.current(0)
        set_books();own_picture=None;opponent_picture=None
        if self.manifest.get('frontend_assets'):
            sides=tk.Frame(f,bg=NAVY);sides.pack(fill='x',pady=3)
            sides.columnconfigure(0,weight=1,uniform='online_sides');sides.columnconfigure(1,weight=1,uniform='online_sides')
            own_panel=tk.Frame(sides,bg=PANEL);own_panel.grid(row=0,column=0,sticky='nsew',padx=(0,4))
            other_panel=tk.Frame(sides,bg=PANEL);other_panel.grid(row=0,column=1,sticky='nsew',padx=(4,0))
            self.label(own_panel,'YOU',10,ORANGE,weight='bold',bg=PANEL).pack(anchor='w',padx=6)
            own_picture=tk.Label(own_panel,bg=PANEL);own_picture.pack(side='left',padx=4)
            unit_columns=tk.Frame(own_panel,bg=PANEL);unit_columns.pack(side='left',fill='x',expand=True)
            for heading,variable in (('OFFENSE',online_offense),('DEFENSE',online_defense)):
                column=tk.Frame(unit_columns,bg=PANEL);column.pack(side='left',fill='both',expand=True,anchor='n')
                self.label(column,heading,8,MUTED,weight='bold',bg=PANEL).pack(anchor='w')
                self.label(column,'',8,WHITE,textvariable=variable,justify='left',anchor='nw',bg=PANEL).pack(anchor='nw')
            self.label(other_panel,'FRIEND',10,ORANGE,weight='bold',bg=PANEL).pack(anchor='w',padx=6)
            self.label(other_panel,'',8,MUTED,textvariable=opponent,wraplength=460,justify='left',bg=PANEL).pack(side='bottom',anchor='w',padx=6)
            opponent_picture=tk.Label(other_panel,bg=PANEL);opponent_picture.pack(side='left',padx=4)
            friend_columns=tk.Frame(other_panel,bg=PANEL);friend_columns.pack(side='left',fill='x',expand=True)
            for heading,variable in (('OFFENSE',friend_offense),('DEFENSE',friend_defense)):
                column=tk.Frame(friend_columns,bg=PANEL);column.pack(side='left',fill='both',expand=True,anchor='n')
                self.label(column,heading,8,MUTED,weight='bold',bg=PANEL).pack(anchor='w')
                self.label(column,'',8,WHITE,textvariable=variable,justify='left',anchor='nw',bg=PANEL).pack(anchor='nw')
        else:
            self.label(f,'',10,MUTED,textvariable=personnel,wraplength=820,justify='left').pack(anchor='w',pady=(4,0))
            self.label(f,'',10,MUTED,textvariable=opponent).pack(anchor='w',pady=(3,0))
        self.label(f,'',10,ORANGE,textvariable=invite_label,wraplength=900,justify='left').pack(anchor='w')
        self.label(f,'',10,ORANGE,textvariable=status,wraplength=820,justify='left').pack(anchor='w',pady=5)
        if sys.platform!='darwin':row=tk.Frame(f,bg=NAVY);row.pack(fill='x',pady=4)
        state={'controller':None,'connecting':False,'role':None,'latest':None,'generation':object(),'playing':False,'connected':False,'invite':None,'team_touched':False,'last_error':None};generation=state['generation']
        def choice():
            index=book_combo.current();return DEFAULTS[team.get()] if index<=0 else index-1
        def update_personnel():
            self.highlight()
            from app.phase14.model import personnel_text_columns
            offense,defense=personnel_text_columns(roster,team.get(),choice())
            online_offense.set(offense);online_defense.set(defense)
            personnel.set('OFFENSE\n'+online_offense.get()+'\n\nDEFENSE\n'+online_defense.get())
            if diagram_labels:
                from app.phase14.matchup import image
                if own_picture is not None:
                    self._online_own_helmet=image(self,'helmets/'+team.get()+'.png',(90,60));own_picture.configure(image=self._online_own_helmet)
                self._online_diagrams=[]
                for j,label in enumerate(diagram_labels):
                    pic=image(self,f'plays/{choice():02}-{j}.png',(120,76));self._online_diagrams.append(pic);label.configure(image=pic)
        update_personnel()
        def selection_changed(event=None):
            update_personnel()
            ctl=state['controller'];latest=state['latest'];other='guest' if state['role']=='host' else 'host'
            if ctl and latest and latest['selections'].get(other,{}).get('team')==team.get():
                messagebox.showinfo('Team already selected','The other player has selected that team. Choose a different team.')
                own=latest['selections'].get(state['role'])
                if own:team.set(own['team']);set_books();book_combo.current(own['playbook']+1);update_personnel()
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
                self.root.clipboard_clear();self.root.clipboard_append(state['invite']);status.set('LAN code copied.' if lan else 'Friend code copied.')
        def back():
            state['generation']=None
            if state['controller']:
                state['controller'].shutdown();self.online_controller=None
            self.online()
        def update(kind,data):
            if state['generation'] is not generation:return
            if kind=='status':status.set(data['message'])
            elif kind=='room':
                state['connected']=True;state['role']=data['role'];state['invite']=data.get('invite')
                if state['invite']:invite_label.set(('LAN code: ' if lan else 'Friend code: ')+state['invite'])
                status.set('Waiting for your friend...');host_button.configure(state='disabled');join_button.configure(state='disabled')
            elif kind=='selection_rejected':
                status.set(data['message'])
                if data.get('selection'):
                    team.set(data['selection']['team']);set_books();book_combo.current(data['selection']['playbook']+1);update_personnel()
            elif kind=='state':
                latest=data['state'];state['latest']=latest;other='guest' if state['role']=='host' else 'host';selection=latest['selections'].get(other)
                self._online_opponent_team=selection['team'] if selection else None;self.highlight()
                if selection and self.manifest.get('frontend_assets'):
                    from app.phase14.model import TEAM_NAMES,personnel_text_columns
                    other_role='host' if state['role']=='guest' else 'guest'
                    ready_text='READY' if latest['ready'].get(other_role) else 'NOT READY'
                    if opponent_picture is not None:
                        from app.phase14.matchup import image
                        self._online_other_helmet=image(self,'helmets/'+selection['team']+'.png',(90,60));opponent_picture.configure(image=self._online_other_helmet)
                    offense,defense=personnel_text_columns(roster,selection['team'],selection['playbook']);friend_offense.set(offense);friend_defense.set(defense)
                    opponent.set(TEAM_NAMES[selection['team']]+'  •  '+book_label(selection['playbook'])+'  •  '+ready_text)
                else:
                    friend_offense.set('');friend_defense.set('')
                    if opponent_picture is not None:opponent_picture.configure(image='')
                    opponent.set('Opponent: '+(selection['team']+' — '+book_label(selection['playbook']) if selection else 'waiting'))
                if latest['identity_mismatches']:status.set('Compatibility mismatch: '+', '.join(latest['identity_mismatches']))
                elif latest['verified']:status.set('Connected. Review selections and ready up.')
                else:status.set('Waiting for both selections and compatibility verification…')
                ready_button.configure(state='normal' if latest['verified'] and len(latest['selections'])==2 else 'disabled',text='UNREADY' if latest['ready'].get(state['role']) else 'READY')
            elif kind=='latency':status.set('Opponent round-trip: '+str(data['milliseconds'])+' ms (not total input latency).')
            elif kind=='playing':
                state['playing']=True;status.set('Connected. Game in progress.');self.root.withdraw()
            elif kind=='error':
                from app.phase14.model import friendly_online_error
                state['last_error']=('LAN connection failed. Check that both devices share the same network and allow Tecmo Mod on your private network.' if lan else friendly_online_error(data['message']));status.set(state['last_error'])
            elif kind=='finished':
                self.online_controller=None
                self._online_opponent_team=None;self.highlight();friend_offense.set('');friend_defense.set('');opponent.set('Opponent: waiting')
                if opponent_picture is not None:opponent_picture.configure(image='')
                self.root.deiconify();self.root.lift();state['controller']=None;state['connecting']=False
                host_button.configure(state='normal');join_button.configure(state='normal');ready_button.configure(state='disabled')
                if state['playing']:
                    messagebox.showinfo('Online game ended',state['last_error'] or 'The online session ended.');self.render_main()
        def begin(role):
            if state['controller'] or state['connecting']:return
            address=endpoint
            try:
                if lan:
                    if role=='guest':
                        from app.phase13.lan import parse_lan_invite
                        parse_lan_invite(invite.get())
                elif not address:raise ValueError('Online service is temporarily unavailable. Please try again later.')
                elif self.manifest.get('local_staging_only'):
                    from app.phase13.local_staging import validate_local_staging
                    validate_local_staging(self.manifest)
                else:
                    from app.phase13.bridge import validate_production_endpoint
                    validate_production_endpoint(address)
                if role=='guest' and not lan:
                    from app.phase13.protocol import validate_token
                    validate_token(invite.get())
            except ValueError as exc:messagebox.showerror('Online multiplayer',str(exc));return
            state['connecting']=True;status.set('Preparing verified game…');host_button.configure(state='disabled');join_button.configure(state='disabled')
            if role=='guest' and not state['team_touched']:
                team.set('JAX');set_books();update_personnel()
            entered_invite=invite.get().strip()
            def task():
                try:
                    result=prepare(self.home,self.bundle,self.manifest)
                    from app.phase13.coordinator import OnlineCoordinator
                    def notify(kind,data):
                        try:self.root.after(0,lambda:update(kind,data))
                        except RuntimeError:pass
                    if self.manifest.get('local_staging_only'):
                        from app.phase13.local_staging import validate_local_staging
                        staging_policy=validate_local_staging(self.manifest)
                    else:staging_policy=None
                    ctl=OnlineCoordinator(self.home,result,self.manifest,self.settings,notify,v3_approved=staging_policy)
                    def launch():
                        if state['generation'] is not generation:return
                        state['controller']=ctl;self.online_controller=ctl;state['role']=role
                        if lan:ctl.start(address,role,entered_invite,team.get(),choice(),lan=True)
                        else:ctl.start(address,role,entered_invite,team.get(),choice())
                    self.root.after(0,launch)
                except Exception as exc:
                    message=str(exc);self.root.after(0,lambda:update('error',{'message':message}));self.root.after(0,lambda:update('finished',{}))
            threading.Thread(target=task,daemon=True).start()
        host_button=self.button(row,'HOST GAME',lambda:begin('host'));host_button.configure(font=('Segoe UI',10,'bold'),pady=5);
        if role=='host':host_button.pack(side='left',padx=3)
        join_button=self.button(row,'JOIN GAME',lambda:begin('guest'));join_button.configure(font=('Segoe UI',10,'bold'),pady=5)
        if role=='guest':join_button.pack(side='left',padx=3)
        ready_button=self.button(row,'READY',ready);ready_button.configure(font=('Segoe UI',10,'bold'),pady=5,state='disabled');ready_button.pack(side='left',padx=3)
        copy_button=self.button(row,'COPY LAN CODE' if lan else 'COPY FRIEND CODE',copy_code);copy_button.configure(font=('Segoe UI',10,'bold'),pady=5)
        if role=='host':copy_button.pack(side='left',padx=3)
        back_button=self.button(row,'BACK',back);back_button.pack(side='left',padx=3)
        self.menu_buttons.extend(([host_button,copy_button] if role=='host' else [join_button])+[ready_button,back_button]);self.highlight()
        if role=='guest':
            def auto_join(*_):
                if state['generation'] is not generation or state['connecting'] or state['controller']:return
                if lan:
                    from app.phase13.lan import parse_lan_invite
                    try:parse_lan_invite(invite.get())
                    except ValueError:return
                else:
                    from app.phase14.model import clipboard_friend_code
                    if not clipboard_friend_code(invite.get()):return
                begin('guest')
            invite.trace_add('write',auto_join)
        if role=='host' and (endpoint or lan):self.root.after(0,lambda:begin('host'))
        elif not endpoint and not lan:status.set('Online service is temporarily unavailable. Please try again later.')


    def render_settings(self):
        self.modal=False;self.clear();self.selected=0;self.back_action=self.render_main
        f=tk.Frame(self.root,bg=NAVY);f.pack(fill='both',expand=True,padx=50,pady=20)
        self.label(f,'SETTINGS',25,weight='bold').pack(anchor='w',pady=(0,10))
        section=tk.Frame(f,bg=NAVY);section.pack(fill='x');body=tk.Frame(f,bg=PANEL);body.pack(fill='both',expand=True,pady=8)
        footer=tk.Frame(f,bg=NAVY);footer.pack(fill='x')
        draft=dict(self.settings);choice=tk.StringVar(value='DISPLAY');self._settings_controls=[];settings_buttons=[]
        def show(name):
            for control in settings_buttons:
                if control in self.menu_buttons:self.menu_buttons.remove(control)
            settings_buttons.clear();choice.set(name)
            def register(control):
                settings_buttons.append(control);self.menu_buttons.insert(min(4,len(self.menu_buttons)),control)
            for widget in body.winfo_children():widget.destroy()
            if name=='DISPLAY':
                self.label(body,'DISPLAY',18,weight='bold',bg=PANEL).pack(anchor='w',padx=20,pady=10)
                for key,label in [('integer_scale','Use integer scaling in fullscreen'),('enhanced_graphics','Enhanced team graphics')]:
                    var=tk.BooleanVar(value=draft[key]);self._settings_controls.append(var)
                    check=self.checkbutton(body,text=label,variable=var,command=lambda k=key,v=var:draft.update({k:v.get()}),bg=PANEL,fg=WHITE,selectcolor=NAVY,activebackground=PANEL,activeforeground=WHITE,font=('Segoe UI',12));check.pack(anchor='w',padx=20,pady=6);register(check)
                self.label(body,'Aspect ratio',12,bg=PANEL).pack(anchor='w',padx=20,pady=(10,0))
                labels={'Original proportions':'NoStretching','Standard':'Standard','Automatic':'Auto'};current=next((k for k,v in labels.items() if v==draft['aspect']),'Original proportions')
                v=tk.StringVar(value=current);self._settings_controls.append(v);c=ttk.Combobox(body,textvariable=v,values=list(labels),state='readonly',width=28);c.pack(anchor='w',padx=20);c.bind('<<ComboboxSelected>>',lambda e:draft.update(aspect=labels[v.get()]));register(c)
            elif name=='AUDIO':
                self.label(body,'GAME AUDIO',18,weight='bold',bg=PANEL).pack(anchor='w',padx=20,pady=10)
                mute=tk.BooleanVar(value=draft['mute']);volume=tk.IntVar(value=draft['volume']);self._settings_controls.extend((mute,volume))
                menu_sound=tk.BooleanVar(value=draft['menu_sounds']);self._settings_controls.append(menu_sound)
                soundcheck=self.checkbutton(body,text='Menu sound effects',variable=menu_sound,command=lambda:draft.update(menu_sounds=menu_sound.get()),bg=PANEL,fg=WHITE,selectcolor=NAVY,activebackground=PANEL,activeforeground=WHITE,font=('Segoe UI',12));soundcheck.pack(anchor='w',padx=20);register(soundcheck)
                check=self.checkbutton(body,text='Mute game audio',variable=mute,command=lambda:draft.update(mute=mute.get()),bg=PANEL,fg=WHITE,selectcolor=NAVY,activebackground=PANEL,activeforeground=WHITE,font=('Segoe UI',12));check.pack(anchor='w',padx=20);register(check)
                if sys.platform=='darwin':
                    volume_row=tk.Frame(body,bg=PANEL);volume_row.pack(anchor='w',padx=20)
                    ttk.Scale(volume_row,from_=0,to=100,orient='horizontal',variable=volume,command=lambda value:draft.update(volume=int(float(value))),length=300).pack(side='left')
                    self.label(volume_row,'',12,WHITE,textvariable=volume,bg=PANEL).pack(side='left',padx=8)
                else:
                    tk.Scale(body,from_=0,to=100,orient='horizontal',variable=volume,command=lambda value:draft.update(volume=int(float(value))),length=300,bg=PANEL,fg=WHITE,highlightthickness=0,troughcolor=NAVY).pack(anchor='w',padx=20)
            elif name=='CONTROLS':
                self.label(body,'CONTROLS',18,weight='bold',bg=PANEL).pack(anchor='w',padx=20,pady=10)
                self.label(body,'Configure keyboard, USB or gamepad bindings in the controller settings.',12,MUTED,bg=PANEL,wraplength=700).pack(anchor='w',padx=20)
                control=self.button(body,'CONFIGURE PLAYER 1 / PLAYER 2',lambda:self.start_game(True));control.pack(anchor='w',padx=20,pady=15);register(control)
            else:
                self.label(body,'ABOUT / ADVANCED',18,weight='bold',bg=PANEL).pack(anchor='w',padx=20,pady=10)
                self.label(body,f'Application {APP_VERSION}\nGame data {GAME_VERSION}\nProtocol {self.manifest.get("online_protocol","offline")}\nMesenCE 2.2.1\nROM SHA-256 {ROM_SHA}',11,MUTED,bg=PANEL,justify='left').pack(anchor='w',padx=20)
            if self.menu_buttons:self.selected=0;self.highlight()
        for name in ('DISPLAY','AUDIO','CONTROLS','ABOUT / ADVANCED'):
            b=self.button(section,name,lambda n=name:show(n));b.configure(font=('Segoe UI',10,'bold'),pady=5);b.pack(side='left',fill='x',expand=True,padx=3);self.menu_buttons.append(b)
        def save():
            try:
                self.settings=self.store.save(draft)
                if self.resources:translate_settings(self.resources[2],self.settings)
                self.render_main();self.status.set('Settings saved.')
            except (OSError,ValueError,ResourceError) as exc:messagebox.showerror('Settings',str(exc))
        def restore():
            if not messagebox.askyesno('Restore settings','Restore application display and audio defaults? Controller bindings will be kept.'):return
            from .core import DEFAULTS
            draft.clear();draft.update(DEFAULTS);show(choice.get())
        for label,action in [('SAVE',save),('RESTORE DEFAULTS',restore),('BACK',self.render_main)]:
            b=self.button(footer,label,action);b.configure(pady=5);b.pack(side='left',fill='x',expand=True,padx=3);self.menu_buttons.append(b)
        show('DISPLAY');self.highlight()

    def render_credits(self):
        self.modal=False;self.clear();self.selected=0;self.back_action=self.render_main
        f=tk.Frame(self.root,bg=NAVY);f.pack(fill='both',expand=True,padx=55,pady=25)
        heading=tk.Frame(f,bg=NAVY);heading.pack(fill='x')
        try:
            from app.phase14.matchup import image
            self._credits_logo=image(self,'emblem-512.png',(110,110));tk.Label(heading,image=self._credits_logo,bg=NAVY).pack(side='left',padx=(0,20))
        except (OSError,ValueError):pass
        self.label(heading,'CREDITS',26,weight='bold').pack(side='left')
        text=('TECMO MOD 2026\nProject direction and team and player decisions: James\n\n'
              'Original game: Tecmo Bowl, © Tecmo.\n'
              'Emulation: Mesen Community Edition and its upstream contributors.\n'
              'MesenCE is available under the GNU GPL; source and license notices are included.\n\n'
              'Team helmet artwork is based on supplied project references; redistribution rights remain unresolved.\n'
              'Python, Tcl/Tk, Pillow, websockets and PyInstaller contributors.\n\n'
              'This is an unofficial private project, not an officially licensed NFL or Tecmo product.')
        self.label(f,text,12,MUTED,justify='left',anchor='nw',wraplength=850).pack(anchor='w',fill='both',expand=True,pady=12)
        b=self.button(f,'BACK',self.render_main);b.pack(anchor='w');self.menu_buttons.append(b);self.highlight()

    def render_play_modes(self):
        if 'runtime/phase12/playbooks.bin' not in self.manifest['files']:
            self.start_game(False);return
        self.modal=False;self.clear();self.selected=0;self.back_action=self.render_main
        f=tk.Frame(self.root,bg=NAVY);f.pack(fill='both',expand=True,padx=55,pady=30)
        self.label(f,'PLAY GAME',26,weight='bold').pack(anchor='w',pady=(0,20))
        for text,action in [('PLAY VS CPU',lambda:self.render_matchup('cpu')),('LOCAL MULTIPLAYER',lambda:self.render_matchup('local')),('ORIGINAL GAME / TOURNAMENT',lambda:self.start_game(False)),('BACK',self.render_main)]:
            b=self.button(f,text,action);b.pack(fill='x',pady=5);self.menu_buttons.append(b)
        self.status=tk.StringVar(value='Arrow keys / Enter  •  Gamepad D-pad / A')
        self.label(f,'',10,MUTED,textvariable=self.status).pack(pady=10);self.highlight()

    def render_matchup(self,mode):
        if self.manifest.get('frontend_assets'):
            from app.phase14.matchup import render_matchup
            return render_matchup(self,mode)
        return Application.render_matchup_legacy(self,mode)

    def render_matchup_legacy(self,mode):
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
        if requires_original_import(self.home,self.manifest):
            selected=filedialog.askopenfilename(title='Choose your original Tecmo Bowl (USA) ROM',filetypes=[('NES ROM','*.nes'),('All files','*.*')])
            if not selected:return
            from pathlib import Path
            base=Path(selected)
        if configure:
            messagebox.showinfo('Controller configuration','The controller settings will open without starting a game. Configure both ports, choose OK to save, and return here.')
        self.busy=True
        if hasattr(self,'status'):self.status.set('Preparing verified game and graphics…')
        def task():
            try:
                result=prepare(self.home,self.bundle,self.manifest,base)
                script=None
                if match is not None:
                    from app.phase12.session import prepare_session
                    exe,rom,runtime=result
                    match_rom,script,config,edits=prepare_session(self.home,rom,runtime,*match,self.manifest['graphics_manifest_sha256'])
                    result=(exe,match_rom,runtime)
                if not self.closing:self.root.after(0,lambda:self.launch_prepared(result,configure,script))
            except Exception as exc:
                msg=str(exc)
                if not self.closing:self.root.after(0,lambda:self.failed(msg))
        threading.Thread(target=task,daemon=True).start()

    def launch_prepared(self,result,configure,script=None):
        if self.closing:return
        self.resources=result
        try:
            self.session.start(*result,self.settings,configure=configure,script=script);self.configuring=configure;self.launch_time=time.monotonic();self.busy=False;self.root.withdraw();self.root.after(250,self.poll_session)
        except ResourceError as exc:self.failed(str(exc))
    def failed(self,msg):
        self.busy=False;self.root.deiconify();messagebox.showerror('Could not start game',msg)
    def poll_session(self):
        code=self.session.poll()
        if code is None:self.root.after(250,self.poll_session);return
        self.root.deiconify();self.root.lift()
        if self.configuring:
            self.configuring=False
            if code==42:
                from .core import atomic_write
                atomic_write(self.home/'first-run.json',b'{"controller_setup":"saved"}\n');self.new_install=False
            if self.new_install:self.render_welcome()
            else:self.render_main()
            if code not in (0,42):messagebox.showerror('Controller configuration',f'The emulator could not open controller settings (code {code}).')
            return
        if code!=0 or time.monotonic()-self.launch_time<2:
            messagebox.showerror('Game ended',f'MesenCE exited early or reported an error (code {code}). Check the game and controller settings.')
        self.render_main();self.status.set('Returned from game.')
    def close(self):
        if self.closing:return
        self.closing=True
        sound=getattr(self,'menu_sound_process',None)
        try:
            if sound and sound.poll() is None:sound.terminate()
        except OSError:pass
        controller=getattr(self,'online_controller',None)
        try:
            if controller:controller.shutdown()
        finally:
            try:self.session.stop()
            finally:self.root.destroy()
    @staticmethod
    def load_xinput():
        for dll in ('xinput1_4','xinput9_1_0'):
            try:return ctypes.WinDLL(dll)
            except (OSError,AttributeError):pass
        return None
    def poll_gamepad(self):
        if not self.modal and self.root.state()!='withdrawn':
            class Pad(ctypes.Structure):_fields_=[('buttons',ctypes.c_ushort),('lt',ctypes.c_byte),('rt',ctypes.c_byte),('lx',ctypes.c_short),('ly',ctypes.c_short),('rx',ctypes.c_short),('ry',ctypes.c_short)]
            class State(ctypes.Structure):_fields_=[('packet',ctypes.c_uint),('pad',Pad)]
            state=State();buttons=0;mapping_path=runtime_settings_path(self.home,self.manifest)
            if self.generic_gamepad.path!=mapping_path:self.generic_gamepad.path=mapping_path;self.generic_gamepad.stamp=None
            self.generic_gamepad.reload()
            if self.xinput:
                for idx in range(4):
                    if self.xinput.XInputGetState(idx,ctypes.byref(state))==0:
                        from app.phase14.input import xinput_mask
                        buttons=xinput_mask(self.generic_gamepad.bindings,idx,state.pad.buttons);break
            buttons |= self.generic_gamepad.poll()
            pressed=buttons & ~self.gamepad_last;self.gamepad_last=buttons
            if pressed&1:self.move(-1)
            if pressed&2:self.move(1)
            if pressed&0x000c and self.menu_buttons:
                control=self.menu_buttons[self.selected]
                if isinstance(control,ttk.Combobox):
                    options=control.cget('values');step=-1 if pressed&0x0004 else 1
                    if options:control.current((control.current()+step)%len(options));control.event_generate('<<ComboboxSelected>>')
            if pressed&(0x1000|0x0010):self.activate()
            if pressed&0x2000 and self.back_action:self.back_action()
        self.root.after(100,self.poll_gamepad)
    def run(self):self.root.mainloop()
