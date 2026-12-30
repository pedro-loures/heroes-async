"""Private x64 Windows player. Resolve imported PE libraries without copying the toolchain."""
import hashlib,json,os,struct,sys,zipfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
src=root/'upstream/vcmi'
bin=src/'out/build/windows-mingw-release/bin'
mingw=Path('C:/msys64/ucrt64/bin')
python=Path(sys.base_prefix)
out=root/'downloads/Heroes-Async-Windows-Pilot.zip'
assert sys.version_info[:2]==(3,12)
def imports(path):
    b=path.read_bytes()
    def u(off):return struct.unpack_from('<I',b,off)[0]
    pe=u(60)
    assert b[pe:pe+6]==b'PE\0\0\x64\x86',path
    opt=pe+24
    sections=opt+struct.unpack_from('<H',b,pe+20)[0]
    def offset(rva):
        for i in range(struct.unpack_from('<H',b,pe+6)[0]):
            addr=sections+40*i
            delta=rva-u(addr+12)
            if 0<=delta<u(addr+16):return u(addr+20)+delta
        raise ValueError(path)
    for index,size,field in [(1,20,12),(13,32,4)]:
        table=u(opt+112+8*index)
        if not table:continue
        p=offset(table)
        while u(p+field):
            start=offset(u(p+field))
            yield b[start:b.index(b'\0',start)].decode('ascii')
            p+=size
def runtime():
    todo=[bin/n for n in ('HeroesAsyncRoster.exe','HeroesAsyncTurns.exe','HeroesAsyncDisplay.exe','HeroesAsyncPicker.exe','HeroesAsyncVCMI.exe','VCMI_lib.dll')]
    todo.append(bin/'VCMI_launcher.exe')
    # Ship the pilot engines. MMAI is an unrelated optional model with separate dependencies.
    todo+=[p for p in (bin/'AI').glob('*.dll') if p.name!='MMAI.dll']
    seen=set()
    while todo:
        p=todo.pop()
        name=p.name.lower()
        if name in seen:continue
        seen.add(name)
        yield p
        for lib in imports(p):
            if lib.lower().startswith(('api-ms-','ext-ms-')) or lib.lower() in seen:continue
            if (bin/'AI'/lib).exists():todo.append(bin/'AI'/lib)
            elif (bin/lib).exists():todo.append(bin/lib)
            elif (mingw/lib).exists():todo.append(mingw/lib)
            elif not (Path(os.environ['SystemRoot'])/'System32'/lib).exists():raise ValueError((p,lib))

files={}
def tree(folder,prefix,allow=lambda p:True):
    for p in folder.rglob('*'):
        if not p.is_file() or '__pycache__' in p.parts or not allow(p):continue
        files[prefix+'/'+p.relative_to(folder).as_posix()]=p
def build():
    import mod_registry
    mod_registry.check_manager((bin/'HeroesAsyncVCMI.exe').read_bytes(),mod_registry.load(mod_registry.SOURCE.read_bytes()))
    files['runtime/verified_mods.json']=mod_registry.SOURCE
    libs=list(runtime())
    print('PE closure',len(libs),sum(p.stat().st_size for p in libs)//1048576,'MiB',flush=True)
    for p in libs:files['runtime/'+('AI/' if p.parent==bin/'AI' else '')+p.name]=p
    tree(src/'config','runtime/config',lambda p:p.name!='dirs.json')
    tree(src/'Mods/vcmi','runtime/Mods/vcmi',lambda p:p.suffix.lower() not in ('.webm','.wav'))
    files['license-vcmi.txt']=src/'license.txt'
    files['cloud/maps.json']=root/'cloud/maps.json'
    files['platform_app/vcmi-catalog.json']=root/'platform_app/vcmi-catalog.json'
    files['platform_app/music.json']=root/'platform_app/music.json'
    for n in ('engine','mod_snapshot','hota','map_inventory','roster','scenarios','windows_player','windows_mods','windows_sync','turn_alerts','windows_rooms','windows_signin','update_state','lobby_art','lobby_theme','scenario_art','desktop_picker','release_check','release_verifier'):
        files['platform_app/'+n+'.py']=root/'platform_app'/(n+'.py')
    for name in ('python.exe','python312.dll','python3.dll','vcruntime140.dll','vcruntime140_1.dll','LICENSE.txt'):
        files['python/'+name]=python/name
    tree(python/'Lib','python/Lib',lambda p:p.suffix in ('.py','.pem') and not set(p.relative_to(python/'Lib').parts)&{'test','tests','idlelib','site-packages','ensurepip','venv','turtledemo'})
    tree(python/'DLLs','python/DLLs',lambda p:p.suffix in ('.pyd','.dll') and not p.name.startswith('_test'))
    for n in ('tcl8','tk8.6','tcl8.6'):tree(python/'tcl'/n,'python/tcl/'+n)
    tree(mingw.parent/'share/licenses','licenses',lambda p:p.stat().st_size<500000)
    files['README.txt']=root/'tools/windows-quickstart.txt'
    files['Play.cmd']=root/'tools/Play.cmd'
    manifest={}
    data=Path.home()/'AppData/Local/HeroesAsync/phase0/profileA/Data'
    hashes={p.name:hashlib.file_digest(p.open('rb'),'sha256').hexdigest() for p in data.iterdir() if p.is_file() and p.suffix.lower() in ('.lod','.vid','.snd')}
    assert len(hashes)==8
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        for dest,p in sorted(files.items()):
            assert p.suffix.lower() not in ('.lod','.mp3','.vid','.snd','.vsgm1','.h3m','.dmp','.sqlite')
            data=p.read_bytes()
            z.writestr('HeroesAsync/'+dest,data)
            if dest.startswith('runtime/'):manifest[dest]=hashlib.sha256(data).hexdigest()
        z.writestr('HeroesAsync/runtime.json',json.dumps(manifest,indent=2))
        z.writestr('HeroesAsync/content.json',json.dumps(hashes,indent=2))
    with zipfile.ZipFile(out) as z: assert z.testzip() is None
    print(out.name,out.stat().st_size,hashlib.file_digest(out.open('rb'),'sha256').hexdigest())
if __name__=='__main__':build()
