"""Relink only the Windows VCMI launcher entry point. Keep the upstream launcher intact."""
import mod_registry
import os,subprocess,sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
VCMI=ROOT/'upstream/vcmi'
BUILD=VCMI/'out/build/windows-mingw-release'
def build():
    registry=mod_registry.native_code()
    os.chdir(BUILD)
    os.environ['PATH']=r'C:\msys64\ucrt64\bin;C:\msys64\usr\bin;'+os.environ['PATH']
    commands=subprocess.check_output(['ninja','-t','commands','vcmilauncher'],text=True).splitlines()
    original=VCMI/'launcher/main.cpp'
    entry,=[c for c in commands if c.endswith('/launcher/main.cpp')]
    src=original.read_text(encoding='utf8')
    assert src.count('launcher::prepare();')==1
    code=src[:src.index('// Conan workaround')]+(ROOT/'tools/native_mods.inc').read_text(encoding='utf8')+src[src.index('void startGame('):]
    code=code.replace('// GENERATED_VERIFIED_MODS',registry)
    Path('heroes-mods.cpp').write_text(code,encoding='utf8')
    obj=entry.split(' -o ')[1].split()[0]
    new='heroes-mods.cpp.obj'
    def compile_unit(command,source,out,filename):
        old=command.split(' -o ')[1].split()[0]
        cmd=command.replace(old,out).replace(old.replace('/','\\'),out).replace(source.as_posix(),filename)
        subprocess.run(cmd,check=True)
        return old
    compile_unit(entry,original,new,'heroes-mods.cpp')
    ninja=Path('build.ninja').read_text(encoding='utf8')
    block=ninja[ninja.index('build bin/VCMI_launcher.exe:'):].split('\n\n')[0].splitlines()
    inputs=block[0].split('_Release ',1)[1].split(' |')[0]
    assert obj in inputs
    settings=dict(line.strip().split(' = ',1) for line in block[1:] if ' = ' in line)
    rsp=inputs.replace(obj,new)+' '+settings.get('LINK_PATH','')+' '+settings['LINK_LIBRARIES']
    Path('heroes-mods.rsp').write_text(rsp.replace('$:',':').replace('$ ',' '),encoding='utf8')
    subprocess.run(['g++',*settings['FLAGS'].split(),*settings['LINK_FLAGS'].split(),'@heroes-mods.rsp','-o','bin/HeroesAsyncVCMI.exe'],check=True)
    print('Linked native VCMI manager')

if __name__=='__main__':build()
