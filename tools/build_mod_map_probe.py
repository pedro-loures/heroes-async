"""Build the local native map-header diagnostic against the pinned engine."""
import os, subprocess
from pathlib import Path
root=Path(__file__).resolve().parents[1]
build=root/'upstream/vcmi/out/build/windows-mingw-release'
os.chdir(build)
os.environ['PATH']=r'C:\msys64\ucrt64\bin;C:\msys64\usr\bin;'+os.environ['PATH']
commands=subprocess.check_output(['ninja','-t','commands','vcmiclient'],text=True).splitlines()
command,=[c for c in commands if c.endswith('clientapp/EntryPoint.cpp')]
subprocess.run(command.split(' -MD ')[0]+' '+(root/'tools/mod_map_probe.cpp').as_posix()+' -o bin/HeroesModMapProbe.exe -Lbin -lVCMI_lib C:/msys64/ucrt64/lib/libboost_filesystem-mt.a',check=True)
print('Built native mod map header diagnostic')
