"""Link an isolated Windows client using the configured release commands and existing libraries."""
from pathlib import Path
import os,subprocess
root=Path(__file__).resolve().parents[1]/'upstream/vcmi/out/build/windows-mingw-release'
os.chdir(root)
os.environ['PATH']=r'C:\msys64\ucrt64\bin;C:\msys64\usr\bin;'+os.environ['PATH']
commands=subprocess.check_output(['ninja','-t','commands','vcmiclient'],text=True).splitlines()
link,=[c for c in commands if ' -o bin\\HeroesAsyncDisplay.exe' in c or ' -o bin/HeroesAsyncDisplay.exe' in c]
objects=[]
for source in ('/server/CVCMIServer.cpp','/client/CServerHandler.cpp'):
    command,=[c for c in commands if c.endswith(source)]
    obj=command.split(' -o ')[1].split()[0]
    name='roster-'+Path(source).name+'.obj'
    subprocess.run(command.replace(obj,name),check=True)
    objects.append(name)
subprocess.run(link.replace('HeroesAsyncDisplay','HeroesAsyncRoster').replace(' -o bin',' '+' '.join(objects)+' -o bin'),check=True)
