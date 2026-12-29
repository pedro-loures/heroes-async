"""Local bootstrap components. The caller supplies a verified catalog and packages."""
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import secrets
import subprocess
import tempfile
import threading
import zipfile


WINDOWS_APP_FILES = frozenset((
    'cloud/hota.json',
    'cloud/maps.json',
    'platform_app/desktop_picker.py',
    'platform_app/engine.py',
    'platform_app/game_chat.py',
    'platform_app/hota.py',
    'platform_app/lobby_art.py',
    'platform_app/lobby_theme.py',
    'platform_app/map_inventory.py',
    'platform_app/mod_map_inventory.py',
    'platform_app/mod_map_runtime.py',
    'platform_app/mod_map_validation.py',
    'platform_app/mod_selection.py',
    'platform_app/mod_snapshot.py',
    'platform_app/music.json',
    'platform_app/player_preferences.py',
    'platform_app/release_check.py',
    'platform_app/release_verifier.py',
    'platform_app/roster.py',
    'platform_app/scenario_art.py',
    'platform_app/scenarios.py',
    'platform_app/update_controls.py',
    'platform_app/update_state.py',
    'platform_app/vcmi-catalog.json',
    'platform_app/windows_accounts.py',
    'platform_app/windows_diagnostics.py',
    'platform_app/windows_import.py',
    'platform_app/windows_mods.py',
    'platform_app/windows_player.py',
    'platform_app/windows_rooms.py',
    'platform_app/windows_signin.py',
    'platform_app/windows_sync.py',
))


def prepare(root, archive, build, *, resources=None):
    """Install a signed app payload alongside the existing runtime, never over it."""
    if build.component!='app' or not re.fullmatch('[a-f0-9]{64}', build.digest):
        raise ValueError('Invalid app identity.')
    apps = root/'apps'
    apps.mkdir(exist_ok=True)
    if apps.resolve()!=root.resolve()/'apps' or apps.is_symlink():
        raise ValueError('Unexpected app directory.')
    dest = apps/build.digest
    with archive.open('rb') as source:
        if hashlib.file_digest(source,'sha256').hexdigest()!=build.digest:
            raise ValueError('App package changed after verification.')
        source.seek(0)
        with zipfile.ZipFile(source) as bundle, tempfile.TemporaryDirectory(dir=apps) as tmp:
            stage = Path(tmp)/'app'
            seen = set()
            total = 0
            for item in bundle.infolist():
                name = item.filename
                if (name not in ('cloud/maps.json','cloud/hota.json','platform_app/vcmi-catalog.json','platform_app/music.json') and
                        not re.fullmatch(r'platform_app/[a-z][a-z0-9_]*\.py',name)):
                    raise ValueError('Unexpected file in app package.')
                if build.system=='Windows' and name not in WINDOWS_APP_FILES:
                    raise ValueError('Unexpected Windows app module.')
                total += item.file_size
                if name in seen or total>64*1024*1024:
                    raise ValueError('Invalid app package.')
                seen.add(name)
                out = stage/name
                out.parent.mkdir(parents=True,exist_ok=True)
                out.write_bytes(bundle.read(item))
            if not {'platform_app/windows_player.py','platform_app/engine.py',
                    'cloud/maps.json','platform_app/music.json'}.issubset(seen):
                raise ValueError('Player entry point missing.')
            if build.system=='Windows' and seen!=WINDOWS_APP_FILES:
                raise ValueError('Incomplete Windows app package.')
            # This is the installation's trusted list of game data hashes.
            (stage/'content.json').write_bytes(((resources or root)/'content.json').read_bytes())
            if dest.is_symlink():
                raise ValueError('Unexpected version link.')
            if dest.exists():
                # Reject unexpected files (including Python modules) on reactivation.
                if dest.resolve()!=dest.absolute():
                    raise ValueError('Unexpected version directory.')
                expected=seen|{'content.json'}
                for path in dest.rglob('*'):
                    if path.resolve()!=path.absolute():
                        raise ValueError('Unexpected link in installed version.')
                    if not path.is_file():
                        continue
                    relative=path.relative_to(dest).as_posix()
                    if relative not in expected or path.read_bytes()!=(stage/relative).read_bytes():
                        raise ValueError('Installed app files changed.')
                    expected.remove(relative)
                if expected:
                    raise ValueError('Installed app is incomplete.')
            else:
                stage.rename(dest)
    return dest


class DesktopPlayer:
    """Supervise one packaged Tk process. No launcher shell or player credentials."""
    def __init__(self, root, env, packages, timeout=30):
        self.root = root.resolve()
        self.env = env
        self.packages = packages
        self.timeout = timeout
        self.process = None
        self.ready = None
        self.history = []
        self.events = queue.Queue()
        self.arguments = []
        self.baseline = None

    def prepare(self,build):
        return prepare(self.root,self.packages/build.digest,build)

    def start(self, build):
        if self.process is not None and self.process.poll() is None:
            raise RuntimeError('The player is already running.')
        if build.component!='app' or not re.fullmatch('[a-f0-9]{64}', build.digest):
            raise ValueError('Invalid app identity.')
        folder = self.root if build == self.baseline else self.prepare(build)
        token = secrets.token_hex(16)
        p = self.spawn(folder,token)
        self.token = token
        self.arguments = []
        self.process = p
        self.ready = None
        event = dict(pid=p.pid, version=build.digest, ready=False)
        self.history.append(event)
        incoming = queue.Queue(maxsize=1)
        def listen():
            with p.stdout:
                for line in iter(p.stdout.readline,b''):
                    try:
                        message = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(message,dict) and message.get('request')==token:
                        self.events.put((p,message))
                    if (isinstance(message,dict) and message.get('ready')==token
                            and message.get('pid')==p.pid and message.get('version')==build.digest
                            and type(message.get('window')) is int and not incoming.full()):
                        incoming.put_nowait(message)
                self.events.put((p,None))
                if not incoming.full():
                    incoming.put_nowait(None)
        threading.Thread(target=listen,daemon=True).start()
        try:
            message = incoming.get(timeout=self.timeout)
            event['timeout'] = False
        except queue.Empty:
            message = None
            event['timeout'] = True
        if message and p.poll() is None:
            self.ready = message
            event.update(ready=True,title=message['title'])
            return True
        if p.poll() is None:
            try:
                p.wait(timeout=1)
            except subprocess.TimeoutExpired:
                p.terminate()
        event['exit'] = p.wait(timeout=5)
        return False

    def update(self, state, digest, *, requested):
        def trial(build):
            # A damaged cache or app directory must not close the working player.
            try:
                self.prepare(build)
            except (ValueError, OSError, zipfile.BadZipFile):
                return False
            try:
                self.close()
            except RuntimeError:
                return False
            try:
                return self.start(build)
            except (ValueError, OSError, zipfile.BadZipFile):
                return False
        selected = state.activate(digest,requested=requested,start_and_check=trial)
        if (selected.digest != digest and (self.process is None or self.process.poll() is not None)
                and not self.start(selected)):
            raise RuntimeError('Could not reopen the previous version.')
        return selected


class WindowsPlayer(DesktopPlayer):
    def spawn(self,folder,token):
        python = self.root/'python'
        env = dict(self.env, HEROES_STARTUP_TOKEN=token,
                   TCL_LIBRARY=str(python/'tcl/tcl8.6'),TK_LIBRARY=str(python/'tcl/tk8.6'))
        return subprocess.Popen([str(python/'python.exe'),'-E','-s','-S','-B',
                              str(folder/'platform_app/windows_player.py'),'--hosted',*self.arguments],
                             env=env,cwd=folder,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                             creationflags=subprocess.CREATE_NO_WINDOW)

    def close(self):
        """Ask only the mapped window owned by this child to close normally."""
        import ctypes as ct
        from ctypes import wintypes as wt
        p = self.process
        if p is None or p.poll() is not None:
            return
        if not self.ready:
            raise RuntimeError('The player has not finished starting.')
        user = ct.WinDLL('user32',use_last_error=True)
        user.GetAncestor.argtypes = [wt.HWND,wt.UINT]
        user.GetAncestor.restype = wt.HWND
        user.GetWindowThreadProcessId.argtypes = [wt.HWND,ct.POINTER(wt.DWORD)]
        user.PostMessageW.argtypes = [wt.HWND,wt.UINT,wt.WPARAM,wt.LPARAM]
        hwnd = user.GetAncestor(self.ready['window'],2)
        owner = wt.DWORD()
        if hwnd:
            user.GetWindowThreadProcessId(hwnd,ct.byref(owner))
        if owner.value!=p.pid or not user.PostMessageW(hwnd,0x0010,0,0):
            raise RuntimeError('Unable to close the running player safely.')
        try:
            status = p.wait(timeout=10)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError('Finish your current action before updating.') from exc
        self.history[-1]['exit'] = status
        if status:
            raise RuntimeError('The player stopped unexpectedly.')

