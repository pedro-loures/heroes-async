"""Build the Windows GUI launcher and per-user setup from the pilot runtime."""
import hashlib,os,subprocess,zipfile,json,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
import mod_registry
registry=mod_registry.SOURCE.read_bytes()
choices=mod_registry.load(registry)
accounts=sys.argv[1:]==['--account-test']
hosted=sys.argv[1:]==['--hosted']
if sys.argv[1:] and not (accounts or hosted):
    raise SystemExit('Expected --account-test, --hosted or no arguments')
work=root/'local'/('account-setup-build' if accounts else 'setup-build')
if hosted:work=root/'local'/'hosted-setup-build'
if hosted and os.environ.get('HEROES_WEB_BUILD')=='1':
    work=work/'web'
if os.environ.get('HEROES_SETUP_VARIANT')=='zip':
    work=work/'zip'
elif os.environ.get('HEROES_SETUP_VARIANT')=='catalog':
    work=work/'catalog'
elif os.environ.get('HEROES_SETUP_VARIANT')=='mod-selection':
    work=work/'mod-selection'
elif os.environ.get('HEROES_SETUP_VARIANT')=='mod-resolver':
    work=work/'mod-resolver'
elif os.environ.get('HEROES_SETUP_VARIANT')=='mod-maps':
    work=work/'mod-maps'
elif os.environ.get('HEROES_SETUP_VARIANT')=='no-lan':
    work=work/'no-lan'
work.mkdir(parents=True,exist_ok=True)
compiler=Path(os.environ['SystemRoot'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
def compile_gui(target,*args):
    subprocess.run([compiler,'/nologo','/platform:x64','/target:winexe','/codepage:65001','/optimize+',
                    '/out:'+str(target),*(['/define:ACCOUNT_TEST'] if accounts else ['/define:HOSTED'] if hosted else []),*args],check=True,cwd=work)
launcher=work/'Heroes Async.exe'
compile_gui(launcher,root/'tools/WindowsLauncher.cs',root/'tools/LocalLogs.cs')
mods=work/'HeroesAsyncMods.exe'
compile_gui(mods,'/define:MODS_APP',root/'tools/HotASetup.cs')
player=work/'player.zip'
picker=root/'upstream/vcmi/out/build/windows-mingw-release/bin/HeroesAsyncPicker.exe'
roster=picker.with_name('HeroesAsyncRoster.exe')
manager=picker.with_name('HeroesAsyncVCMI.exe')
standard=picker.with_name('VCMI_launcher.exe')
probe=picker.with_name('HeroesModMapProbe.exe')
rule_probe=picker.with_name('HeroesModRuleProbe.exe')
rule_library=picker.with_name('VCMI_rul.dll')
if not probe.is_file():raise SystemExit('Build the native map checker with tools/build_mod_map_probe.py first.')
if not rule_probe.is_file() or not rule_library.is_file():raise SystemExit('Build the rule checker with tools/build_hota_rule_probe.py first.')
if not manager.is_file():raise SystemExit('Build the VCMI manager with tools/build_native_mods.py first.')
if not picker.is_file():
    raise SystemExit('Run tools/build_native_picker.py first to build the desktop map selector.')
if not roster.is_file():
    raise SystemExit('Run tools/build_roster.py first to build the multiplayer client.')
with zipfile.ZipFile(root/'downloads/Heroes-Async-Windows-Pilot.zip') as source,zipfile.ZipFile(player,'w',zipfile.ZIP_DEFLATED,compresslevel=3) as out:
    # The Windows release installer obtains the two runtime DLLs after consent.
    if hosted:
        reference=Path(os.environ['HEROES_REFERENCE_PLAYER'])
        with reference.open('rb') as stream:
            if hashlib.file_digest(stream,'sha256').hexdigest()!='98423bc96d8fa71dbcf61ea3ce2b2b086d4069ea747d55b805d9b7b69a65d507':
                raise SystemExit('Unexpected Windows notice source')
        with zipfile.ZipFile(reference) as previous:
            for name in previous.namelist():
                if name.startswith('HeroesAsync/licenses/extra/') or name=='HeroesAsync/licenses/engine-terms.txt':
                    out.writestr(name,previous.read(name))
    for name in source.namelist():
        if hosted and name.lower() in ('heroesasync/python/vcruntime140.dll','heroesasync/python/vcruntime140_1.dll'):continue
        if name=='HeroesAsync/runtime/VCMI_launcher.exe':continue
        if name in ('HeroesAsync/runtime.json','HeroesAsync/runtime/verified_mods.json','HeroesAsync/runtime/HeroesAsyncPicker.exe','HeroesAsync/runtime/HeroesAsyncRoster.exe','HeroesAsync/runtime/HeroesAsyncMods.exe','HeroesAsync/runtime/HeroesAsyncVCMI.exe','HeroesAsync/runtime/HeroesModMapProbe.exe','HeroesAsync/runtime/HeroesModRuleProbe.exe','HeroesAsync/runtime/VCMI_rul.dll'):continue
        if name.startswith('HeroesAsync/platform_app/') or name in ('HeroesAsync/Play.cmd','HeroesAsync/README.txt'):continue
        out.writestr(name,source.read(name))
    manifest=json.loads(source.read('HeroesAsync/runtime.json'))
    data=standard.read_bytes()
    manifest['runtime/VCMI_launcher.exe']=hashlib.sha256(data).hexdigest()
    out.writestr('HeroesAsync/runtime/VCMI_launcher.exe',data)
    data=picker.read_bytes()
    manifest['runtime/HeroesAsyncPicker.exe']=hashlib.sha256(data).hexdigest()
    out.writestr('HeroesAsync/runtime/HeroesAsyncPicker.exe',data)
    data=roster.read_bytes()
    manifest['runtime/HeroesAsyncRoster.exe']=hashlib.sha256(data).hexdigest()
    out.writestr('HeroesAsync/runtime/HeroesAsyncRoster.exe',data)
    data=mods.read_bytes()
    manifest['runtime/HeroesAsyncMods.exe']=hashlib.sha256(data).hexdigest()
    out.writestr('HeroesAsync/runtime/HeroesAsyncMods.exe',data)
    data=probe.read_bytes()
    manifest['runtime/HeroesModMapProbe.exe']=hashlib.sha256(data).hexdigest()
    out.writestr('HeroesAsync/runtime/HeroesModMapProbe.exe',data)
    for path in (rule_probe,rule_library):
        data=path.read_bytes()
        manifest['runtime/'+path.name]=hashlib.sha256(data).hexdigest()
        out.writestr('HeroesAsync/runtime/'+path.name,data)
    data=manager.read_bytes()
    mod_registry.check_manager(data,choices)
    manifest['runtime/verified_mods.json']=hashlib.sha256(registry).hexdigest()
    out.writestr('HeroesAsync/runtime/verified_mods.json',registry)
    manifest['runtime/HeroesAsyncVCMI.exe']=hashlib.sha256(data).hexdigest()
    out.writestr('HeroesAsync/runtime/HeroesAsyncVCMI.exe',data)
    out.writestr('HeroesAsync/runtime.json',json.dumps(manifest,indent=2))
    for module in ('engine','game_chat','mod_snapshot','mod_selection','mod_map_inventory','mod_map_validation','mod_map_runtime','hota','map_inventory','roster','scenarios','windows_player','windows_mods','windows_sync','turn_alerts','windows_rooms','windows_signin','windows_diagnostics','update_state'):
        out.write(root/'platform_app'/(module+'.py'),'HeroesAsync/platform_app/'+module+'.py')
    for module in ('lobby_art','lobby_theme','scenario_art','desktop_picker','player_preferences','release_check','release_verifier'):
        out.write(root/'platform_app'/(module+'.py'),'HeroesAsync/platform_app/'+module+'.py')
    out.write(launcher,'HeroesAsync/Heroes Async.exe')
    out.write(root/'platform_app/vcmi-catalog.json','HeroesAsync/platform_app/vcmi-catalog.json')
    out.write(root/'platform_app/music.json','HeroesAsync/platform_app/music.json')
    out.write(root/'platform_app/windows_import.py','HeroesAsync/platform_app/windows_import.py')
    if hosted:
        for module in ('desktop_supervisor','desktop_updater','windows_updater','update_controls','release_channel'):
            out.write(root/'platform_app'/(module+'.py'),'HeroesAsync/platform_app/'+module+'.py')
    if accounts or hosted:
        out.write(root/'platform_app/windows_accounts.py','HeroesAsync/platform_app/windows_accounts.py')
        out.write(root/'cloud/hota.json','HeroesAsync/cloud/hota.json')
    if accounts:
        for name in ('account_test.py','test_accounts.py'):
            out.write(root/'tools'/name,'HeroesAsync/platform_app/'+name)
        server='HeroesAsync/server/'
        out.write(root/'tools/account_server.cjs',server+'account_server.cjs')
        for name in ('accounts.js','schema.sql'):
            out.write(root/'local/accounts'/name,server+name)
        node,mf=json.loads((root/'local/accounts/deps.json').read_text())
        out.write(node,server+'node.exe')
        packages={}
        def include(folder):
            folder=folder.resolve()
            meta=json.loads((folder/'package.json').read_text(encoding='utf8'))
            name=meta['name']
            if name in packages:
                assert packages[name]==folder
                return
            packages[name]=folder
            for f in folder.rglob('*'):
                rel=f.relative_to(folder)
                if f.is_file() and 'node_modules' not in rel.parts:
                    out.write(f,server+'node_modules/'+name+'/'+rel.as_posix())
            base=folder.parents[int(name.startswith('@'))]
            for dep in meta.get('dependencies',{}):
                include(base/dep)
            for dep in meta.get('optionalDependencies',{}):
                if (base/dep/'package.json').exists():include(base/dep)
        include(Path(mf))
    elif not hosted:out.write(root/'tools/windows-quickstart.txt','HeroesAsync/README.txt')
with player.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest().upper()
(work/'Build.cs').write_text('static class Build { public const string Hash="'+digest+
    '"; public static readonly HotASetup.ModChoice[] Mods = new HotASetup.ModChoice[] {'+
    ','.join('new HotASetup.ModChoice('+','.join(json.dumps(x) for x in
        (m['id'],m['name']+' '+m['version'],m['hint']))+')' for m in choices)+'}; }')
setup=work/'Heroes-Async-Account-Setup.exe' if accounts else root/'downloads/Heroes-Async-Setup.exe'
if hosted:setup=work/'Heroes-Async-Online-Setup.exe'
if os.environ.get('HEROES_SETUP_VARIANT')=='zip':
    setup=setup.with_name(setup.stem+'-ZIP.exe')
compile_gui(setup,'/r:System.IO.Compression.dll','/r:System.IO.Compression.FileSystem.dll',
            '/r:System.Net.Http.dll','/r:System.Web.dll','/resource:player.zip,player.zip','Build.cs',
            root/'tools/WindowsRuntime.cs','/resource:'+str(root/'tools/windows-terms.txt')+',windows-terms.txt',
            '/resource:'+str(root/'tools/cloud_folder.py')+',cloud_folder.py',root/'tools/CloudFolder.cs',
            root/'tools/CloudZip.cs',root/'tools/GameSource.cs',root/'tools/LocalLogs.cs',root/'tools/HotASetup.cs',root/'tools/WindowsSetup.cs')
print(setup.name,setup.stat().st_size,hashlib.sha256(setup.read_bytes()).hexdigest())
