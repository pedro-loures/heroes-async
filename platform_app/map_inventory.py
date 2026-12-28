"""Read classic scenario restrictions without running map scripts. Adapted to VCMI's MapFormatH3M layout."""
import gzip,io,json,os,stat,zipfile,zlib
from engine import BASE,sha
from pathlib import Path

def source():
    from engine import PORTABLE, DATA
    if PORTABLE:return DATA/'Maps'
    return Path((BASE/'local/game-path.txt').read_text(encoding='utf-8-sig').strip())/'Maps'

MAX_MAP=16*1024**2
MAX_EXPANDED=64*1024**2

def header(path,*,details=False,extended=False):
    if path.stat().st_size>MAX_MAP:raise ValueError('Map is too large.')
    raw=path.read_bytes()
    return decode(raw,path.name,details=details,extended=extended)

class ExpansionMap(ValueError):
    pass

def decode(raw,name,*,details=False,extended=True):
    if len(raw)>MAX_MAP:raise ValueError('Map is too large.')
    data=raw
    if raw.startswith(bytes((31,139))):
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
            data=stream.read(MAX_EXPANDED+1)
        if len(data)>MAX_EXPANDED:raise ValueError('Expanded map is too large.')
    f=io.BytesIO(data)
    def num(n=1):
        b=f.read(n)
        if len(b)!=n:raise ValueError('Incomplete map header.')
        return int.from_bytes(b,'little')
    def skip(n):
        if n>len(data)-f.tell():raise ValueError('Incomplete map header.')
        f.seek(n,1)
    def string():skip(num(4))
    version=num(4)
    if version not in (14,21,28):
        if extended and version==32:
            from hota import inspect_header
            inspect_header(data)
            raise ExpansionMap('Needs Horn of the Abyss support.')
        if extended and version==51:
            raise ValueError('Needs Wake of Gods support.')
        return
    ab=version>=21
    sod=version==28
    skip(1)
    size=num(4)
    levels=num()+1
    title_size=num(4)
    if title_size>len(data)-f.tell():raise ValueError('Incomplete map title.')
    title=f.read(min(title_size,256)).decode('cp1252','replace').replace(chr(0),'').strip()
    skip(max(0,title_size-256))
    length=num(4)
    if details:
        description=f.read(length).decode('cp1252','replace')
    else:skip(length)
    difficulty=num()
    if ab:skip(1)
    slots={}
    masks=[]
    fixed=[]
    selectable=0
    for i in range(8):
        human,bot=num(),num()
        if max(human,bot)>1:raise ValueError('Invalid player settings.')
        if not (human or bot):
            skip(6+6*ab+sod)
            continue
        slots[i]=(human,bot)
        skip(1+sod)
        masks.append(num(1+ab)&511)
        skip(1)
        generates=False
        if num():
            generates=bool(num()) if ab else True
            skip(3+ab)
        if num() or generates:selectable|=1<<i
        hero=num()
        fixed.append(-1 if hero==255 or selectable & (1<<i) else hero)
        if hero!=255:
            skip(1)
            string()
        if ab:
            skip(1)
            count=num(4)
            if count>256:raise ValueError('Invalid hero list.')
            for _ in range(count):
                skip(1);string()
    victory=num()
    if victory!=255:
        if not extended:return
        if victory>10:raise ValueError('This victory condition needs a different game version.')
        skip(2+(1+ab,5+ab,5,5,3,3,3,3,0,0,4)[victory])
    loss=num()
    if loss!=255:
        if not extended:return
        if loss>2:raise ValueError('Unknown loss condition.')
        skip((3,3,2)[loss])
    count=num()
    teams=[num() for _ in range(8)] if count else list(range(8))
    extra={}
    if extended:
        allowed=num(20 if ab else 16)
        if ab:
            reserved=num(4)
            if reserved>156:raise ValueError('Invalid number of reserved heroes.')
            skip(reserved)
        # VCMI's disposed heroes have a separate allowed-colour mask.
        permissions=bytearray([selectable]*144)
        if sod:
            for _ in range(num()):
                hero=num()
                skip(1)
                string()
                colours=num()
                if hero<144:permissions[hero]&=colours
        if (not slots or not all(masks) or difficulty>4 or levels not in (1,2)
            or size not in (36,72,108,144) or count>8 or any(teams[i]>=(count or 8) for i in slots)
            or any(h>155 for h in fixed)
            or len(data)-f.tell()<size*size*levels*7):
            raise ValueError('Incomplete or unsupported classic map.')
        extra=dict(title=title,version=version,masks=masks,fixed=fixed,victory=victory,loss=loss,
                   heroSeats=permissions.hex(),
                   excluded=[i for i in range(144) if i < (144 if ab else 128) and not allowed>>i&1])
    return dict(**({'description':description} if details else {}),
        **extra,file=name,digest=sha(raw),size=size,levels=levels,difficulty=difficulty,
        seats=list(slots),human=[p for p,v in slots.items() if v[0]],ai=[p for p,v in slots.items() if v[1]],teams=[teams[i] for i in slots])


def _entries(folder,archive,prefix,skipped):
    if archive is not None:
        root=(prefix+'Maps/').casefold() if prefix is not None else ''
        for item in archive.infolist():
            name=item.filename.replace(chr(92),'/')
            if item.is_dir() or not name.casefold().startswith(root):continue
            if prefix is not None:name='/'.join(name.split('/')[root.count('/'):])
            if any(part in ('','.','..') or ':' in part for part in name.split('/')):continue
            if stat.S_ISLNK(item.external_attr>>16):continue
            yield name,item.file_size,lambda i=item:archive.open(i)
    else:
        def inaccessible(error):
            skipped.append((Path(error.filename or folder).name,'Could not open this folder. Check that it is downloaded.'))
        for base,dirs,files in os.walk(folder,onerror=inaccessible):
            here=Path(base)
            dirs[:]=sorted(d for d in dirs if not (here/d).is_symlink() and
                           not getattr(here/d,'is_junction',lambda:False)())
            for filename in sorted(files):
                path=here/filename
                if path.is_symlink() or not path.is_file():continue
                yield path.relative_to(folder).as_posix(),None,lambda p=path:p.open('rb')

def _store(destination,key,raw,digest):
    import tempfile
    destination.mkdir(parents=True,exist_ok=True)
    dest=destination/(key+'.h3m')
    if not dest.is_file() or dest.stat().st_size!=len(raw) or sha(dest.read_bytes())!=digest:
        with tempfile.NamedTemporaryFile(dir=destination,delete=False) as tmp:
            temp=Path(tmp.name)
            try:tmp.write(raw)
            except OSError:
                tmp.close()
                temp.unlink(missing_ok=True)
                raise
        try:temp.replace(dest)
        finally:temp.unlink(missing_ok=True)

def scan(folder=None,*,archive=None,prefix='',destination=None):
    """Index local content by bytes. No archive path is ever used for output."""
    from roster import MAPS
    pilots={m['digest']:name for name,m in MAPS.items()}
    found={}
    skipped=[]
    expansion_status=None
    for name,size,opener in _entries(folder,archive,prefix,skipped):
        ext=Path(name).suffix.lower()
        if ext not in ('.h3m','.vmap','.h3c','.h3t'):continue
        try:
            if ext!='.h3m':raise ValueError('Online games need classic H3M scenarios.')
            if size and size>MAX_MAP:raise ValueError('Map is too large.')
            with opener() as stream:raw=stream.read(MAX_MAP+1)
            if len(raw)>MAX_MAP:raise ValueError('Map is too large.')
            digest=sha(raw)
            if digest in found:
                skipped.append((name,'Same map as '+found[digest]['file']))
                continue
            if destination is not None and digest in pilots:
                info=dict(file=name,title=pilots[digest],digest=digest)
            else:
                info=decode(raw,name)
                if not info:raise ValueError('Unknown or damaged map format.')
                if not info['human']:raise ValueError('This scenario has no human colour.')
        except ExpansionMap as exc:
            if destination is None:
                skipped.append((name,str(exc)))
                continue
            import hota
            profile=destination.parent/'Expansions'/'HotA'
            try:
                _store(profile/'Maps','map-'+digest,raw,digest)
                key='map-'+digest
                if key in hota.CATALOG['maps']:
                    found[digest]=dict(file=name,key=key,digest=digest,title='HotA · '+hota.CATALOG['maps'][key]['title'])
                    continue
                if expansion_status is None:expansion_status=hota.prepare(profile)
                skipped.append((name,expansion_status))
            except OSError:
                skipped.append((name,'Could not save this Horn of the Abyss map. Check available space.'))
            continue
        except (ValueError,EOFError,RuntimeError,OSError,zlib.error,zipfile.BadZipFile,OverflowError) as exc:
            skipped.append((name,str(exc) if type(exc) is ValueError and str(exc) else 'Could not read this map.'))
            continue
        key=pilots.get(digest,'map-'+digest)
        info['key']=key
        if destination is not None:
            _store(destination,key,raw,digest)
        found[digest]=info
    return {m['key']:m for m in found.values()},skipped

def save_report(folder,found,skipped):
    # Only local display names and reasons, never the source path or map data.
    import tempfile
    titles=report(folder)['titles']
    titles.update({k:v['title'] for k,v in found.items()})
    with tempfile.NamedTemporaryFile(mode='w',dir=folder,delete=False) as tmp:
        json.dump(dict(titles=titles,skipped=skipped),tmp)
    Path(tmp.name).replace(folder/'map-report.json')

def report(folder):
    try:
        data=json.loads((folder/'map-report.json').read_text())
        if isinstance(data['titles'],dict) and isinstance(data['skipped'],list):return data
    except (OSError,ValueError,TypeError,KeyError):pass
    return dict(titles={},skipped=[])

def add_maps(path,folder):
    """Add scenarios without replacing an older edition needed by an active game."""
    if path.is_dir():
        found,skipped=scan(path,destination=folder/'Maps')
    else:
        with zipfile.ZipFile(path) as z:
            found,skipped=scan(archive=z,prefix=None,destination=folder/'Maps')
    save_report(folder,found,skipped)
    return len(found),len(skipped)

def manage_maps(parent,folder,home):
    import tkinter as tk
    from tkinter import ttk,filedialog
    from update_state import activity_lock
    dialog=tk.Toplevel(parent)
    dialog.title('Multiplayer maps')
    dialog.transient(parent)
    dialog.grab_set()
    body=ttk.Frame(dialog,padding=14)
    body.pack(fill='both',expand=True)
    note=ttk.Label(body,text='Choose a folder or ZIP to add maps. Everyone needs the same version.',wraplength=520)
    note.pack(anchor='w')
    import lobby_theme as theme
    listing=tk.Text(body,width=68,height=17,wrap='word',padx=8,pady=6,
                    bg=theme.NAVY,fg=theme.INK,font=('Georgia',10),highlightbackground=theme.BRASS)
    scroll=ttk.Scrollbar(body,command=listing.yview)
    listing.configure(yscrollcommand=scroll.set)
    actions=ttk.Frame(body)
    actions.pack(side='bottom',fill='x')
    scroll.pack(side='right',fill='y',pady=10)
    listing.pack(fill='both',expand=True,pady=10)
    def refresh():
        data=report(folder)
        listing.configure(state='normal')
        listing.delete('1.0','end')
        if data['skipped']:
            listing.insert('end','Skipped on the last import\n')
            for file,reason in data['skipped']:listing.insert('end',f'{file} — {reason}\n')
        listing.insert('end','\nInstalled maps\n')
        if not data['titles']:
            data['titles']={k:m['title'] for k,m in scan(folder/'Maps')[0].items()}
        for key,title in sorted(data['titles'].items(),key=lambda row:row[1].casefold()):
            if (folder/'Maps'/(key+'.h3m')).is_file() or (folder/'Expansions/HotA/Maps'/(key+'.h3m')).is_file():
                listing.insert('end',(title or 'Untitled')+'   '+(key[4:12] if key.startswith('map-') else '')+'\n')
        listing.configure(state='disabled')
    def add(archive):
        path=(filedialog.askopenfilename(parent=dialog,title='Choose a map ZIP',filetypes=[('ZIP','*.zip')])
              if archive else filedialog.askdirectory(parent=dialog,title='Choose a folder with maps'))
        if not path:return
        try:
            note.configure(text='Checking maps…')
            dialog.update_idletasks()
            with activity_lock(home):count,skipped=add_maps(Path(path),folder)
            note.configure(text=f'{count} maps found. {skipped} skipped. Close to return to your games.')
            refresh()
        except (ValueError,RuntimeError,OSError,zipfile.BadZipFile,EOFError):
            note.configure(text='Could not add maps. Check the folder or ZIP is available and try again.')
    ttk.Button(actions,text='Add folder',command=lambda:add(False)).pack(side='left')
    ttk.Button(actions,text='Add ZIP',command=lambda:add(True)).pack(side='left',padx=6)
    ttk.Button(actions,text='Close',command=dialog.destroy).pack(side='right')
    dialog.bind('<Escape>',lambda e:dialog.destroy())
    refresh()
    parent.wait_window(dialog)

if __name__=='__main__':
    found,skipped=scan(source())
    print(len(found),'multiplayer candidates,',len(skipped),'skipped')
    for file,reason in skipped:print(file,reason)
