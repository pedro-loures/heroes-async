"""Personal desktop defaults. Only the host's confirmed starting options become rules."""
import json
import tkinter as tk
from tkinter import ttk, simpledialog
import roster

DEFAULTS=dict(music=88,sound=88,heroMoveTime=150,speedFactor=2,scrollSpeedPixels=800,
              borderScroll=True,showMovePath=True,showQueue=True)
LEVELS=('Easy','Normal','Hard','Expert','Impossible')
SPEEDS={
    'heroMoveTime':('Hero movement',(200,150,100,50,25,0),('Slow','Normal','Fast','Very fast','Fastest','Instant')),
    'speedFactor':('Battle speed',(1,2,3,6,9,18),('Slow','Normal','Fast','Very fast','Faster','Fastest')),
    'scrollSpeedPixels':('Map scrolling',(200,400,800,1200,2400,4800),('Slowest','Slow','Normal','Fast','Very fast','Fastest'))
}

GROUPS=[('general',('music','sound')),('battle',('speedFactor','showQueue')),
                       ('adventure',('heroMoveTime','scrollSpeedPixels','borderScroll','showMovePath'))]

def capture(path,last):
    # VCMI omits values equal to schema defaults. Ignore session and device data.
    last.clear()
    try:
        data=json.loads(path.read_text(encoding='utf-8-sig'))
        play=DEFAULTS.copy()
        for group,keys in GROUPS:
            for key in keys:
                value=data.get(group,{}).get(key,DEFAULTS[key])
                if isinstance(value,float) and value.is_integer():value=int(value)
                play[key]=value
        if valid_play(play):last.update(play)
    except (OSError,ValueError,AttributeError,RecursionError):
        pass  # Preference import must never interrupt a turn handoff.

def apply(options,play):
    for group,keys in GROUPS:
        options.setdefault(group,{}).update({k:play[k] for k in keys})

def sync(client,section=None,value=None):
    body=json.dumps(dict(section=section,value=value)).encode() if section else None
    data=json.loads(client.fetch('/account/preferences',body)[0])
    if not isinstance(data,dict) or (section and data.get(section)!=value):
        raise ValueError('Could not confirm your account settings. Try again.')
    if 'play' in data and not valid_play(data['play']):
        raise ValueError('Could not read your account settings.')
    if 'start' in data:
        start=data['start']
        if (not isinstance(start,dict) or set(start)!={'modSet','difficulty','choice'}
            or type(start['difficulty'])!=int or start['difficulty'] not in range(5)
            or not isinstance(start['choice'],list) or len(start['choice'])!=3
            or any(type(n)!=int or not -1<=n<2**31 for n in start['choice']) or start['choice'][2]>2):
            raise ValueError('Could not read new game settings.')
    client.preferences=data

def valid_play(play):
    return isinstance(play,dict) and play.keys()==DEFAULTS.keys() and all(
        type(play[k])==type(v) and (type(v)!=int or play[k] in (SPEEDS[k][1] if k in SPEEDS else range(101)))
        for k,v in DEFAULTS.items())

def _pending_path(client):
    if not hasattr(client,'folder'):raise FileNotFoundError('Account folder not initialized')
    return client.folder/'pending-play.settings'

def restore(client):
    # Only the authenticated player's Sync directory is available after /games.
    try:
        pending=json.loads(_pending_path(client).read_text(encoding='utf8'))
        if isinstance(pending,dict) and valid_play({**DEFAULTS,**pending}):
            client.play_changes={**pending,**client.play_changes}
    except (OSError,ValueError,RecursionError):
        pass
    sync(client)
    if client.play_changes:
        _flush(client)

def current(client):
    play=(client.preferences or {}).get('play')
    changes=getattr(client,'play_changes',None)
    return {**(play or DEFAULTS),**changes} if changes else play

def _clear(client):
    client.play_changes.clear()
    try:_pending_path(client).unlink(missing_ok=True)
    except OSError:pass

def manual_save(client,value):
    sync(client,'play',value)
    _clear(client)

def _flush(client):
    # Preserve unrelated changes made on another device during this turn.
    value=current(client)
    if value!=client.preferences.get('play',DEFAULTS):
        sync(client,'play',value)
    _clear(client)

def _save_changes(client,changes):
    client.play_changes.update(changes)
    try:
        path=_pending_path(client)
        temp=path.with_suffix('.tmp')
        temp.write_text(json.dumps(client.play_changes),encoding='utf8')
        temp.replace(path)
    except OSError:
        pass  # Still try the network, with an in-memory retry if offline.
    try:
        sync(client)
        _flush(client)
    except Exception as exc:
        import engine
        engine.record('Retrying gameplay settings on the next sync',exc)

def automatic(client,process):
    # A callback occurs only for an exported turn, never on quit or replay
    # of an existing upload. Solo can publish several days in one session.
    from concurrent.futures import ThreadPoolExecutor
    def play(turn,*,publish,**kwargs):
        initial=current(client)
        previous=(initial or DEFAULTS).copy()
        last=client.last_settings
        last.clear()
        with ThreadPoolExecutor(max_workers=1) as worker:
            def submit(result):
                try:
                    return publish(result)
                finally:
                    # Give the game save priority, including when it is queued
                    # offline. Serialize preference requests across solo days.
                    if valid_play(last):
                        changed={k:v for k,v in last.items() if previous[k]!=v}
                        if changed:
                            previous.update(changed)
                            try:worker.submit(_save_changes,client,changed)
                            except RuntimeError:client.play_changes.update(changed)
            return process(turn,publish=submit,preferences=initial,last_settings=last,**kwargs)
    return play

class Form(simpledialog.Dialog):
    accept='Save to my account'
    def buttonbox(self):
        bar=ttk.Frame(self,padding=10)
        bar.pack(fill='x')
        ttk.Button(bar,text='Cancel',command=self.cancel).pack(side='right')
        ttk.Button(bar,text=self.accept,command=self.ok,style='Gold.TButton').pack(side='right',padx=8)
        self.bind('<Escape>',self.cancel)

class Settings(Form):
    def __init__(self,parent,play,last=None):
        self.last=last
        self.play=play or DEFAULTS
        super().__init__(parent,'Account settings')

    def body(self,frame):
        self.controls={}
        self.setters={}
        ttk.Label(frame,text='End Turn automatically saves these settings to your account.\nResolution and window mode stay on this computer.').grid(columnspan=2,pady=10)
        for row,(key,label) in enumerate([('music','Music'),('sound','Sound effects')],1):
            ttk.Label(frame,text=label).grid(row=row,column=0,sticky='w')
            var=tk.IntVar(frame,self.play[key])
            tk.Scale(frame,from_=0,to=100,variable=var,orient='horizontal',length=210).grid(row=row,column=1)
            self.controls[key]=var.get
            self.setters[key]=var.set
        for row,(key,(label,values,labels)) in enumerate(SPEEDS.items(),3):
            ttk.Label(frame,text=label).grid(row=row,column=0,sticky='w')
            box=ttk.Combobox(frame,state='readonly',values=labels)
            box.current(values.index(self.play[key]))
            box.grid(row=row,column=1,pady=4)
            self.setters[key]=lambda value,b=box,v=values:b.current(v.index(value))
            self.controls[key]=lambda b=box,v=values:v[b.current()]
        for key,label in [('borderScroll','Scroll at the edge of the map'),('showMovePath','Show movement path'),('showQueue','Show battle turn order')]:
            var=tk.BooleanVar(frame,self.play[key])
            ttk.Checkbutton(frame,text=label,variable=var).grid(columnspan=2,sticky='w',pady=3)
            self.controls[key]=var.get
            self.setters[key]=var.set
        if self.last:
            def restore():
                for key,value in self.last.items():self.setters[key](value)
            ttk.Button(frame,text='Use settings from my last turn',command=restore).grid(columnspan=2,pady=5)
        ttk.Label(frame,text='Save difficulty and starting choices when you create a game.').grid(columnspan=2,pady=8)

    def apply(self):
        self.result={key:get() for key,get in self.controls.items()}

def starting_options(request,saved):
    humans=request['humans']
    picks=[request['choice'] if s==request['seat'] else None for s in humans]
    spec=roster.check_room(dict(request,choices=picks))
    levels=roster.difficulties(request,spec.get('nativeMetadata'))
    previous=None
    if saved and saved['modSet']==request.get('modSet'):
        picks[humans.index(request['seat'])]=saved['choice']
        try:roster.validate_spec(spec,humans,picks,allow_open=True)
        except ValueError:pass
        else:previous=saved['choice']
    return levels,previous

def describe(choice):
    from windows_rooms import TOWNS,BONUSES
    import engine,scenario_art
    town,hero,bonus=choice
    towns=TOWNS+('Cove','Factory')
    name='Random hero' if hero==-1 else f'Hero {hero+1}'
    if 0<=hero<144:
        try:
            for _,raw in scenario_art.members(engine.DATA/'Data/H3bitmap.lod',{'hotraits.txt'}):
                name=raw.decode('cp1252','replace').splitlines()[hero+2].split('\t')[0][:32]
        except (OSError,IndexError):pass
    city='Random town' if town==-1 else towns[town] if town<len(towns) else f'Town {town+1}'
    return ' · '.join((city,name,'Random bonus' if bonus==-1 else BONUSES[bonus]))

class NewGame(Form):
    accept='Create game'
    def __init__(self,parent,request,saved):
        self.request,self.saved=request,saved
        self.levels,self.previous=starting_options(request,saved)
        self.default=self.levels[0]
        self.levels.sort()
        super().__init__(parent,'New game')

    def body(self,frame):
        ttk.Label(frame,text='Difficulty for everyone').pack(anchor='w',pady=5)
        level=self.saved['difficulty'] if self.saved else self.default
        self.box=ttk.Combobox(frame,state='readonly',values=[LEVELS[i] for i in self.levels])
        self.box.current(self.levels.index(level) if level in self.levels else self.levels.index(self.default))
        self.box.pack(fill='x')
        note=ttk.Label(frame,text='Update Heroes Async on every computer before using a different difficulty.',wraplength=380)
        def show_note(event=None):
            note.config(text='Everyone needs the updated app for this difficulty.' if self.levels[self.box.current()]!=self.default else '')
        self.box.bind('<<ComboboxSelected>>',show_note)
        show_note()
        note.pack(anchor='w')
        if level not in self.levels:ttk.Label(frame,text='Your saved difficulty is unavailable on this map.').pack()
        ttk.Label(frame,text='Your starting choices').pack(anchor='w',pady=(14,4))
        self.reuse=tk.BooleanVar(frame,False)
        selected=describe(self.request['choice'])
        if self.previous and self.previous!=self.request['choice']:
            for value,label in [(False,'Just selected · '+selected),(True,'Saved · '+describe(self.previous))]:
                ttk.Radiobutton(frame,text=label,variable=self.reuse,value=value).pack(anchor='w')
        else:
            ttk.Label(frame,text=selected).pack(anchor='w')
            if self.saved and not self.previous:
                ttk.Label(frame,text='Saved choices are unavailable for this map, colour or mod.').pack()
        self.remember=tk.BooleanVar(frame,False)
        ttk.Checkbutton(frame,text='Save difficulty and starting choices to my account',
                        variable=self.remember).pack(anchor='w',pady=12)

    def apply(self):
        choice=self.previous if self.reuse.get() else self.request['choice']
        level=self.levels[self.box.current()]
        request=dict(self.request,choice=choice)
        if level!=self.default:request['difficulty']=level
        saved=dict(choice=choice,difficulty=level,modSet=request.get('modSet'))
        self.result=request,saved if self.remember.get() else None
