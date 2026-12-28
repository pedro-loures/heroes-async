"""Install the pinned HotA dependency set into an isolated, inactive profile."""
import hashlib,io,json,os,stat,tempfile,zipfile,zlib
import shutil
from pathlib import Path

REVISION='5bb6802229e73ac642bcf951b9327f3b8b254215'
PACKAGE='hota-'+REVISION+'.zip'
MODULES=('airShip','artifacts','bulwark','cannon','confluxVaultofAshes','cove','factory',
         'heroes','highlandsTerrain','interference','mapDecorations','mapObjects','mapSupport',
         'neutralCreatures','neutralCreatures/Mods/ancientAltar','terrainOverlays','wastelandTerrain')
ROOTS=('',)+tuple('mods/'+name+'/' for name in MODULES)
# SHA-256 of sorted (path,size) and (path,size,Git blob id) lists respectively.
LAYOUT='4b776fc3335e49049eeb43554c0b34bf71b8e88ca29141e70fd53f3ed5bdd040'
CONTENT='8b0a87165986428ba62c8e759969f85af1c72613109466b22515dc666bde6953'
WAITING='Horn of the Abyss maps are saved separately until compatibility checks pass.'
UNAVAILABLE='Horn of the Abyss maps are saved. Expansion unavailable. Classic games still work.'

def catalog():
    path=Path(__file__).resolve().parents[1]/'cloud/hota.json'
    return json.loads(path.read_bytes()) if path.exists() else {'maps':{},'modSet':None}

CATALOG=catalog()

def profile():
    """Derive only the tested map support closure in a separate immutable profile."""
    import engine,mod_snapshot
    expected=CATALOG['modSet']
    if not expected or engine.MAC:return None
    target=engine.HOME/'Expansions'/expected[:12]
    if target.is_dir() and mod_snapshot.identify(target)['sha256']==expected:return target
    for base in mod_snapshot.available_profiles():
        source=base/'Mods/hota'
        if not (source/'mod.json').is_file() or not (source/'mods/mapSupport/mod.json').is_file():continue
        if mod_snapshot.read_json(source/'mod.json').get('version')!='1.8.005':continue
        target.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            staged=Path(tmp)/'preset'
            for root in ROOTS:
                dest=staged/'Mods/hota'/root
                dest.mkdir(parents=True,exist_ok=True)
                for name in ('mod.json','content.zip'):
                    path=source/root/name
                    if path.is_file():shutil.copyfile(path,dest/name)
            (staged/'config').mkdir()
            choices={k.lower().replace('/mods/','.'):True for k in MODULES}
            preset={'mods':['vcmi','core','hota'],'settings':{'hota':choices}}
            (staged/'config/modSettings.json').write_text(json.dumps({'activePreset':'default','presets':{'default':preset}}))
            if mod_snapshot.identify(staged)['sha256']==expected:
                if target.exists():raise ValueError('The local HotA copy has changed. Repair it before playing.')
                staged.rename(target)
                return target
    return None

def installed():
    import engine
    folder=engine.DATA/'Expansions/HotA/Maps'
    if not folder.is_dir() or not CATALOG['maps'] or not profile():return {}
    return {key:dict(spec,digest=key[4:],file=key+'.h3m',expansion='hota')
            for key,spec in CATALOG['maps'].items() if (folder/(key+'.h3m')).is_file()}

def digest(rows):
    return hashlib.sha256(json.dumps(sorted(rows),separators=(',',':')).encode()).hexdigest()

def required(name):
    return any(name==root+'mod.json' or name.lower().startswith(root.lower()+'content/') for root in ROOTS)

def verify(entries,read,destination=None):
    # Validate the entire path list before using even one archive path on disk.
    if digest(entries)!=LAYOUT:
        raise ValueError('Incomplete or different HotA package.')
    files=[]
    for name,size in entries:
        data=read(name)
        if len(data)!=size:raise ValueError('Incomplete HotA file.')
        blob=hashlib.sha1(b'blob %d\0'%size+data).hexdigest()
        files.append((name,size,blob))
        if destination is not None:
            path=destination/name
            path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('xb') as f:f.write(data)
    if digest(files)!=CONTENT:raise ValueError('HotA verification failed.')

def check(folder):
    if not folder.is_dir():raise ValueError('Missing HotA installation.')
    entries=[]
    def fail(error):raise error
    for base,dirs,files in os.walk(folder,onerror=fail):
        for name in dirs+files:
            p=Path(base)/name
            if p.is_symlink() or getattr(p,'is_junction',lambda:False)():raise ValueError('Linked mod file.')
        for name in files:
            p=Path(base)/name
            entries.append((p.relative_to(folder).as_posix(),p.stat().st_size))
    verify(entries,lambda key:(folder/key).read_bytes())

def install(profile,package):
    target=profile/'releases'/REVISION[:12]
    if target.exists():
        try:
            check(target/'Mods/hota')
            return target
        except ValueError:
            # Keep the old copy until a verified replacement is available.
            pass
    target.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(package) as archive,tempfile.TemporaryDirectory(dir=target.parent) as work:
        roots=[i.filename[:-8] for i in archive.infolist()
               if i.filename=='mod.json' or (i.filename.count('/')==1 and i.filename.endswith('/mod.json'))]
        if len(roots)!=1:raise ValueError('Missing or ambiguous expansion.')
        prefix=roots[0]
        entries=[]
        for item in archive.infolist():
            if item.is_dir() or not item.filename.startswith(prefix):continue
            name=item.filename[len(prefix):]
            if not required(name):continue
            if stat.S_ISLNK(item.external_attr>>16):raise ValueError('Linked mod file.')
            entries.append((name,item.file_size))
        stage=Path(work)/'profile'
        verify(entries,lambda key:archive.read(prefix+key),stage/'Mods/hota')
        if target.exists():
            import uuid
            previous=target.with_name('damaged-'+uuid.uuid4().hex[:12])
            target.rename(previous)
            try:stage.rename(target)
            except OSError:
                previous.rename(target)
                raise
        else:stage.rename(target)
    return target

def prepare(profile):
    from engine import RUNTIME_ROOT
    try:
        install(profile,RUNTIME_ROOT/'expansions'/PACKAGE)
        return WAITING
    except (OSError,ValueError,RuntimeError,EOFError,zipfile.BadZipFile,zlib.error):
        return UNAVAILABLE

def inspect_header(data):
    f=io.BytesIO(data)
    def n(size=1):
        b=f.read(size)
        if len(b)!=size:raise ValueError('Incomplete Horn of the Abyss header.')
        return int.from_bytes(b,'little')
    def skip(size):
        if size>len(data)-f.tell():raise ValueError('Incomplete Horn of the Abyss header.')
        f.seek(size,1)
    def string():skip(n(4))
    if n(4)!=32:raise ValueError('Expected Horn of the Abyss.')
    revision=n(4)
    if revision not in (7,8):raise ValueError('Unsupported Horn of the Abyss revision.')
    version=tuple(n(4) for _ in range(3)) if revision==8 else ()
    mirror,arena,terrains,towns,difficulty,hire=n(),n(),n(4),n(4),n(),n()
    force=n() if revision==8 else 0
    players,size,levels=n(),n(4),n()
    if (terrains,towns)!=(12,11) or not 0<size<=252 or levels>1 or difficulty>31 or max(mirror,arena,hire,force,players)>1:
        raise ValueError('Unsupported Horn of the Abyss settings.')
    string()
    string()
    skip(2)
    human,ai,masks=[],[],[]
    for seat in range(8):
        h,a=n(),n()
        if max(h,a)>1:raise ValueError('Invalid Horn of the Abyss seat.')
        if not h and not a:
            skip(13)
            continue
        if h:human.append(seat)
        if a:ai.append(seat)
        skip(2)
        masks.append(n(2))
        skip(1)
        if n():skip(5)
        skip(1)
        if n()!=255:
            skip(1)
            string()
        skip(1)
        count=n(4)
        if count>256:raise ValueError('Invalid hero count.')
        for _ in range(count):
            skip(1)
            string()
    victory=n()
    if victory!=255 and victory>12:raise ValueError('Invalid victory type.')
    return dict(revision=revision,version=version,size=size,mirror=mirror,arena=arena,
                terrains=terrains,towns=towns,difficulty=difficulty,hire=hire,forced=force,
                humanSeats=human,aiSeats=ai,seatMasks=masks,
                humans=len(human),solo=bool(human) and len(set(human)-set(ai))<=1,
                victory=victory,cove=any(m&512 for m in masks),factory=any(m&1024 for m in masks))
