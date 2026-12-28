"""Shared local update policy. No network, installation or executable loading.

The bootstrap supplies its own verified package inventory at every startup.
Never trust an executable path from the state file or match metadata.
"""
from contextlib import contextmanager
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import tempfile


@contextmanager
def exclusive(path):
    with path.open('a+b') as stream:
        stream.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ValueError('Another action is in progress. Please try again shortly.') from None
        yield


def activity_lock(home):
    """Prevent activation while a hosted turn, retry or game import is active."""
    folder = Path(home)/'Updates'
    folder.mkdir(parents=True, exist_ok=True)
    return exclusive(folder/'activation.lock')


@dataclass(frozen=True)
class Target:
    system: str
    cpu: str
    os_version: tuple


@dataclass(frozen=True)
class Build:
    digest: str
    component: str
    system: str
    cpu: str
    minimum: tuple
    sequence: int
    engine_id: str = ''

    def supports(self, target):
        return (self.system == target.system and self.cpu == target.cpu
                and (self.minimum + (0,0,0))[:3] <= (target.os_version + (0,0,0))[:3])


def engine_for(rules, installed, target):
    identity, sep, rest = rules.partition(':')
    if not sep or not re.fullmatch(r'[0-9a-f]{64}', rest.split('|', 1)[0]):
        raise ValueError('This match has invalid game settings.')
    # The engine ID identifies the compatible rules, not the map or lobby version.
    return max((b for b in installed if b.component == 'engine'
                and b.engine_id == identity and b.supports(target)),
               key=lambda b: b.sequence, default=None)


class AppState:
    """One atomic record for active and trial app versions, outside player data."""
    def __init__(self, home, target, baseline, verified):
        self.folder = Path(home)/'Updates'
        self.folder.mkdir(exist_ok=True, parents=True)
        self.path = self.folder/'app-state.json'
        self.apps = {b.digest: b for b in verified if b.component == 'app'
                     and b.supports(target) and re.fullmatch('[0-9a-f]{64}', b.digest)}
        if baseline not in self.apps:
            raise ValueError('The installed app needs repair.')
        self.baseline = baseline

    def _read(self):
        initial = dict(active=self.baseline, trial=None, failed=None)
        try:
            state = json.loads(self.path.read_bytes())
        except (FileNotFoundError, ValueError):
            return initial
        if (not isinstance(state, dict) or state.keys() != initial.keys()
                or not all(v is None or isinstance(v, str) for v in state.values())
                or state['active'] not in self.apps):
            return initial
        return state

    def _write(self, state):
        with tempfile.NamedTemporaryFile(dir=self.folder, delete=False) as stream:
            tmp = Path(stream.name)
            stream.write(json.dumps(state).encode())
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.replace(tmp, self.path)
        finally:
            tmp.unlink(missing_ok=True)

    def startup(self):
        # The bootstrap holds this lock throughout a trial. If we can acquire it
        # and a trial remains, its previous supervisor died before confirming.
        with exclusive(self.folder/'activation.lock'):
            state = self._read()
            if state['trial'] is not None:
                state.update(failed=state['trial'], trial=None)
                self._write(state)
            return self.apps[state['active']]

    def recover_baseline(self, failed):
        """Persist a cold-start fallback only if another launcher hasn't switched apps."""
        with exclusive(self.folder/'activation.lock'):
            saved = json.loads(self.path.read_bytes())
            if saved.get('active') == failed and saved.get('trial') is None:
                self._write(dict(active=self.baseline,trial=None,failed=failed))

    def activate(self, digest, *, requested, start_and_check):
        """Caller must supply a bounded local readiness check independent of network."""
        if not requested:
            raise ValueError('Choose Update to install this version.')
        with exclusive(self.folder/'activation.lock'):
            state = self._read()
            previous = self.apps[state['active']]
            candidate = self.apps.get(digest)
            if state['trial'] is not None or not candidate or candidate.sequence <= previous.sequence:
                raise ValueError('This update cannot be installed.')
            state['trial'] = digest
            self._write(state)
            try:
                ready = start_and_check(candidate) is True
            except (OSError, TimeoutError):
                ready = False
            state.update(active=digest if ready else previous.digest,
                         failed=None if ready else digest, trial=None)
            self._write(state)
            return self.apps[state['active']]
