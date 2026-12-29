"""Inspect a mod-contained map with the pinned VCMI engine in a temporary profile.

The same native metadata is checked when players join and load turns.
"""
import os
import hashlib
import json
import subprocess
import shutil
import re
import tempfile
from pathlib import Path

import engine
import mod_map_inventory
import mod_map_validation
import mod_snapshot


def probe_path(probe=None):
    runtime=engine.selected_runtime()
    try:probe=Path(probe or runtime/'HeroesModRuleProbe.exe').resolve(strict=True)
    except OSError:raise ValueError('Install the latest Heroes Async app to open this mod map') from None
    if engine.PORTABLE:
        manifest=json.loads((runtime.parent/'runtime.json').read_text())
        if (probe.parent!=runtime.resolve() or probe.name not in ('HeroesModMapProbe.exe','HeroesModRuleProbe.exe') or
            hashlib.sha256(probe.read_bytes()).hexdigest()!=manifest.get('runtime/'+probe.name)):
            raise ValueError('The map checker is damaged. Reinstall Heroes Async.')
        if probe.name=='HeroesModRuleProbe.exe':
            try:library=(runtime/'VCMI_rul.dll').read_bytes()
            except OSError:raise ValueError('The map checker is damaged. Reinstall Heroes Async.') from None
            if hashlib.sha256(library).hexdigest()!=manifest.get('runtime/VCMI_rul.dll'):
                raise ValueError('The map checker is damaged. Reinstall Heroes Async.')
    return probe


def export_staged(profile, *, probe=None):
    """Export the VCMI-resolved map resources into a fresh private profile folder."""
    profile=Path(profile)
    probe=probe_path(probe)
    destination=profile/'ha-map-export'
    if destination.exists():raise ValueError('Map inspection profile is not empty')
    env={k:v for k,v in os.environ.items() if not k.startswith(('HA_','HEROES_'))}
    env.update(HEROES_PROFILE=str(profile),SDL_AUDIODRIVER='dummy')
    run=subprocess.run([str(probe),'--export-maps'],cwd=probe.parent,env=env,capture_output=True,text=True,
                       encoding='utf-8',errors='replace',timeout=120)
    if run.returncode:raise ValueError('VCMI could not discover maps in the selected mods')
    markers=[line for line in run.stdout.splitlines() if line.startswith('HA_EXPORT_OK ')]
    if len(markers)!=1:raise ValueError('VCMI did not finish checking mod maps')
    try:count=int(markers[0].split()[1])
    except (ValueError,IndexError):raise ValueError('Invalid VCMI map inventory') from None
    files=list(destination.iterdir())
    if count!=len(files):raise ValueError('Incomplete VCMI map inventory')
    rows=[]
    for file in files:
        if not file.is_file() or file.is_symlink() or not re.fullmatch(r'[0-9]+\.(h3m|vmap)',file.name):
            raise ValueError('Invalid VCMI map export')
        with file.open('rb') as stream:
            digest=hashlib.file_digest(stream,'sha256').hexdigest()
        rows.append(dict(key='map-'+digest,digest=digest,format=file.suffix,path=file))
    return rows


def inspect(profile, expected, key, *, data=None, manager=None, probe=None):
    profile=Path(profile)
    manager=Path(manager or engine.selected_runtime()/'HeroesAsyncVCMI.exe')
    probe=probe_path(probe)
    data=Path(data or engine.DATA)
    if not (data/'Data').is_dir():raise ValueError('Heroes III game data is missing')
    verified,active=mod_snapshot.validate_with_vcmi(profile,manager,return_active=True)
    if verified!=expected:raise ValueError('The selected mods have changed')
    with tempfile.TemporaryDirectory(prefix='ha-mod-map-') as temp:
        root=Path(temp)/'p'
        mod_snapshot.stage(profile,root,expected)
        (root/'Maps').mkdir()
        (root/'logs').mkdir(exist_ok=True)
        (root/'cache').mkdir(exist_ok=True)
        engine.link_content(data/'Data',root/'Data')
        exported=export_staged(root,probe=probe)
        row=next((item for item in exported if item['key']==key),None)
        if row is not None:
            map_file=root/'Maps'/(key+row['format'])
            shutil.copyfile(row['path'],map_file)
        else:
            row=find_map(profile,expected,key,active)
            map_file=root/'Maps'/(key+row['format'])
            materialize(profile,expected,key,map_file,active=active)
        env={k:v for k,v in os.environ.items() if not k.startswith(('HA_','HEROES_'))}
        env.update(HEROES_PROFILE=str(root),SDL_AUDIODRIVER='dummy')
        run=subprocess.run([str(probe),key],cwd=probe.parent,env=env,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=120)
        if run.returncode or 'HA_LOAD_OK' not in run.stdout.splitlines():
            raise ValueError('VCMI could not load this map with the selected mods')
        info=mod_map_validation.parse(run.stdout+'\n'+run.stderr,key=key)
        if mod_snapshot.identify(profile)!=expected:raise ValueError('The selected mods have changed')
        return dict(map=key,modSet=expected['sha256'],format=row['format'],metadata=info,
                    metadataHash=mod_map_validation.digest(info),
                    warnings=mod_map_validation.unsupported_rules(run.stdout+'\n'+run.stderr,key))


def scenario(info):
    players=info['metadata']['players']
    seats=sorted(map(int,players))
    return dict(kind='vcmi',format=info['format'],metadataHash=info['metadataHash'],
                seats=seats,human=[s for s in seats if players[str(s)]['human']],
                ai=[s for s in seats if players[str(s)]['ai']])


def check_room(room, profile, *, data=None, manager=None, probe=None):
    """Check cross-player map, mod and choice consistency."""
    expected=mod_snapshot.identify(profile)
    if room.get('modSet')!=expected['sha256']:
        raise ValueError('This game needs the same enabled mods as the host')
    info=inspect(profile,expected,room['map'],data=data,manager=manager,probe=probe)
    if room.get('scenario')!=scenario(info):
        raise ValueError('This game needs matching VCMI map information')
    validate(info,room['humans'],room['choices'])
    return info



def validate(info,humans,picks):
    spec=scenario(info)
    if (not isinstance(humans,list) or not isinstance(picks,list) or len(humans)!=len(picks)
        or not humans or any(type(s)!=int or s not in spec['human'] for s in humans)
        or humans!=sorted(set(humans)) or any(s not in humans and s not in spec['ai'] for s in spec['seats'])):
        raise ValueError('Invalid players for this map')
    used=set()
    for seat,choice in zip(humans,picks):
        if choice is None:continue
        mod_map_validation.validate_choice(info['metadata'],seat,choice)
        if choice[1]!=-1:
            if choice[1] in used:raise ValueError('A hero is already selected')
            used.add(choice[1])
    return True

def locate(mod_set):
    import hota
    if mod_set and mod_set==hota.CATALOG.get('modSet'):
        profile=hota.profile()
        if profile:
            expected=mod_snapshot.identify(profile)
            if expected['sha256']==mod_set:
                return profile,expected
    for profile in mod_snapshot.available_profiles():
        try:
            expected=mod_snapshot.identify(profile)
        except (OSError,KeyError,ValueError,TypeError):
            continue
        if expected['sha256']==mod_set:
            return profile,expected
    raise ValueError('Install and enable the same mod versions as the host')


def find_map(profile,expected,key,active):
    if not isinstance(key,str) or not re.fullmatch('map-[0-9a-f]{64}',key):
        raise ValueError('Invalid map identity')
    rows=mod_map_inventory.scan(profile,expected,active=active)
    row=next((item for item in rows if item['key']==key),None)
    if row is not None:return row
    import hota
    if key in hota.CATALOG['maps']:
        path=engine.DATA/'Expansions'/'HotA'/'Maps'/(key+'.h3m')
        if path.is_file():
            return dict(key=key,digest=key[4:],format='.h3m',file=path.name,hota=True)
    import roster
    from map_inventory import scan
    entries,_=scan(roster.source())
    info=next((item for item in entries.values() if item['digest']==key[4:]),None)
    if info is None:raise ValueError('This game needs the same map version as the host')
    return dict(key=key,digest=key[4:],format='.h3m',file=info['file'])


def materialize(profile,expected,key,destination,*,active):
    profile,destination=Path(profile),Path(destination)
    row=find_map(profile,expected,key,active)
    if 'file' not in row:
        return mod_map_inventory.materialize(profile,key,destination,expected,active=active)
    import roster
    source=(engine.DATA/'Expansions'/'HotA'/'Maps' if row.get('hota') else roster.source())/row['file']
    created=False
    try:
        with source.open('rb') as original,destination.open('xb') as out:
            created=True
            shutil.copyfileobj(original,out,1024*1024)
        if hashlib.sha256(destination.read_bytes()).hexdigest()!=row['digest'] or mod_snapshot.identify(profile)!=expected:
            raise ValueError('The selected map or mods changed while preparing the game')
    except BaseException:
        if created:destination.unlink(missing_ok=True)
        raise
    return row


def materialize_match(mod_set,key,destination,format):
    profile,expected=locate(mod_set)
    _,active=mod_snapshot.validate_with_vcmi(profile,engine.selected_runtime()/'HeroesAsyncVCMI.exe',return_active=True)
    with tempfile.TemporaryDirectory(prefix='ha-map-source-') as tmp:
        staged=Path(tmp)/'p'
        mod_snapshot.stage(profile,staged,expected)
        (staged/'Maps').mkdir()
        (staged/'logs').mkdir(exist_ok=True)
        engine.link_content(engine.DATA/'Data',staged/'Data')
        exported=export_staged(staged)
        row=next((item for item in exported if item['key']==key),None)
        if row is not None:
            if row['format']!=format:raise ValueError('This game needs the same map format as the host')
            destination=Path(destination)
            created=False
            try:
                with row['path'].open('rb') as src,destination.open('xb') as dst:
                    created=True
                    shutil.copyfileobj(src,dst,1024*1024)
                if hashlib.sha256(destination.read_bytes()).hexdigest()!=key[4:] or mod_snapshot.identify(profile)!=expected:
                    raise ValueError('The selected map or mods changed while preparing the game')
            except BaseException:
                if created:destination.unlink(missing_ok=True)
                raise
            return row
    result=materialize(profile,expected,key,destination,active=active)
    if result['format']!=format:
        Path(destination).unlink(missing_ok=True)
        raise ValueError('This game needs the same map format as the host')
    return result
