"""Link classic and roster chat clients against the pinned Display build's unchanged libraries."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import os,subprocess,sys,tempfile,zipfile

root=Path(__file__).resolve().parents[1]
vcmi=Path(sys.argv[1]).resolve()
build=vcmi/'out/build/windows-mingw-release'
pin='6901839ae9760dfcd1d5ff2c4aa4ef6968fee752'
probe=sys.argv[2:]==['--test-input']
if sys.argv[2:] and not probe:raise ValueError('Expected --test-input or no flags')
out=root/'local'/('chat-probe' if probe else 'chat-build')
out.mkdir(exist_ok=True,parents=True)
os.environ['PATH']=r'C:\msys64\ucrt64\bin;C:\msys64\usr\bin;'+os.environ['PATH']
commands=subprocess.check_output(['ninja','-t','commands','vcmiclient'],cwd=build,text=True).splitlines()
link,=[c.split(' && ')[1] for c in commands if ' -o bin/HeroesAsyncDisplay.exe' in c.replace('\\','/')]
common=['server/CVCMIServer','client/GameChatHandler','client/adventureMap/CInGameConsole','client/CServerHandler','client/CPlayerInterface']
classic=['clientapp/EntryPoint','client/lobby/CLobbyScreen','client/lobby/OptionsTab','client/lobby/OptionsTabBase']
with tempfile.TemporaryDirectory() as temp:
    src=Path(temp)
    archive=src/'source.zip'
    clean=vcmi.parent/'chat-base'
    if clean.is_dir():
        with zipfile.ZipFile(archive,'w') as z:
            for d in ['client','clientapp','server','lib','include','AI/Nullkiller','AI/Nullkiller2','vcmiqt']:
                for source in (clean/d).rglob('*'):
                    if source.is_file():z.write(source,source.relative_to(clean))
    else:
        subprocess.run(['git','archive','--format=zip','-o',str(archive),pin,'client','clientapp','server','lib','include','AI/Nullkiller','AI/Nullkiller2','vcmiqt'],cwd=vcmi,check=True)
    def patch(name):
        for line in (root/'tools'/name).read_bytes().splitlines():
            if line.startswith(b'--- a/'):
                f=src/line[6:].decode()
                f.write_bytes(f.read_bytes().replace(b'\r\n',b'\n'))
        subprocess.run(['git','apply','--whitespace=nowarn','-'],input=(root/'tools'/name).read_bytes().replace(b'\r\n',b'\n'),cwd=src,check=True)

    def compile_unit(stem):
        source=stem+'.cpp'
        cmd,=[c for c in commands if c.endswith('/'+source)]
        obj=(out/(variant+'-'+Path(stem).name+'.obj')).as_posix()
        flags=cmd.split(' -MD ')[0]
        includes=' '.join('-I'+(src/d).as_posix() for d in ['client','server','lib','include','.'])
        cmd=flags.replace(' -I',' '+includes+' -I',1)+' -c '+(src/source).as_posix()+' -o '+obj
        subprocess.run(cmd,cwd=build,check=True)
        print('Compiled',variant,stem,flush=True)
        return obj

    for variant in ['Roster','Turns']:
        with zipfile.ZipFile(archive) as z:z.extractall(src)
        if variant=='Roster':
            patch('heroes-async-display.patch')
            patch('roster.patch')
        else:
            patch('heroes-async-current.patch')
            patch('classic-lobby-sync.patch')
        patch('no-lan-roster.patch')
        patch('heroes-async-chat.patch')
        if variant=='Roster':patch('r006-phase3a-roster-native.patch')
        if probe:
            console=src/'client/adventureMap/CInGameConsole.cpp'
            s=console.read_text(encoding='utf8')
            s=s.replace('// Check whether text input', '''static bool typed = false;
    if(!typed && isActive() && GAME->interface() && GAME->interface()->cingconsole==this && !GAME->server().getGameChat().getChatHistory().empty() && GAME->server().getGameChat().getChatHistory().back().senderName=="two"){
        typed=true;
        startEnteringText();
        textInputted("Hello from the adventure map");
        endEnteringText(true);
    }
    // Check whether text input''')
            console.write_text(s,encoding='utf8')
        units=common+(classic if variant=='Turns' else ['server/processors/HeroPoolProcessor','server/CGameHandler','server/processors/NewTurnProcessor'])
        with ThreadPoolExecutor(max_workers=3) as pool:
            objects=list(pool.map(compile_unit,units))
        cmd=link
        if variant=='Turns':
            entry,=[arg for arg in cmd.split() if arg.endswith('EntryPoint.cpp.obj')]
            cmd=cmd.replace(entry,objects.pop(len(common)))
        base=cmd.split(' -o ')[1].split()[0]
        target=(out/('HeroesAsync'+variant+'.exe')).as_posix()
        cmd=cmd.replace(' -o '+base,' '+' '.join(objects)+' -o '+target)
        subprocess.run(cmd,cwd=build,check=True)
        print('Linked',target,flush=True)

