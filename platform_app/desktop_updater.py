"""Stable desktop update loop shared by both launchers."""
import json
import release_channel
from update_state import AppState


def supervise(player, channel, baseline):
    home, target = channel.home, channel.target
    player.baseline = baseline
    state = AppState(home,target,baseline.digest,[baseline])
    notice = ''
    saved = {}
    try:
        saved = json.loads(state.path.read_bytes())
        if saved.get('trial'):
            notice = 'restored'
        if saved['active']!=baseline.digest:
            build = channel.restore(saved['active'])
            if build.sequence > baseline.sequence:
                state.apps[build.digest] = build
    except FileNotFoundError:
        if state.path.exists():
            notice = 'restored'
    except Exception:
        notice = 'restored'
    active = state.startup()
    if (active==baseline and isinstance(saved,dict) and isinstance(saved.get('active'),str)
            and saved['active']!=baseline.digest):
        state.recover_baseline(saved['active'])
    try:
        started = player.start(active)
    except Exception:
        if active==baseline:
            raise
        started = False
    if not started:
        if active==baseline:
            return 1
        state.recover_baseline(active.digest)
        if not player.start(baseline):
            return 1
        notice = 'restored'
        active = baseline
        state = AppState(home,target,baseline.digest,[baseline])

    while True:
        proc,msg = player.events.get()
        if proc is not player.process:
            continue
        if msg is None:
            return proc.wait()
        reply = dict(status='failed')
        try:
            if msg.get('action')=='check':
                if notice:
                    reply = dict(status=notice)
                    notice = ''
                elif not release_channel.PUBLIC_KEY:
                    reply = dict(status='disabled')
                else:
                    digest = channel.check(active)
                    reply = dict(status='available' if digest else 'current',digest=digest)
            elif msg.get('action')=='install':
                build = channel.download(msg['digest'])
                if proc.poll() is not None:
                    return proc.wait()
                state.apps[build.digest] = build
                selected = player.update(state,build.digest,requested=True)
                if proc is not player.process:
                    active = selected
                    notice = 'updated' if active==build else 'restored'
                    continue
        except Exception:
            # The player can retry without exposing URLs, paths or credentials.
            pass
        try:
            proc.stdin.write(json.dumps(reply).encode()+b'\n')
            proc.stdin.flush()
        except OSError:
            pass
