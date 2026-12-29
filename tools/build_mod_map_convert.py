"""Build local map conversion test utility against the pinned engine."""
import os,subprocess
from pathlib import Path
root=Path(__file__).resolve().parents[1]
build=root/'upstream/vcmi/out/build/windows-mingw-release'
os.chdir(build)
os.environ['PATH']=r'C:\msys64\ucrt64\bin;C:\msys64\usr\bin;'+os.environ['PATH']
cmd,=[c for c in subprocess.check_output(['ninja','-t','commands','vcmiclient'],text=True).splitlines() if c.endswith('clientapp/EntryPoint.cpp')]
subprocess.run(cmd.split(' -MD ')[0]+' '+(root/'tools/mod_map_convert.cpp').as_posix()+' -o bin/HeroesModMapConvert.exe -Lbin -lVCMI_lib C:/msys64/ucrt64/lib/libboost_filesystem-mt.a',check=True)
print('Built native VMAP test converter')
