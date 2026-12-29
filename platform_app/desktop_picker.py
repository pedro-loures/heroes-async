"""Open VCMI's local multiplayer screen, returning one validated online request."""
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import tempfile
import zlib

import engine
import hota
import roster
from update_state import activity_lock

CLIENT = engine.client_path('HeroesAsyncPicker')
BAD_MAP = 'The matching multiplayer map is missing or changed. Use Set up game data and try again.'
BAD_PICK = 'Those starting options are unavailable. Choose another open colour or hero and try again.'
WAITING = object()
DEFAULT = object()


def available_seat(room,seat):
    if 'finishSeat' in room:
        return seat==room['finishSeat'] and seat in room.get('pending',[])
    return seat not in room.get('pending',[])


def invitation_settings(room):
    if room is None:
        return {}
    try:
        spec=roster.check_room(room)
        humans,picks = room['humans'],room['choices']
        roster.validate_spec(spec,humans,picks,allow_open=True)
        if None not in picks:
            raise ValueError()
    except (KeyError,TypeError,ValueError) as exc:
        if str(exc)==roster.MISSING or str(exc).startswith(('This game needs','Install and enable','VCMI could not load','The map checker is damaged')):raise
        raise ValueError('This invitation is unavailable. Check the game code and try again.') from None
    taken = [(s,p) for s,p in zip(humans,picks) if p is not None or not available_seat(room,s)]
    mask = sum(1 << s for s in humans)
    occupied = sum(1 << s for s,_ in taken)
    if mask==occupied:raise ValueError('All colours have been taken. Refresh My games.')
    return dict(HEROES_PICK_ROLES=f'{mask} {occupied}',
                HEROES_JOIN_OPTIONS=roster.options(dict(room,choices=picks_without_gaps(picks)),
                                                  spec.get('nativeMetadata')))


def picks_without_gaps(picks):
    return [p if p is not None else [-1,-1,-1] for p in picks]


def stage_maps(folder, room, inventory=None, *, allow_empty=False, flat_hota=False):
    """Expose only verified, installed maps. VCMI supplies the names and descriptions."""
    folder.mkdir()
    staged = {}
    names=roster.MAPS if inventory is None else inventory
    for name in ([room['map']] if room else names):
        try:
            if inventory is None or room:
                path,info = roster.resolve(name)
            else:
                info=inventory[name]
                path=(engine.DATA/'Expansions/HotA/Maps' if info.get('expansion')=='hota' else roster.source())/info['file']
            raw = path.read_bytes()
            if engine.sha(raw)!=info['digest']:
                continue
        except (OSError,ValueError,EOFError,zlib.error):
            continue
        key = name.casefold()
        if key in staged:
            raise ValueError(BAD_MAP)
        destination=folder
        if not room and info.get('expansion')=='hota' and not flat_hota:
            destination=folder/'Horn of the Abyss'
            destination.mkdir(exist_ok=True)
        (destination/(name+'.h3m')).write_bytes(raw)
        staged[key] = name
    if not staged and not allow_empty:
        raise ValueError(BAD_MAP)
    return staged


def result(line, staged, room, mod_set=DEFAULT):
    try:
        uri,fields = line.split('|')
        name = staged[Path(uri.replace('\\','/')).stem.casefold()]
        mask,seat,town,hero,bonus = map(int,fields.split())
        if not 0 < mask < 256:
            raise ValueError()
        humans = [s for s in range(8) if mask & (1<<s)]
        pos = humans.index(seat)
        # VCMI HeroTypeID::RANDOM is -2. The online roster uses -1 for
        # an unset hero. Faction and bonus already share the online values.
        choice = [town,-1 if hero == -2 else hero,bonus]
        spec=roster.lookup(name)
        if name not in roster.MAPS and spec.get('expansion')!='hota':
            # The engine supplies a map-authored hero automatically. Do not
            # submit it as a selectable hero or overwrite it at launch.
            if hero==spec['fixed'][spec['seats'].index(seat)]:choice[1]=-1
        if room:
            if not available_seat(room,seat) or name!=room['map'] or humans!=room['humans'] or room['choices'][pos] is not None:
                raise ValueError()
            picks = room['choices'].copy()
        else:
            picks = [None]*len(humans)
        picks[pos] = choice
        roster.validate_spec(spec,humans,picks,allow_open=True)
    except (ValueError,TypeError,KeyError,IndexError) as exc:
        if str(exc)==roster.MISSING:raise
        raise ValueError(BAD_PICK) from None
    try:
        if name in roster.MAPS:roster.resolve(name)
    except (OSError,ValueError,EOFError,zlib.error):
        raise ValueError(BAD_MAP) from None
    request = dict(seat=seat,choice=choice)
    if spec.get('expansion')=='hota':
        import mod_map_runtime,mod_snapshot
        profile=hota.profile()
        if not profile:raise ValueError('Open Options → Mods and install the matching HotA content.')
        expected=mod_snapshot.identify(profile)
        if expected['sha256']!=hota.CATALOG['modSet']:
            raise ValueError('This game needs a matching HotA version.')
        info=mod_map_runtime.inspect(profile,expected,name)
        if info.get('warnings'):request['_mapWarnings']=info['warnings']
        request['modSet']=hota.CATALOG['modSet']
    elif room and room.get('modSet'):request['modSet']=room['modSet']
    elif mod_set is not DEFAULT and mod_set:request['modSet']=mod_set
    if room is None:
        request.update(map=name,humans=humans)
        if name not in roster.MAPS:request['scenario']=roster.restrictions(spec)
    elif name not in roster.MAPS:
        request['digest']=name[4:]
    return request



def native_result(line,staged,room,mod_set):
    import mod_map_runtime
    try:
        uri,fields=line.split('|')
        key=staged[Path(uri.replace('\\','/')).stem.casefold()]
        mask,seat,town,hero,bonus=map(int,fields.split())
        if not 0<mask<256:raise ValueError()
        humans=[s for s in range(8) if mask & (1<<s)]
        position=humans.index(seat)
        profile,expected=mod_map_runtime.locate(mod_set)
        info=mod_map_runtime.inspect(profile,expected,key)
        if info['metadata'].get('recruitmentMask'):
            engine.require_recruitment_support()
        if info['metadata'].get('disabledCombinations'):
            engine.require_combination_support()
        if info['metadata'].get('townRules'):
            engine.require_town_event_support()
        spec=mod_map_runtime.scenario(info)
        authored=info['metadata']['players'][str(seat)]['customHero']
        choice=[town,-1 if hero==-2 or (authored>=0 and hero==authored) else hero,bonus]
        if room:
            if not available_seat(room,seat) or key!=room['map'] or humans!=room['humans'] or room['choices'][position] is not None or room['scenario']!=spec:
                raise ValueError()
            picks=room['choices'].copy()
        else:picks=[None]*len(humans)
        picks[position]=choice
        mod_map_runtime.validate(info,humans,picks)
        request=dict(seat=seat,choice=choice,modSet=mod_set)
        if info.get('warnings'):
            request['_mapWarnings']=info['warnings']
        if room:request['digest']=key[4:]
        else:request.update(map=key,humans=humans,scenario=spec)
        return request
    except (ValueError,TypeError,KeyError,IndexError,OSError) as exc:
        if str(exc).startswith(('Install the latest Heroes Async engine','Install a compatible Heroes Async engine','The Heroes Async engine is damaged')):
            raise
        raise ValueError(BAD_PICK) from exc


def stage_mod_maps(profile,maps_folder,staged,room=None):
    import mod_map_runtime,mod_snapshot,shutil
    expected,active=mod_snapshot.validate_with_vcmi(profile,engine.selected_runtime()/'HeroesAsyncVCMI.exe',return_active=True)
    rows=mod_map_runtime.export_staged(profile)
    native=set()
    try:
        for row in rows:
            key=row['key']
            if room and key!=room['map']:continue
            if room and row['format']!=room['scenario']['format']:raise ValueError(BAD_MAP)
            destination=maps_folder/(key+row['format'])
            if destination.exists():
                if engine.sha(destination.read_bytes())!=row['digest']:raise ValueError(BAD_MAP)
            else:shutil.copyfile(row['path'],destination)
            if engine.sha(destination.read_bytes())!=row['digest']:raise ValueError(BAD_MAP)
            staged[key.casefold()]=key
            native.add(key.casefold())
        if room and not native:
            name=room['map']
            mod_map_runtime.materialize(profile,expected,name,maps_folder/(name+room['scenario']['format']),active=active)
            staged[name.casefold()]=name
            native.add(name.casefold())
        if mod_snapshot.identify(profile)!=expected:raise ValueError('Mods changed while preparing maps')
    finally:
        shutil.rmtree(profile/'ha-map-export')
    return native

def start(folder,env,output):
    return subprocess.Popen([str(engine.selected_runtime()/CLIENT.name),'--nointro'],cwd=engine.selected_runtime(),env=env,
                            stdout=output,stderr=output,creationflags=engine.launch_flags())


@contextmanager
def session(room=None, mod_set=DEFAULT):
    """One private profile per selection. Never send a login or a game code to the engine."""
    if not (engine.selected_runtime()/CLIENT.name).is_file():
        raise ValueError('Install the latest Heroes Async app to select a map.')
    settings = invitation_settings(room)
    with activity_lock(engine.HOME), tempfile.TemporaryDirectory(dir=engine.HOME,prefix='picker-') as temporary:
        folder = Path(temporary)
        inventory=roster.installed() if room is None else None
        selected = room.get('modSet') if room else mod_set
        if inventory is not None and selected is not DEFAULT:
            wants_hota = selected == hota.CATALOG.get('modSet') and selected is not None
            inventory = {k:v for k,v in inventory.items() if (v.get('expansion')=='hota') == wants_hota}
        if selected is DEFAULT:
            selected = hota.CATALOG['modSet'] if inventory and any(v.get('expansion')=='hota' for v in inventory.values()) else None
        if selected:
            from mod_snapshot import prepare_match
            prepare_match(folder,selected)
        for directory in ('Data','Mp3'):
            source = engine.DATA/directory
            if source.is_dir():
                engine.link_content(source,folder/directory)
        native_room=bool(room and room.get('scenario',{}).get('kind')=='vcmi')
        if native_room:
            (folder/'Maps').mkdir()
            staged={}
            native=stage_mod_maps(folder,folder/'Maps',staged,room)
        else:
            generic=bool(not room and selected and selected!=hota.CATALOG.get('modSet'))
            hota_native=bool(not room and selected and selected==hota.CATALOG.get('modSet'))
            if generic:
                inventory={'map-'+v['digest']:v for v in inventory.values()}
            if generic:
                staged=stage_maps(folder/'Maps',room,inventory,allow_empty=True)
            elif hota_native:
                staged=stage_maps(folder/'Maps',room,inventory,flat_hota=True)
            else:
                staged=stage_maps(folder/'Maps',room,inventory)
            native=set(staged) if hota_native else set()
            if generic:
                native=set(staged)
                native.update(stage_mod_maps(folder,folder/'Maps',staged))
            if not staged:raise ValueError(BAD_MAP)
        engine.install_windows_display(folder)
        env = {k:v for k,v in os.environ.items() if not k.startswith(('HA_','HEROES_'))}
        env.update(settings,HEROES_PROFILE=str(folder),HEROES_PICKER='1',HEROES_DESKTOP_PICKER='1')
        if any(name in hota.CATALOG['maps'] for name in staged.values()):
            env['HEROES_HOTA_PICKER']='1'
        if native:
            (folder/'allowed-maps.txt').write_text('\n'.join(staged.values()),encoding='utf8')
            env['HEROES_MOD_PICKER']='1'
        if not engine.PORTABLE:
            env['PATH'] = r'C:\msys64\ucrt64\bin;'+env['PATH']
        engine.linux_profile(folder,env)
        log = folder/'picker.log'
        with log.open('wb') as output, log.open('rb') as records:
            child = start(folder,env,output)
            try:
                def poll():
                    ended = child.poll() is not None
                    while True:
                        offset = records.tell()
                        line = records.readline()
                        if not line.endswith(b'\n'):
                            records.seek(offset)
                            break
                        if line.startswith(b'ASYNC PICK CANCEL'):
                            return None
                        if line.startswith(b'ASYNC DESKTOP '):
                            text=line[14:].decode('utf-8').strip()
                            key=Path(text.split('|',1)[0].replace('\\','/')).stem.casefold()
                            return native_result(text,staged,room,selected) if key in native else result(text,staged,room,selected)
                    if ended:
                        if child.returncode:
                            raise ValueError('The map screen closed unexpectedly. Check your game data and try again.')
                        return None
                    return WAITING
                yield poll
            finally:
                if child.poll() is None:
                    child.terminate()
                    try:
                        child.wait(timeout=4)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait()


def confirm_map_warnings(parent,selection):
    """Confirm local engine limitations before creating or joining the room."""
    if not selection:
        return selection
    warnings=selection.pop('_mapWarnings',[])
    if warnings:
        from tkinter import messagebox
        message=('Some rules in this map may work differently with VCMI:\n\n' +
                 '\n'.join('• '+warning for warning in warnings) +
                 '\n\nThe game may play differently from the map creator’s intent. Continue?')
        if not messagebox.askyesno('Map compatibility',message,parent=parent):
            return None
    return selection


def pick(parent,room=None,mod_set=DEFAULT):
    """Keep the account lobby responsive while the native window owns selection."""
    import tkinter as tk
    from tkinter import ttk
    previous = parent.grab_current()
    dialog = tk.Toplevel(parent)
    dialog.transient(parent)
    dialog.title('Join game' if room else 'New game')
    ttk.Label(dialog,text='Choose your starting options in Heroes III.',padding=15).pack()
    ttk.Button(dialog,text='Cancel',command=dialog.destroy).pack(pady=(0,12))
    dialog.bind('<Escape>',lambda e:dialog.destroy())
    dialog.grab_set()
    dialog.update_idletasks()
    selection = None
    try:
        with session(room,mod_set) as poll:
            def check():
                nonlocal selection
                try:
                    value = poll()
                except (OSError,ValueError) as error:
                    value = error
                if value is WAITING:
                    dialog.after(80,check)
                else:
                    selection = value
                    dialog.destroy()
            dialog.after(80,check)
            parent.wait_window(dialog)
        if isinstance(selection,Exception):
            raise selection
        return confirm_map_warnings(parent,selection)
    except OSError:
        raise ValueError('Could not open the map selector. Check your installation and try again.') from None
    finally:
        if dialog.winfo_exists():
            dialog.destroy()
        if previous and previous.winfo_exists():
            previous.grab_set()
