"""One native game process per turn. No network or profile-global config edits."""
import sys, platform
import os, re, time, uuid, subprocess, hashlib, json, struct
from pathlib import Path
if os.environ.get('HEROES_LOG_BASE'):
    from windows_diagnostics import record,engine_log
else:
    def record(event,exc=None):pass
    def engine_log(folder):return folder/'run.txt'

BASE = Path(__file__).resolve().parents[1]
VERSIONED = BASE.parent.name == 'apps' and re.fullmatch('[0-9a-f]{64}', BASE.name) is not None
RUNTIME_ROOT = BASE.parent.parent if VERSIONED else BASE
MAC = sys.platform == 'darwin'
if MAC and VERSIONED:
    # Installed app versions live outside the read-only .app bundle.
    RUNTIME_ROOT = Path(os.environ['HEROES_BUNDLE_RESOURCES']).resolve(strict=True)

def mac_runtime(base, cpu):
    if cpu not in ('x86_64', 'arm64'):
        raise RuntimeError('This Mac needs a different version of Heroes Async.')
    return base/'runtime'/cpu/'Contents'/'MacOS'

def client_path(name):
    return BIN/('vcmiclient' if MAC else name+'.exe')

def link_content(source, dest):
    if MAC:
        dest.symlink_to(source.resolve(strict=True), target_is_directory=True)
    else:
        import _winapi
        _winapi.CreateJunction(str(source.resolve()),str(dest))

def launch_flags():
    return 0 if MAC else subprocess.CREATE_NO_WINDOW

BIN = BASE/'upstream/vcmi/out/build/windows-mingw-release/bin'
HOME = Path(os.environ.get('LOCALAPPDATA',Path.home()))/'HeroesAsync'
DATA = HOME/'phase0/profileA'
PORTABLE = (RUNTIME_ROOT/'runtime/HeroesAsyncRoster.exe').is_file()
if MAC:
    PORTABLE = True
    BIN = mac_runtime(RUNTIME_ROOT, platform.machine())
    HOME = Path.home()/'Library'/'Application Support'/'HeroesAsync'
    DATA = HOME/'content'
elif PORTABLE:
    BIN = RUNTIME_ROOT/'runtime'
    HOME = HOME/'WindowsPlayer'
    DATA = HOME/'content'
MAP = 'Maps/Arrogance.h3m'
MAP_HASH = 'bbb824733fad2f76420442aee02027b4dc17d7c64ca6c5c46a413974e6bf06a3'
RULES = 'vcmi-1.7.5-6901839-async1-core-vcmi-sequential-battleAI:'+MAP_HASH
SEATS = (0,1,5)

def install_windows_display(folder,preview=False,resolution=(1280,720)):
    """Seed an isolated VCMI profile, without touching global user preferences."""
    width,height=resolution
    scale=max(100,round(min(width/1024,height/720)*100))
    cfg=folder/'config'
    cfg.mkdir(exist_ok=True)
    options={
        'video':dict(fullscreen=False,realFullscreen=False,
                     resolution=dict(width=width,height=height,scaling=scale),
                     upscalingFilter='none',fontUpscalingFilter='nearest',
                     downscalingFilter='nearest',useHdTextures=True),
        'adventure':dict(tileZoom=32,backgroundDimLevel=48,borderScroll=not preview,
                         minimapShowHeroes=True,showMovePath=True),
        'battle':dict(showQueue=True,queueSize='small',queueSmallOutside=True,
                      enableQuickSpellPanel=True,movementHighlightOnHover=True,
                      stackRange=True,showHealthBar=False),
        'gameTweaks':dict(compactTownCreatureInfo=True,enableLargeSpellbook=True)
    }
    (cfg/'settings.json').write_text(json.dumps(options,indent=2),encoding='utf-8')

def sha(b):
    return hashlib.sha256(b).hexdigest()

def validate(b):
    if not 16<=len(b)<=32*1024*1024 or not b.startswith(b'VCMI'+struct.pack('<i',902)+b'VCMISVG'):
        raise ValueError('Expected a VCMI 902 save with a body')

def reports(events):
    result=[]
    for line in events:
        if line.startswith('ASYNC BATTLE '):
            a,b,x,y,z,na,nb=map(int,line.split()[2:])
            r=dict(attacker=a,defender=b,tile=[x,y,z],initial=[na,nb])
        elif line.startswith('ASYNC LOSSES '):
            la,lb,ea,eb=map(int,line.split()[2:])
            r.update(losses=[la,lb],survivors=[na-la,nb-lb],experience=[ea,eb])
        elif line.startswith('ASYNC APPLIED '):
            victor,loser,groups=map(int,line.split()[2:])
            r.update(winner=victor,artifacts_moved=groups)
            result.append(r)
    return result

RESULT_CLIENT=client_path('HeroesAsyncTurns')
if not RESULT_CLIENT.exists():RESULT_CLIENT=client_path('HeroesAsyncDisplay')

def outcomes(events):
    rows={}
    for line in events:
        if line.startswith('ASYNC OUTCOME '):
            player,won,day,*score=map(int,line.split()[2:])
            rows[player]=dict(player=player,won=bool(won),day=day,score=score)
        elif line.startswith('ASYNC STATS '):
            player,*stats=map(int,line.split()[2:])
            rows[player]['stats']=stats
    return list(rows.values())

def configure_audio(env, silent):
    if silent:
        env['SDL_AUDIODRIVER']='dummy'
    elif env.get('SDL_AUDIODRIVER')=='dummy':
        env.pop('SDL_AUDIODRIVER')

def present(result,*,view=None,limit=None,resolution=(1280,720)):
    """Display the saved outcome in the native client without loading another player's save."""
    if not RESULT_CLIENT.exists():raise ValueError('Build the native results client first.')
    folder=HOME/'presentations'/uuid.uuid4().hex
    folder.mkdir(parents=True)
    install_windows_display(folder,preview=view is not None,resolution=resolution)
    for d in ('Data','Mp3'):
        link_content(DATA/d,folder/d)
    env={k:v for k,v in os.environ.items() if not k.startswith(('HA_','HEROES_'))}
    args=[int(result['won']),result['day'],*result['score']]
    env.update(HEROES_PROFILE=str(folder),HEROES_END_SCREEN=' '.join(map(str,args)))
    configure_audio(env,view is not None)
    if not PORTABLE:env['PATH']=r'C:\msys64\ucrt64\bin;'+env['PATH']
    if view:env.update(HEROES_FRAME=view.name,SDL_VIDEODRIVER='dummy',SDL_RENDER_DRIVER='software')
    log=engine_log(folder)
    with log.open('wb') as f:
        process=subprocess.Popen([str(RESULT_CLIENT),'--nointro'],cwd=BIN,env=env,
            stdout=f,stderr=f,creationflags=launch_flags())
        try:
            code=process.wait(timeout=limit)
            record('Result window exit '+str(code))
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait()
    if code or f'ASYNC PRESENTED {args[0]}' not in log.read_text(errors='replace'):
        raise RuntimeError('Could not show the native result. See '+str(log))
    return log

def session(seat,blob=None,*,test=None,folder=None,limit=None,count=3,view=None,art="auto",delegated=False,scenario=None,match_rules=RULES,resolution=(1280,720),checkpoint=None,solo_until=None,chat_folder=None):
    map_path,rules=MAP,RULES
    custom=match_rules!=RULES
    dynamic=custom and '|v2:' in match_rules
    if dynamic:
        from roster import CLIENT, parse, resolve
        if scenario or test not in (None,'matrix') or not CLIENT.is_file():
            raise ValueError('Hosted roster client required.')
        setup=parse(match_rules)
        count=len(setup['humans'])
        if seat not in setup['humans'] or (not blob and seat!=setup['humans'][0]):
            raise ValueError('Wrong player for this match.')
        file,scenario=resolve(setup['map'])
        map_path='Maps/'+setup['map']+'.h3m'
        rules=match_rules
    elif custom:
        from scenarios import CLIENT, parse, resolve
        if test or scenario or not CLIENT.is_file():raise ValueError('Scenario client required.')
        setup=parse(match_rules)
        file,scenario=resolve(setup['map'])
        map_path='Maps/'+file.name
        rules=match_rules
    elif scenario:
        from map_inventory import source,header
        if test not in ('matrix','century') or delegated or view:raise ValueError('Isolated matrix runs only.')
        file=source()/scenario['file']
        if file.parent!=source() or header(file)!=scenario:raise ValueError('Scenario mismatch.')
        map_path='Maps/'+file.name
        rules=RULES.replace(MAP_HASH,scenario['digest'])
    elif sha((DATA/MAP).read_bytes())!=MAP_HASH: raise ValueError('Arrogance map mismatch')
    if checkpoint is not None:
        if not dynamic or count!=1 or delegated:raise ValueError('Solo saves require one human player.')
        # The desktop selector binary also contains the continuous solo turn handler.
        CLIENT=client_path('HeroesAsyncPicker')
        if not CLIENT.is_file():raise ValueError('Install the latest Heroes Async app to play solo.')
    if solo_until is not None and (test!='matrix' or checkpoint is None):
        raise ValueError('A day limit is only available in isolated solo tests.')
    if blob: validate(blob)
    folder=folder or HOME/'turns'/uuid.uuid4().hex[:16]
    folder.mkdir(parents=True)
    if dynamic and 'modSet' in setup:
        from mod_snapshot import prepare_match
        prepare_match(folder,setup['modSet'])
    if test is None:
        install_windows_display(folder,preview=view is not None,resolution=resolution)
    for d in ('Data','Maps','Mp3'):
        if scenario and d=='Maps':
            (folder/d).mkdir()
            raw=file.read_bytes()
            if sha(raw)!=scenario['digest']:raise ValueError('Map content changed.')
            (folder/map_path).write_bytes(raw)
        else:link_content(DATA/d,folder/d)
    saves=folder/'Saves'
    saves.mkdir()
    env={k:v for k,v in os.environ.items() if not k.startswith(('HA_','HEROES_'))}
    env.update(HEROES_PROFILE=str(folder),HEROES_SEAT=str(seat),HEROES_COUNT=str(count),
               HEROES_SESSION=map_path)
    configure_audio(env,test is not None or delegated or view is not None)
    if chat_folder and checkpoint is None:env['HEROES_GAME_CHAT']=chat_folder
    if checkpoint is not None:env['HEROES_SOLO']='1'
    if solo_until is not None:env['HA_SOLO_UNTIL']=str(solo_until)
    if not PORTABLE:env['PATH']=r'C:\msys64\ucrt64\bin;'+env['PATH']
    if dynamic:
        from roster import options
        env['HEROES_HUMANS']=str(sum(1<<n for n in setup['humans']))
        if not blob:env['HEROES_OPTIONS']=options(setup)
    elif custom and not blob:
        from scenarios import options
        env['HEROES_OPTIONS']=options(setup)
    if blob:
        (saves/'Received.vsgm1').write_bytes(blob)
        env.update(HEROES_SESSION='Saves/Received',HEROES_RESUME='1')
    if view:
        env.update(HEROES_FRAME=view.name,SDL_VIDEODRIVER='dummy',SDL_RENDER_DRIVER='software')
    if delegated:
        if view or test or not RESULT_CLIENT.exists():raise ValueError('AI requires the isolated Windows client.')
        env.update(HEROES_DELEGATE=str(seat),SDL_VIDEODRIVER='dummy',SDL_RENDER_DRIVER='software')
    if test:
        env.update(SDL_VIDEODRIVER='dummy',SDL_RENDER_DRIVER='software')
        if scenario:
            env.update(HA_MAP=env['HEROES_SESSION'],HA_MATRIX_PASS='1',HA_ROUTE=str(folder/'orders.txt'))
            if test=='century':env['HA_MATRIX_LONG']='1'
        if test in ('pass','attack'):
            env.update(HA_MAP=env['HEROES_SESSION'],HA_ROUTE=str(folder/'orders.txt'))
            if test=='pass':env['HA_FINISH']='1'
            else:(folder/'orders.txt').write_text('1 1 18 25')
    output=saves/'Outgoing.vsgm1'
    log=engine_log(folder)
    started=time.monotonic()
    confirmed=set()
    with log.open('wb') as f:
        client=RESULT_CLIENT if RESULT_CLIENT.exists() else client_path('VCMI_client')
        if not MAC and test is None and not delegated:
            for name in ('HeroesAsyncTurns.exe','HeroesAsyncDisplay.exe','HeroesAsyncPacks.exe','HeroesAsyncHDLocal.exe','HeroesAsyncHDExchange.exe','HeroesAsyncHDScroll.exe','HeroesAsyncHD.exe'):
                if (BIN/name).exists():
                    client=BIN/name
                    break
            if not PORTABLE and client.name in ('HeroesAsyncPacks.exe','HeroesAsyncTurns.exe','HeroesAsyncDisplay.exe'):
                from local_art import prepare
                if prepare(folder,BASE,art):env.update(HEROES_LOCAL_HD='1',HEROES_PACK_FRAME='1')
        if custom:client=CLIENT
        if custom or client==RESULT_CLIENT:env['HEROES_ARCHIVE']='1'
        p=subprocess.Popen([str(client),'--nointro'],env=env,cwd=BIN,
            stdout=f,stderr=f,creationflags=launch_flags())
        record('Engine started pid='+str(p.pid))
        try:
            while True:
                text=log.read_text(errors='replace')
                if scenario and not blob:
                    opened=re.search(r'^Open map file: (.+)$',text,re.M)
                    if opened and opened[1].strip().casefold().removesuffix('.h3m')!=map_path.casefold().removesuffix('.h3m'):
                        raise RuntimeError('Unexpected map in '+str(log))
                events=[x for x in text.splitlines() if x.startswith('ASYNC ')]
                if 'ASYNC REFUSE' in text or 'Failed to save game' in text or 'Aborting game start!' in text:
                    raise ValueError('Turn refused or failed to save. See '+str(log))
                won=re.search(r'ASYNC RESULT (\d+) 1',text)
                lost=(checkpoint is not None and f'ASYNC RESULT {seat} 0' in text
                      and f'ASYNC SOLO DEFEAT CLOSED {seat}' in text)
                moved=re.search(r'ASYNC HANDOFF (\d+) (\d+)',text)
                ready=re.search(r'ASYNC READY (\d+) (\d+)',text)
                if checkpoint is not None:
                    for saved in re.finditer(r'Game has been saved as Saves/Solo(\d+)(?=\s)',text):
                        day=int(saved[1])
                        if day in confirmed:continue
                        data=(saves/f'Solo{day}.vsgm1').read_bytes()
                        validate(data)
                        meta=dict(seat=seat,next=seat,winner=None,day=day,outcomes=outcomes(events),
                                  reports=[],digest=sha(data),rules=rules)
                        checkpoint(meta,data)
                        confirmed.add(day)
                        if day==solo_until:return None,None
                    if moved:raise ValueError('This game version cannot continue solo play. Update Heroes Async.')
                if test=='attack' and 'HA battleEnded' in text:
                    (folder/'orders.txt').write_text('2 1 -1 0')
                if test=='open' and ready:
                    time.sleep(1)
                    if output.exists(): raise ValueError('Re-exported on load')
                    return {'ready':int(ready[1])},None
                archived=lost or 'ASYNC ARCHIVE CLOSED' in text
                if lost or (won and (archived or (not custom and client!=RESULT_CLIENT))) or (not won and moved and output.exists() and 'Game has been saved as Saves/Outgoing' in text[moved.end():]):
                    b=(saves/'Final.vsgm1').read_bytes() if archived else None if won else output.read_bytes()
                    if b: validate(b)
                    rows=outcomes(events)
                    meta=dict(seat=seat,next=None if won or lost else int(moved[1]),winner=int(won[1]) if won else None,
                              day=max((r['day'] for r in rows),default=int(ready[2]) if ready else 1) if won or lost else int(moved[2]),
                              outcomes=rows,reports=reports(events),digest=sha(b or b''),rules=rules)
                    if lost:meta['soloDefeat']=True
                    (folder/'result.json').write_text(json.dumps(meta))
                    return meta,b
                if view and (view.stop or time.monotonic()-view.last>900):
                    raise ValueError('Browser session stopped. Restart from the last published turn.')
                if checkpoint is not None and p.poll()==0 and ready and not won:
                    return None,None
                if p.poll() is not None or (limit and time.monotonic()-started>limit):
                    record('Engine stopped before result exit='+str(p.poll()))
                    raise RuntimeError('No confirmed result. See '+str(log))
                time.sleep(.15)
        except Exception as exc:
            record('Turn failed',exc)
            raise
        finally:
            if p.poll() is None:
                p.terminate()
                p.wait()
            record('Engine closed exit='+str(p.returncode))
