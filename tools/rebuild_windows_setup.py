"""Recompile Windows Setup using the verified player resource from this release."""
import argparse
import hashlib
import json
import mmap
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import zipfile

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
SETUP = 'Heroes-Async-Online-Setup.exe'
PLAYER_SIZE = 157466685
SOURCES = ('CloudFolder.cs', 'CloudZip.cs', 'GameSource.cs', 'LocalLogs.cs',
           'HotASetup.cs', 'WindowsSetup.cs')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unpack_resource(setup, player):
    expected = json.loads((ROOT / 'release' / 'sha256.json').read_bytes())[SETUP]
    with setup.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        require(hashlib.sha256(data).hexdigest() == expected, 'Wrong Setup for this source tree')
        # A managed resource has a little-endian byte count before its first byte.
        marker = struct.pack('<I', PLAYER_SIZE) + b'PK\x03\x04'
        pos = data.find(marker)
        require(pos >= 0 and data.find(marker, pos + 1) < 0, 'Missing or ambiguous player resource')
        start = pos + 4
        require(start + PLAYER_SIZE <= len(data), 'Truncated player resource')
        with player.open('xb') as out:
            for i in range(start, start + PLAYER_SIZE, 1024 * 1024):
                out.write(data[i:min(start + PLAYER_SIZE, i + 1024 * 1024)])


def build(args):
    compiler = Path(os.environ['SystemRoot']) / 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    require(compiler.is_file(), 'The Windows .NET Framework x64 C# compiler is required')
    config = ROOT / 'build' / 'Build.cs'
    hashes = re.findall(rb'const string Hash="([A-F0-9]{64})"', config.read_bytes())
    require(len(hashes) == 1, 'Expected one player hash in build/Build.cs')
    expected = hashes[0].decode().lower()
    args.output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(dir=args.output) as temp:
        work = Path(temp).resolve()
        player = work / 'player.zip'
        if args.setup:
            unpack_resource(args.setup, player)
        else:
            shutil.copyfile(args.player, player)
        require(digest(player) == expected, 'Player does not match build/Build.cs')
        with zipfile.ZipFile(player) as archive:
            require(archive.testzip() is None, 'Damaged player ZIP')
        print('Verified player', expected)
        shutil.copyfile(config, work / 'Build.cs')

        def compile_gui(name, *options):
            subprocess.run([compiler, '/nologo', '/platform:x64', '/target:winexe',
                            '/codepage:65001', '/optimize+', '/out:' + name,
                            '/define:HOSTED', *options], cwd=work, check=True)

        compile_gui(SETUP, '/r:System.IO.Compression.dll', '/r:System.IO.Compression.FileSystem.dll',
                    '/r:System.Net.Http.dll', '/r:System.Web.dll', '/resource:player.zip,player.zip',
                    'Build.cs', TOOLS / 'WindowsRuntime.cs',
                    '/resource:' + str(TOOLS / 'windows-terms.txt') + ',windows-terms.txt',
                    '/resource:' + str(TOOLS / 'cloud_folder.py') + ',cloud_folder.py',
                    *(TOOLS / name for name in SOURCES))
        with (work / SETUP).open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as exe:
            for name, path in [('player.zip', player), ('windows-terms.txt', TOOLS / 'windows-terms.txt'),
                               ('cloud_folder.py', TOOLS / 'cloud_folder.py')]:
                raw = path.read_bytes()
                pos = exe.find(raw)
                require(pos >= 0 and exe.find(raw, pos + 1) < 0, 'Resource mismatch: ' + name)
                del raw
        outputs = [SETUP]
        if args.launchers:
            compile_gui('Heroes Async.exe', TOOLS / 'WindowsLauncher.cs', TOOLS / 'LocalLogs.cs')
            compile_gui('HeroesAsyncMods.exe', '/define:MODS_APP', TOOLS / 'HotASetup.cs')
            outputs.extend(['Heroes Async.exe', 'HeroesAsyncMods.exe'])
        for name in outputs:
            print(digest(work / name), name)
            (work / name).rename(args.output / name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--setup', type=Path, help='Matching release installer, read as data only')
    inputs.add_argument('--player', type=Path, help='Exact player.zip for this source tree')
    parser.add_argument('--output', type=Path, required=True, help='New output directory')
    parser.add_argument('--launchers', action='store_true', help='Also compile the two standalone launchers')
    try:
        build(parser.parse_args())
    except (OSError, KeyError, ValueError, zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
        parser.exit(1, 'Setup build failed: ' + str(exc) + '\n')
