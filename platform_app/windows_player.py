"""Portable Windows player and offline machine-to-machine round-trip check."""
import base64,hashlib,json,os,re,secrets,shutil,sys,uuid
from pathlib import Path
from engine import BASE,HOME,DATA,PORTABLE,RULES,SEATS,sha,session,validate
import roster
from engine import record, RUNTIME_ROOT, VERSIONED
NAMES=['Red','Blue','Tan','Green','Orange','Purple','Teal','Pink']
OUT=HOME/'Exchange'
def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def verify():
    if not PORTABLE:raise ValueError('Extract the entire Windows player ZIP first.')
    files=json.loads((RUNTIME_ROOT/'runtime.json').read_text())
    if sys.platform=='linux':
        prefix='runtime/linux-x86_64/'
        files={k:v for k,v in files.items() if k.startswith(prefix)}
        if (prefix+'vcmiclient' not in files or
                (RUNTIME_ROOT/'engine-id.txt').read_text()!=RULES.partition(':')[0]):
            raise ValueError('This Linux installation needs the original game engine. Reinstall Heroes Async.')
        if not os.access(RUNTIME_ROOT/prefix/'vcmiclient',os.X_OK):
            raise ValueError('The game cannot start. Reinstall Heroes Async.')
    elif sys.platform=='darwin':
        import platform
        prefix='runtime/'+platform.machine()+'/Contents/'
        files={k:v for k,v in files.items() if k.startswith(prefix)}
        if (prefix+'MacOS/vcmiclient' not in files or
                (RUNTIME_ROOT/'engine-id.txt').read_text()!=RULES.partition(':')[0]):
            raise ValueError('This Mac needs the original game engine. Reinstall Heroes Async.')
    for name,h in files.items():
        if digest(RUNTIME_ROOT/name)!=h:raise ValueError('Damaged or missing runtime file: '+name)
def music_manifest():
    return json.loads((BASE/'platform_app/music.json').read_text())

def import_music(source, *, destination=None):
    folder=(DATA if destination is None else destination)/'Mp3'
    folder.mkdir(parents=True,exist_ok=True)
    for name,expected in music_manifest().items():
        src=source/'Mp3'/name
        dest=folder/name
        if not src.is_file() or src.stat().st_size>16*1024**2:continue
        if dest.is_file() and digest(dest)==expected:continue
        tmp=folder/(uuid.uuid4().hex+'.partial')
        try:
            shutil.copyfile(src,tmp)
            if digest(tmp)==expected:tmp.replace(dest)
        finally:
            tmp.unlink(missing_ok=True)

def configure(source):
    from update_state import activity_lock
    import tempfile
    with activity_lock(HOME):
        if sys.platform not in ('darwin','linux') or DATA.exists():
            return _configure(source,DATA)
        DATA.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=DATA.parent) as tmp:
            staged=Path(tmp)/'content'
            maps=_configure(source,staged)
            staged.rename(DATA)
            return maps

def _configure(source,destination):
    # Only the eight verified archives and compatible maps enter the isolated profile.
    files=json.loads((BASE/'content.json').read_text())
    for name,h in files.items():
        src=source/'Data'/name
        if not src.is_file() or digest(src)!=h:raise ValueError('Missing or mismatched Heroes III archive: '+name)
    from map_inventory import scan,save_report
    for d in ('Maps','Data','Mp3'):(destination/d).mkdir(parents=True,exist_ok=True)
    maps,skipped=scan(source/'Maps',destination=destination/'Maps')
    if not maps:raise ValueError('Choose a Maps folder with a classic scenario that allows a human player.')
    save_report(destination,maps,skipped)
    for name,expected in files.items():
        src=source/'Data'/name
        dest=destination/'Data'/name
        if dest.exists() and digest(dest)==expected:continue
        tmp=dest.with_suffix('.'+uuid.uuid4().hex+'.partial')
        shutil.copyfile(src,tmp)
        if digest(tmp)!=expected:raise ValueError('Copy failed: '+src.name)
        tmp.replace(dest)
    import_music(source,destination=destination)
    from lobby_art import cache_menu
    cache_menu(destination,source=source)
    return [info['title'] or key for key,info in maps.items()]
def machine():
    dest=HOME/'install-id.txt'
    if not dest.exists():dest.write_text(secrets.token_hex(8))
    return dest.read_text().strip()
def write(name,obj):
    OUT.mkdir(parents=True,exist_ok=True)
    dest=OUT/name
    tmp=dest.with_suffix('.partial')
    with tmp.open('x') as f:json.dump(obj,f,separators=(',',':'))
    tmp.rename(dest)
    return dest
def start():
    return dict(game='check-'+uuid.uuid4().hex,rev=0,seat=0,rules=RULES,save='',digest=sha(b''),path=[])
def process(turn,automatic=False,*,publish=None,chat_folder=None,preferences=None,last_settings=None):
    if publish is not None:
        # The hosted client holds the activity lock through acknowledgement.
        return _process(turn,automatic,publish=publish,chat_folder=chat_folder,preferences=preferences,last_settings=last_settings)
    from update_state import activity_lock
    with activity_lock(HOME):
        return _process(turn,automatic,preferences=preferences,last_settings=last_settings)

def _process(turn,automatic=False,*,publish=None,chat_folder=None,preferences=None,last_settings=None):
    game,seat,rev,rules=(turn[k] for k in ('game','seat','rev','rules'))
    if not re.fullmatch('[a-z0-9-]{1,48}',game) or type(rev)!=int or rev<0:raise ValueError('Invalid turn identity.')
    humans=SEATS if rules==RULES else roster.parse(rules)['humans']
    if type(seat)!=int or seat not in humans or (not rev and seat!=humans[0]):raise ValueError('Invalid active seat.')
    b=base64.b64decode(turn['save'],validate=True)
    if sha(b)!=turn['digest'] or bool(b)!=bool(rev):raise ValueError('Damaged or missing save.')
    if b:validate(b)
    practice=bool(re.fullmatch('check-[a-f0-9]{32}',game))
    path=turn.get('path',[])
    if practice:
        if rules!=RULES or rev not in (0,1,2) or seat!=SEATS[rev] or not isinstance(path,list) or len(path)!=rev:
            raise ValueError('Unexpected check sequence.')
        if not all(isinstance(i,str) and re.fullmatch('[a-f0-9]{16}',i) for i in path):raise ValueError('Invalid check history.')
        if rev==1 and machine()==path[0]:raise ValueError('Open the Blue file on the second installation.')
        if rev==2 and machine()!=path[0]:raise ValueError('Return the Purple file to the first installation.')
    mode=('pass' if rules==RULES else 'matrix') if practice or automatic else None
    def checkpoint(meta,out):
        nonlocal rev
        if not out or meta['digest']!=sha(out):raise ValueError('Solo save was not confirmed.')
        publish(dict(game=game,base=rev,submission=secrets.token_hex(16),meta=meta,
                     save=base64.b64encode(out).decode()))
        rev+=1
    solo=len(humans)==1 and publish is not None
    meta,out=session(seat,b or None,test=mode,limit=180 if mode else None,match_rules=rules,preferences=preferences,last_settings=last_settings,
                     **({'checkpoint':checkpoint} if solo else {'chat_folder':chat_folder} if chat_folder else {}))
    if solo and meta is None:return rev
    if not out or meta['digest']!=sha(out):raise ValueError('Export was not confirmed.')
    payload=base64.b64encode(out).decode()
    token=secrets.token_hex(16)
    if practice:
        nxt=SEATS[(rev+1)%3]
        if meta['next']!=nxt or meta['day']!=(2 if rev==2 else 1):raise ValueError('Unexpected handoff.')
        proof=dict(game=game,rev=rev+1,seat=nxt,rules=rules,digest=meta['digest'],path=path+[machine()])
        if rev==2:return write('PASS-'+token+'.json',dict(proof,day=meta['day']))
        return write('Check-'+NAMES[nxt]+'-'+token+'.haturn',dict(proof,save=payload))
    result=dict(game=game,base=rev,submission=token,meta=meta,save=payload)
    if publish:return publish(result)
    return write('Return-'+NAMES[seat]+'-'+token+'.hareturn',result)
def read(path):
    if path.stat().st_size>46*1024*1024:raise ValueError('Turn is too large.')
    return json.loads(path.read_text(encoding='utf-8-sig'))
def interface(standalone=False,accounts=False,launch_id=None):
    import tkinter as tk
    from tkinter import filedialog,messagebox
    import webbrowser
    root=tk.Tk()
    if os.environ.get('HEROES_LOG_BASE'):
        def callback_error(kind,exc,tb):
            record('Window callback failed',exc)
            messagebox.showerror('Heroes Async','Something went wrong. Details were recorded in the local diagnostics folder.')
        root.report_callback_exception=callback_error
    root.withdraw()
    def setup():
        if sys.platform in ('darwin','linux') and not DATA.exists():
            from windows_import import install_first_zip
            import zipfile
            choice=messagebox.askyesnocancel('Set up Heroes III',
                'Do you have a Heroes III game ZIP? Choose Yes for a ZIP or No for a game folder.')
            if choice is None:return
            if choice:
                selected=filedialog.askopenfilename(title='Choose your Heroes III ZIP',
                                                    filetypes=[('ZIP archive','*.zip')])
                if not selected:return
                try:
                    install_first_zip(Path(selected))
                except (OSError,RuntimeError,EOFError,zipfile.BadZipFile,ValueError) as exc:
                    record('Game import failed',exc)
                    messagebox.showerror('Could not set up Heroes III',
                        str(exc) if isinstance(exc,ValueError) else
                        'Check the ZIP is complete and you have enough free space. Then try again.')
                    return
                messagebox.showinfo('Game data ready','You can now play Heroes III.')
                return
        folder=filedialog.askdirectory(title='Choose your Heroes III game folder (the one containing Data and Maps)')
        if folder:
            print('Checking and copying your local game data...',flush=True)
            source=Path(folder)
            candidates=[source,source/'game',source/'Heroes of Might and Magic 3 Complete (game)'/'game']
            if source.name.lower() in ('maps','data'):candidates.append(source.parent)
            source=next((p for p in candidates if (p/'Data/H3bitmap.lod').is_file()),None)
            if source is None:
                messagebox.showerror('Game folder not found','Choose your installed Heroes III Complete folder. Look for the folder containing Data and Maps.')
                return
            installed=configure(source)
            messagebox.showinfo('Game data ready',f'{len(installed)} maps found. In the lobby, choose Options → Maps for details.')
    def run(new=False):
        if not (DATA/'Maps/Arrogance.h3m').exists():setup()
        if not (DATA/'Maps/Arrogance.h3m').exists():return
        if new:t=start()
        else:
            path=filedialog.askopenfilename(title='Open a trusted turn',filetypes=[('Heroes Async','*.haturn')])
            if not path:return
            t=read(Path(path))
        seat=t['seat']
        if type(seat)!=int or not 0<=seat<8:raise ValueError('Unknown seat.')
        if not messagebox.askokcancel('Heroes Async',f"{NAMES[seat]} · revision {t['rev']}\n"+('Run an automatic practice handoff?' if t['game'].startswith('check-') else 'Open this trusted game locally?')):return
        root.withdraw()
        try:result=process(t)
        finally:root.deiconify()
        note='Upload this return to the lobby.' if result.suffix=='.hareturn' else 'Open this check file on the other PC.' if result.suffix=='.haturn' else 'Round trip complete. Red is ready on day two.'
        messagebox.showinfo('Turn saved',note+'\n\n'+result.name)
        if sys.platform in ('darwin','linux'):
            import subprocess
            subprocess.Popen(['xdg-open' if sys.platform=='linux' else '/usr/bin/open',str(OUT)])
        else:os.startfile(str(OUT))
    def guarded(fn):
        try:fn()
        except Exception as exc:
            record('Player action failed',exc)
            messagebox.showerror('Heroes Async',str(exc))
    root.title('Heroes Async' if sys.platform in ('darwin','linux') else 'Heroes Async | Windows')
    def online():
        import windows_sync
        windows_sync.lobby(root,process,setup,NAMES,standalone=standalone,launch_id=launch_id)
    if standalone:
        token=os.environ.pop('HEROES_STARTUP_TOKEN','')
        if token and os.environ.pop('HEROES_UPDATE_PIPE','')=='1':
            from update_controls import Controls
            root.updates=Controls(root,token)
        if accounts:
            import windows_accounts
            windows_accounts.show(root,process,setup,NAMES,launch_id=launch_id)
        else:online()
        root.deiconify()
        if re.fullmatch('[0-9a-f]{32}',token) and sys.stdout is not None:
            def ready():
                if not root.winfo_viewable() or not root.winfo_children():
                    root.after(100,ready)
                    return
                print(json.dumps(dict(ready=token,version=BASE.name if VERSIONED else '0'*64,pid=os.getpid(),
                                      title=root.title(),window=root.winfo_id())),flush=True)
            root.after(150,ready)
        root.mainloop()
        return
    import lobby_theme as theme
    menu=theme.panel(root,DATA)
    tk.Label(menu,text='Heroes Async',font=('Georgia',24,'bold'),bg=theme.BLUE,fg=theme.GOLD).pack(pady=(12,8))
    system={'darwin':'MAC','linux':'LINUX'}.get(sys.platform,'WINDOWS')
    tk.Label(menu,text=system+'    /    PRIVATE PLAY',bg=theme.BLUE,fg=theme.INK).pack(pady=(0,12))
    for label,fn in [('Play online',online),('Open a turn file',run),('Start two-PC check',lambda:run(True)),('Set up game data',setup),('Open hosted lobby',lambda:webbrowser.open('https://heroes-async-stage-a.ploures2.workers.dev'))]:
        theme.action(menu,label,lambda f=fn:guarded(f),primary=label=='Play online').pack(fill='x',pady=5)
    tk.Label(menu,text='Use only turn files from trusted players.',bg=theme.BLUE,fg=theme.INK).pack(pady=15)
    root.deiconify()
    root.mainloop()
if __name__=='__main__':
    verify()
    args=sys.argv[1:]
    if not args:interface()
    elif args[0] in ('--online','--hosted'):
        if len(args)>2 or len(args)==2 and not re.fullmatch('[a-f0-9]{64}',args[1]):
            raise ValueError('Invalid game link.')
        interface(standalone=True,accounts=args[0]=='--hosted',launch_id=args[1] if len(args)==2 else None)
    elif args[0]=='--configure':print(configure(Path(args[1])))
    elif args[0]=='--check':print(process(read(Path(args[1])) if len(args)>1 else start()))
    elif args[0]=='--exercise':print(process(read(Path(args[1])),automatic=True))
    elif args[0] in ('--ui-test','--hosted-check'):
        if args[0]=='--hosted-check':
            import windows_accounts
            windows_accounts.check_host()
        import tkinter as tk
        window=tk.Tk()
        window.withdraw()
        window.destroy()
        print('Tk available')
    else:raise ValueError('Unknown option.')
