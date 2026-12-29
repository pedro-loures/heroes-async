"""Use the pinned Windows build flags to link a separate native lobby client."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT/'upstream/vcmi/out/build/windows-mingw-release'
SOURCES = ('clientapp/EntryPoint.cpp','client/lobby/CLobbyScreen.cpp','client/lobby/OptionsTab.cpp',
           'client/eventsSDL/InputSourceMouse.cpp','client/lobby/CSelectionBase.cpp','client/CServerHandler.cpp',
           'server/CVCMIServer.cpp','server/CGameHandler.cpp','server/processors/HeroPoolProcessor.cpp','server/processors/NewTurnProcessor.cpp','client/CPlayerInterface.cpp',
           'client/lobby/SelectionTab.cpp')


def main():
    os.chdir(BUILD)
    os.environ['PATH'] = r'C:\msys64\ucrt64\bin;C:\msys64\usr\bin;'+os.environ['PATH']
    commands = subprocess.check_output(['ninja','-t','commands','vcmiclient'],text=True).splitlines()
    link, = [c for c in commands if ' -o bin\\HeroesAsyncDisplay.exe' in c or ' -o bin/HeroesAsyncDisplay.exe' in c]

    def compile_file(source):
        cmd, = [c for c in commands if c.endswith('/'+source)]
        obj = cmd.split(' -o ')[1].split()[0]
        new = 'desktop-picker-'+Path(source).name+'.obj'
        cmd = cmd.replace(obj,new).replace(obj.replace('/','\\'),new)
        subprocess.run(cmd,check=True)
        print('Compiled',source,flush=True)
        return obj,new
    with ThreadPoolExecutor(max_workers=2) as pool:
        entry,*libs = pool.map(compile_file,SOURCES)
    if entry[0] not in link:
        raise ValueError('Unexpected client link command')
    link = link.replace(*entry).replace('HeroesAsyncDisplay','HeroesAsyncPicker')
    subprocess.run(link.replace(' -o bin',' '+' '.join(obj for _,obj in libs)+' -o bin'),check=True)
    print('Linked',BUILD/'bin/HeroesAsyncPicker.exe')


if __name__ == '__main__':
    main()
