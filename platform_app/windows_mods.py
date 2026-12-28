"""Heroes Async Windows mod browser. Uses only descriptive VCMI catalog fields."""
import json,os,tkinter as tk
from tkinter import font
from pathlib import Path
from tkinter import ttk
import lobby_theme as theme

import engine
import hashlib

def installed_launcher():
    import winreg
    folders=[]
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\VCMI') as key:
            location=winreg.QueryValueEx(key,'InstallPath')[0]
            if isinstance(location,str) and Path(location).is_absolute():
                folders.append(Path(location))
    except OSError:
        pass
    for var in ('ProgramW6432','ProgramFiles','ProgramFiles(x86)','LOCALAPPDATA','APPDATA'):
        if os.environ.get(var):
            folders.append(Path(os.environ[var])/'VCMI')
    if os.environ.get('LOCALAPPDATA'):
        folders.append(Path(os.environ['LOCALAPPDATA'])/'Programs/VCMI')
    return next((p/'VCMI_launcher.exe' for p in folders if (p/'VCMI_launcher.exe').is_file()),None)

def bundled_profile(exe):
    manifest=json.loads((engine.RUNTIME_ROOT/'runtime.json').read_bytes())
    if hashlib.sha256(exe.read_bytes()).hexdigest()!=manifest['runtime/VCMI_launcher.exe']:
        raise ValueError('Launcher integrity check failed')
    profile=engine.HOME.parent/'StandaloneVCMI'/'vcmi-1.7.5'
    config=profile/'config'
    config.mkdir(parents=True,exist_ok=True)
    # Share only the imported game data, as in the isolated turn profiles.
    if (engine.DATA/'Data/H3bitmap.lod').is_file():
        if not os.path.lexists(profile/'Data'):
            engine.link_content(engine.DATA/'Data',profile/'Data')
        try:
            with (config/'settings.json').open('x',encoding='utf8') as stream:
                json.dump({'launcher':{'setupCompleted':True,'updateOnStartup':False}},stream)
        except FileExistsError:
            pass
    return profile

def open_launcher(parent,fallback):
    import subprocess
    from tkinter import messagebox
    exe=installed_launcher()
    env=os.environ.copy()
    for key in list(env):
        if key.upper().startswith('HEROES_'):
            del env[key]
    if exe is None and not engine.PORTABLE and (engine.BIN/'VCMI_launcher.exe').is_file():
        # The developer build has a machine-specific config/dirs.json.
        exe=engine.BIN/'VCMI_launcher.exe'
        env['HEROES_PROFILE']=str(Path(env['LOCALAPPDATA'])/'HeroesAsync/StandaloneVCMI')
        env['PATH']=r'C:\msys64\ucrt64\bin;'+env.get('PATH','')
    try:
        if exe is None and engine.PORTABLE and (engine.BIN/'VCMI_launcher.exe').is_file():
            exe=engine.BIN/'VCMI_launcher.exe'
            env['HEROES_PROFILE']=str(bundled_profile(exe))
        if exe is None:
            return fallback(parent)
        return subprocess.Popen([str(exe)],cwd=exe.parent,env=env)
    except (OSError,ValueError,KeyError,TypeError):
        messagebox.showerror('VCMI Launcher','VCMI could not start. Reinstall Heroes Async or check your VCMI installation.',parent=parent)

def verified():
    try:
        if engine.PORTABLE:
            path='runtime/verified_mods.json'
            raw=(engine.RUNTIME_ROOT/path).read_bytes()
            manifest=json.loads((engine.RUNTIME_ROOT/'runtime.json').read_bytes())
            if hashlib.sha256(raw).hexdigest()!=manifest[path]:return {}
        else:
            raw=(engine.BASE/'tools/verified_mods.json').read_bytes()
        return {m['id']:m for m in json.loads(raw)}
    except (ValueError,KeyError,TypeError,OSError):
        return {}

def catalog(mods=None):
    if mods is None:mods=verified()
    data={}
    profile=Path(os.environ.get('LOCALAPPDATA',Path.home()))/'HeroesAsync/ModManager/vcmi-1.7.5'
    for path in (profile/'cache/downloads/repositoryCache.json',Path(__file__).with_name('vcmi-catalog.json')):
        try:
            source=json.loads(path.read_text(encoding='utf-8-sig'))
            if isinstance(source,dict) and source:
                data=source
                break
        except (ValueError,OSError):continue
    rows={str(k):(str(k),v['name'],str(v.get('version') or ''),str(v.get('modType') or 'Mod'),v.get('downloadSize'))
          for k,v in data.items() if isinstance(v,dict) and isinstance(v.get('name'),str)}
    for key,m in mods.items():
        rows[key]=(key,m['name'],m['version'],'Verified mod',None)
    return sorted(rows.values(),key=lambda r:(r[0]!='hota',r[1].casefold()))

def show(parent,launch):
    win=tk.Toplevel(parent)
    win.title('Heroes Async  |  Mods')
    win.transient(parent)
    win.configure(bg=theme.BRASS)
    theme._style(win)
    body=tk.Frame(win,bg=theme.BLUE,padx=22,pady=19)
    body.pack(fill='both',expand=True,padx=3,pady=3)
    ttk.Label(body,text='HEROES ASYNC     /     VCMI 1.7',style='Caption.TLabel').pack(anchor='w')
    ttk.Label(body,text='Mods',style='Heading.TLabel').pack(anchor='w',pady=(4,12))
    panes=ttk.Frame(body)
    panes.pack(fill='both',expand=True)
    left=ttk.Frame(panes)
    left.pack(side='left',fill='both',expand=True,padx=(0,16))
    head=ttk.Frame(left)
    head.pack(fill='x')
    ttk.Label(head,text='Search mods').pack(side='left')
    count=ttk.Label(head,style='Caption.TLabel')
    count.pack(side='right')
    query=tk.StringVar(master=win)
    search=ttk.Entry(left,textvariable=query,width=30)
    search.pack(fill='x',pady=(5,8))
    scroll=ttk.Scrollbar(left)
    scroll.pack(side='right',fill='y')
    face=font.Font(root=win,family='Georgia',size=11)
    choices=tk.Listbox(left,width=32,height=10,font=face,bg=theme.NAVY,fg=theme.INK,
        selectbackground=theme.GILT,selectforeground=theme.DARK,exportselection=False,
        yscrollcommand=scroll.set,activestyle='none',highlightthickness=0,bd=0)
    choices.pack(fill='both',expand=True)
    scroll.config(command=choices.yview)
    right=tk.Frame(panes,bg=theme.NAVY,padx=18,pady=15)
    right.pack(side='right',fill='both')
    def label(text='',size=11,fg=theme.INK,bold=False):
        widget=tk.Label(right,text=text,bg=theme.NAVY,fg=fg,font=('Georgia',size,'bold' if bold else 'normal'),
                        wraplength=314,anchor='w',justify='left',width=0)
        widget.pack(anchor='w',fill='x',pady=(0,7))
        return widget
    kind=label(size=10,fg=theme.GOLD,bold=True)
    title=label(size=16,bold=True)
    detail=label(size=10)
    tk.Frame(right,height=1,width=316,bg='#435776').pack(fill='x',pady=9)
    def install_selected():
        selected=choices.curselection()
        if selected and visible[selected[0]][0] in mods:
            launch(win,mod_id=visible[selected[0]][0])
    download=ttk.Button(right,text='Download and install',command=install_selected)
    download.pack(fill='x',pady=(5,9))
    notice=label('This mod requires a local ZIP.',10,theme.GOLD)
    local=ttk.Button(right,text='Install HotA from ZIP',style='Gold.TButton')
    local.pack(fill='x',pady=(8,9))
    label('Local mods stay separate from your current games.',10)
    footer=ttk.Frame(body)
    footer.pack(fill='x',pady=(18,0))
    ttk.Button(footer,text='Open VCMI manager',command=lambda:launch(win)).pack(side='left')
    ttk.Button(footer,text='Close',command=win.destroy).pack(side='right')
    mods=verified()
    rows=catalog(mods)
    visible=[]
    def select(event=None):
        selected=choices.curselection()
        download.state(['disabled'])
        notice.config(text='This mod requires a local ZIP.')
        if not selected or not visible:
            notice.config(text='')
            kind.config(text='CATALOG')
            title.config(text='No matches')
            detail.config(text='Try another name.')
            local.state(['disabled'])
            return
        key,name,version,category,size=visible[selected[0]]
        if key in mods:
            download.state(['!disabled'])
            notice.config(text=mods[key]['hint'])
        kind.config(text=category.upper())
        title.config(text=name)
        detail.config(text='    /    '.join(x for x in ('Version '+version if version else '',str(size)+' MB' if size else '') if x))
        local.state(['!disabled'])
        local.config(text='Install HotA from ZIP' if key=='hota' else 'Manage local ZIPs in VCMI',
                     command=lambda:launch(win,hota=key=='hota'))
    def filter_list(*_):
        term=query.get().strip().casefold()
        visible[:]=[r for r in rows if term in (r[0]+' '+r[1]).casefold()]
        count.config(text=str(len(visible))+' of '+str(len(rows)))
        choices.delete(0,'end')
        for r in visible:
            text='  '+r[1]
            if face.measure(text)>choices.winfo_reqwidth()-10:
                text=text[:54]
                while text and face.measure(text+'…')>choices.winfo_reqwidth()-10:text=text[:-1]
                text=text.rstrip()+'…'
            choices.insert('end',text)
        if visible:choices.selection_set(0)
        select()
    choices.bind('<<ListboxSelect>>',select)
    query.trace_add('write',filter_list)
    filter_list()
    win.bind('<Escape>',lambda _:win.destroy())
    search.focus_set()
    win.update_idletasks()
    win.minsize(win.winfo_reqwidth(),win.winfo_reqheight())
    return win
