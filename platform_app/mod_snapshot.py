"""Immutable VCMI preset snapshots for matching player profiles."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

# Root IDs are also directory names. Submod IDs and their settings stay in the preset.
ROOT_ID = re.compile(r'[a-z0-9][a-z0-9_-]*\Z', re.ASCII)
COMMENTS = re.compile(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/', re.S)


def read_json(path):
    raw = path.read_text(encoding='utf-8-sig')
    return json.loads(COMMENTS.sub(lambda m: m[0] if m[0].startswith('"') else ' ', raw))


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf8')


def tree_digest(folder):
    """Hash names and bytes, reject links and case aliases, stream large files."""
    entries = []
    def inaccessible(error):
        raise error
    for base, dirs, files in os.walk(folder, followlinks=False, onerror=inaccessible):
        root = Path(base)
        for name in dirs + files:
            path = root / name
            if path.is_symlink() or (path.lstat().st_file_attributes & 0x400 if os.name == 'nt' else False):
                raise ValueError('Mod contains a link or reparse point: ' + str(path))
        for name in files:
            path = root / name
            if not path.is_file():
                raise ValueError('Mod contains a non-regular file: ' + str(path))
            rel = path.relative_to(folder).as_posix()
            digest = hashlib.sha256()
            with path.open('rb') as f:
                for block in iter(lambda: f.read(1024 * 1024), b''):
                    digest.update(block)
            entries.append((rel, digest.hexdigest()))
    names = [item[0].casefold() for item in entries]
    if len(names) != len(set(names)):
        raise ValueError('Mod has ambiguous case-insensitive paths')
    return hashlib.sha256(canonical(sorted(entries))).hexdigest()


def identify(profile):
    """Identify active root mods and exact preset settings, without changing the profile."""
    profile = Path(profile)
    cfg = read_json(profile / 'config' / 'modSettings.json')
    preset = cfg['presets'][cfg['activePreset']]
    roots = preset['mods']
    settings = preset.get('settings') or {}
    if not isinstance(roots, list) or not isinstance(settings, dict):
        raise ValueError('Invalid VCMI preset')
    if any(not isinstance(k, str) or not ROOT_ID.fullmatch(k) for k in roots):
        raise ValueError('Invalid VCMI mod identifier')
    if len(roots) != len(set(roots)):
        raise ValueError('Duplicate VCMI mod identifier')
    selected = []
    for key in sorted(set(roots) - {'core', 'vcmi'}):
        folder = profile / 'Mods' / key
        if (folder.is_symlink() or not folder.is_dir() or
                (os.name == 'nt' and folder.lstat().st_file_attributes & 0x400)):
            raise ValueError('Missing mod: ' + key)
        manifest = read_json(folder / 'mod.json')
        version = manifest.get('version')
        if not isinstance(version, str) or not version:
            raise ValueError('Missing mod version: ' + key)
        selected.append({'id': key, 'version': version, 'sha256': tree_digest(folder)})
    # Include explicit settings even for inactive roots: differences must never match silently.
    identity = {'mods': selected, 'settings': settings}
    return {'identity': identity, 'sha256': hashlib.sha256(canonical(identity)).hexdigest()}


def stage(profile, destination, expected):
    """Copy into a new disposable profile and reject changes during the copy."""
    profile, destination = Path(profile), Path(destination)
    before = identify(profile)
    if before != expected:
        raise ValueError('The installed mods do not match this snapshot')
    destination.mkdir(parents=True, exist_ok=False)
    try:
        (destination / 'config').mkdir()
        (destination / 'Mods').mkdir()
        shutil.copyfile(profile / 'config' / 'modSettings.json', destination / 'config' / 'modSettings.json')
        for mod in before['identity']['mods']:
            shutil.copytree(profile / 'Mods' / mod['id'], destination / 'Mods' / mod['id'], symlinks=True)
        if identify(destination) != expected or identify(profile) != expected:
            raise ValueError('Mod content changed while preparing the profile')
    except BaseException:
        shutil.rmtree(destination)
        raise
    return before



def check_conflicts(profile, identity, actual=None):
    """Reject conflicts among explicitly active VCMI roots and submods."""
    roots = [mod['id'] for mod in identity['mods']]
    ids = list(roots)
    for root, choices in identity['settings'].items():
        if root not in roots:
            continue
        if not isinstance(choices, dict) or any(not isinstance(k, str) or type(v) is not bool for k, v in choices.items()):
            raise ValueError('Invalid submod settings')
        ids.extend(root + '.' + name for name, enabled in choices.items() if enabled)
    if actual is not None:
        ids = sorted(set(ids) | set(actual))
    active = set(ids) | {'core', 'vcmi'}
    for key in ids:
        parts = key.split('.')
        if any(not part or part in ('.', '..') or '/' in part or '\\' in part for part in parts):
            raise ValueError('Invalid submod identifier')
        folder = Path(profile) / 'Mods' / parts[0]
        for part in parts[1:]:
            folder = folder / 'Mods' / part
        info = read_json(folder / 'mod.json')
        conflicts = info.get('conflicts') or []
        if not isinstance(conflicts, list) or any(not isinstance(v, str) for v in conflicts):
            raise ValueError('Invalid mod conflicts')
        if {v.lower() for v in conflicts} & active:
            raise ValueError('Selected mods conflict: ' + key)
    return ids


def installed_submods(profile, identity):
    """Enumerate installed submod IDs, including ones missing from an old preset."""
    found=[]
    def walk(parent, prefix):
        directory=parent/'Mods'
        if not directory.is_dir():
            return
        for child in directory.iterdir():
            if not child.is_dir() or not (child/'mod.json').is_file():
                continue
            name=child.name.lower()
            if not name or '.' in name or '/' in name or '\\' in name:
                raise ValueError('Invalid submod identifier')
            key=prefix+'.'+name
            found.append(key)
            walk(child,key)
    for mod in identity['mods']:
        walk(Path(profile)/'Mods'/mod['id'],mod['id'])
    return sorted(found)


def check_resolved_preset(original, resolved, known):
    """Allow only new VCMI-discovered settings, never changed choices or files."""
    before,after=original['identity'],resolved['identity']
    if before['mods']!=after['mods']:
        raise ValueError('VCMI changed the selected mod files during validation')
    known=set(known)
    for root,settings in before['settings'].items():
        if not isinstance(settings,dict) or not isinstance(after['settings'].get(root),dict):
            raise ValueError('VCMI changed the selected mod preset during validation')
        if any(after['settings'][root].get(key)!=value for key,value in settings.items()):
            raise ValueError('VCMI changed the selected mod preset during validation')
    for root,settings in after['settings'].items():
        if not isinstance(settings,dict):
            raise ValueError('VCMI changed the selected mod preset during validation')
        prior=before['settings'].get(root,{})
        if any(type(value) is not bool or (key not in prior and root+'.'+key not in known)
               for key,value in settings.items()):
            raise ValueError('VCMI changed the selected mod preset during validation')


def validate_with_vcmi(profile, manager, *, temp_root=None, return_active=False):
    """Ask the pinned launcher to resolve a disposable copy of the selected preset."""
    profile, manager = Path(profile), Path(manager).resolve(strict=True)
    if b'HA-mod-verify-v2' not in manager.read_bytes():
        raise ValueError('Install an updated Heroes Async mod verifier')
    expected = identify(profile)
    with tempfile.TemporaryDirectory(dir=temp_root, prefix='vcmi-mod-check-') as tmp:
        target = Path(tmp) / 'profile'
        stage(profile, target, expected)
        ids = check_conflicts(target, expected['identity'])
        known=installed_submods(target,expected['identity'])
        optional=sorted((set(known)|{root+'.'+name for root, options in expected['identity']['settings'].items()
                                    if root in ids for name, active in options.items() if not active})-set(ids))
        env = {k: v for k, v in os.environ.items() if not k.startswith(('HEROES_', 'HA_'))}
        env['LOCALAPPDATA'] = tmp
        result = subprocess.run([str(manager), '--verify-profile', str(target.resolve()), *ids, *['?'+name for name in optional]],
                                cwd=manager.parent, env=env, timeout=90,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if result.returncode != 0:
            raise ValueError('VCMI could not enable the selected mods and dependencies')
        report=(target/'resolved-mods.txt').read_text(encoding='utf8').splitlines()
        if not set(ids).issubset(report) or not set(report).issubset(set(ids)|set(optional)):
            raise ValueError('VCMI returned an invalid mod resolution')
        check_conflicts(target, expected['identity'], actual=report)
        check_resolved_preset(expected,identify(target),known)
        return (expected,report) if return_active else expected


def prepare_turn(profile, folder, expected_digest, manager):
    """Development bridge: validate and stage a matching set in a fresh turn folder."""
    if not isinstance(expected_digest, str) or not re.fullmatch(r'[0-9a-f]{64}', expected_digest):
        raise ValueError('Invalid match mod identity')
    profile, folder = Path(profile), Path(folder)
    if not folder.is_dir() or (folder/'Mods').exists() or (folder/'config/modSettings.json').exists():
        raise ValueError('The turn profile is not empty')
    # Keep deeply nested expansion paths outside the per-turn directory on Windows.
    validated = validate_with_vcmi(profile, manager)
    if validated['sha256'] != expected_digest:
        raise ValueError('Install the same mod versions as the host before playing')
    staged = folder/'mod-stage'
    stage(profile, staged, validated)
    try:
        (folder/'config').mkdir(exist_ok=True)
        (staged/'Mods').rename(folder/'Mods')
        (staged/'config/modSettings.json').rename(folder/'config/modSettings.json')
        (staged/'config').rmdir()
        staged.rmdir()
        if identify(folder) != validated:
            raise ValueError('Turn mod contents changed during preparation')
    except BaseException:
        # Caller owns the new turn folder and may retain it for diagnostics.
        raise
    return validated


def available_profiles():
    """Discover the separate profiles used by the Windows VCMI launch options."""
    import engine
    if engine.MAC:
        return []
    local = Path(os.environ.get('LOCALAPPDATA', Path.home()))
    original = Path(os.environ.get('HEROES_VCMI_BASE',local))
    profiles = [local/'HeroesAsync/ModManager/vcmi-1.7.5',
                original/'HeroesAsync/StandaloneVCMI/vcmi-1.7.5',
                original/'HeroesAsync/ModManager/vcmi-1.7.5',
                original/'vcmi',
                local/'HeroesAsync/StandaloneVCMI',
                local/'HeroesAsync/StandaloneVCMI/vcmi-1.7.5']
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders') as key:
            documents = Path(winreg.QueryValueEx(key, 'Personal')[0])
        profiles.append(documents/'My Games/vcmi')
    except (OSError, ImportError, TypeError):
        pass
    return [p for p in profiles if (p/'config/modSettings.json').is_file()]


def prepare_match(folder, expected_digest):
    import engine
    if engine.MAC:
        raise ValueError('Modded matches are not available on this Mac build yet')
    runtime = engine.selected_runtime()
    manager = runtime/'HeroesAsyncVCMI.exe'
    if engine.PORTABLE:
        manifest = json.loads((runtime.parent/'runtime.json').read_text())
        if hashlib.sha256(manager.read_bytes()).hexdigest() != manifest.get('runtime/HeroesAsyncVCMI.exe'):
            raise ValueError('The mod verifier is damaged. Reinstall Heroes Async.')
    import hota
    if expected_digest==hota.CATALOG['modSet']:
        profile=hota.profile()
        if not profile:raise ValueError('Open Options → Mods and install Horn of the Abyss 1.8.005 before playing.')
        return prepare_turn(profile,folder,expected_digest,manager)
    for profile in available_profiles():
        try:
            current = identify(profile)
        except (OSError, KeyError, ValueError, TypeError):
            continue
        if current['sha256'] == expected_digest:
            return prepare_turn(profile, folder, expected_digest, manager)
    raise ValueError('Install and enable the same mod versions as the host before playing')
