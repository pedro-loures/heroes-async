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
        if str(exc)==roster.MISSING:raise
        raise ValueError('This invitation is unavailable. Check the game code and try again.') from None
    taken = [(s,p) for s,p in zip(humans,picks) if p is not None]
    mask = sum(1 << s for s in humans)
    occupied = sum(1 << s for s,_ in taken)
    return dict(HEROES_PICK_ROLES=f'{mask} {occupied}',
                HEROES_JOIN_OPTIONS=roster.options(dict(map=room['map'],humans=humans,choices=picks_without_gaps(picks))))


def picks_without_gaps(picks):
    return [p if p is not None else [-1,-1,-1] for p in picks]


def stage_maps(folder, room, inventory=None):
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
        if not room and info.get('expansion')=='hota':
            destination=folder/'Horn of the Abyss'
            destination.mkdir(exist_ok=True)
        (destination/(name+'.h3m')).write_bytes(raw)
        staged[key] = name
    if not staged:
        raise ValueError(BAD_MAP)
    return staged


def result(line, staged, room):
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
            if name!=room['map'] or humans!=room['humans'] or room['choices'][pos] is not None:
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
    if spec.get('expansion')=='hota':request['modSet']=hota.CATALOG['modSet']
    if room is None:
        request.update(map=name,humans=humans)
        if name not in roster.MAPS:request['scenario']=roster.restrictions(spec)
    elif name not in roster.MAPS:
        request['digest']=name[4:]
    return request


def start(folder,env,output):
    return subprocess.Popen([str(CLIENT),'--nointro'],cwd=engine.BIN,env=env,
                            stdout=output,stderr=output,creationflags=engine.launch_flags())


@contextmanager
def session(room=None):
    """One private profile per selection. Never send a login or a game code to the engine."""
    if not CLIENT.is_file():
        raise ValueError('Install the latest Heroes Async app to select a map.')
    settings = invitation_settings(room)
    with activity_lock(engine.HOME), tempfile.TemporaryDirectory(dir=engine.HOME,prefix='picker-') as temporary:
        folder = Path(temporary)
        inventory=roster.installed() if room is None else None
        staged = stage_maps(folder/'Maps',room,inventory)
        if any(name in hota.CATALOG['maps'] for name in staged.values()):
            from mod_snapshot import prepare_match
            prepare_match(folder,hota.CATALOG['modSet'])
        engine.install_windows_display(folder)
        for directory in ('Data','Mp3'):
            source = engine.DATA/directory
            if source.is_dir():
                engine.link_content(source,folder/directory)
        env = {k:v for k,v in os.environ.items() if not k.startswith(('HA_','HEROES_'))}
        env.update(settings,HEROES_PROFILE=str(folder),HEROES_PICKER='1',HEROES_DESKTOP_PICKER='1')
        if any(name in hota.CATALOG['maps'] for name in staged.values()):
            env['HEROES_HOTA_PICKER']='1'
        if not engine.PORTABLE:
            env['PATH'] = r'C:\msys64\ucrt64\bin;'+env['PATH']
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
                            selected=result(line[14:].decode('utf-8').strip(),staged,room)
                            return selected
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


def pick(parent,room=None):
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
        with session(room) as poll:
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
        return selection
    except OSError:
        raise ValueError('Could not open the map selector. Check your installation and try again.') from None
    finally:
        if dialog.winfo_exists():
            dialog.destroy()
        if previous and previous.winfo_exists():
            previous.grab_set()
