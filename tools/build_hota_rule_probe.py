"""Build an isolated diagnostic VCMI library that prints raw HotA rule data.

This does not modify the regular VCMI library or implement the rules.
"""
import os,subprocess,shutil,uuid
from pathlib import Path
root=Path(__file__).resolve().parents[1]
build=root/'upstream/vcmi/out/build/windows-mingw-release'
source=root/'upstream/vcmi/lib/mapping/MapFormatH3M.cpp'
generated=source.with_name('MapFormatH3MRuleProbe.cpp')
if generated.exists():raise SystemExit('Refusing to overwrite diagnostic source')
text=source.read_text(encoding='utf8')
text=text.replace('#include "../entities/artifact/CArtHandler.h"',
                  '#include "../entities/artifact/CArtHandler.h"\n#include "../entities/faction/CTownHandler.h"',1)
old='''\t\tfor (int i = 0; i < combinedArtifactsBytes; ++i)
\t\t{
\t\t\tuint8_t mask = reader->readUInt8();
\t\t\tif (mask != 0)
\t\t\t\tlogGlobal->warn("Map '%s': Option to ban specific combined artifacts is not implemented!", mapName);
\t\t}
'''
new='''\t\tstd::vector<ArtifactID> combinations;
\t\tconst auto & mapping = LIBRARY->mapFormat->getMapping(mapHeader->version);
\t\tfor(int i=0;i<features.artifactsCount;++i)
\t\t{
\t\t\tconst auto id=mapping.remap(ArtifactID(i));
\t\t\tif(id.getNum()>=0 && static_cast<size_t>(id.getNum())<LIBRARY->arth->objects.size() && LIBRARY->arth->objects[id.getNum()] && LIBRARY->arth->objects[id.getNum()]->isCombined())
\t\t\t\tcombinations.push_back(id);
\t\t}
\t\tstd::cout << "HA_COMBO_COUNT " << combinedArtifactsCount << " " << combinations.size() << std::endl;
\t\tfor (int i = 0; i < combinedArtifactsBytes; ++i)
\t\t{
\t\t\tuint8_t mask = reader->readUInt8();
\t\t\tif(mask != 0) logGlobal->warn("Map '%s': Option to ban specific combined artifacts is not implemented!", mapName);
\t\t\tfor(int bit=0;bit<8;++bit) if(mask & (1 << bit))
\t\t\t{
\t\t\t\tconst auto index=static_cast<size_t>(i*8+bit);
\t\t\t\tstd::cout << "HA_COMBO_BIT " << index << " " << (index<combinations.size()?combinations[index].getNum():-1) << std::endl;
\t\t\t}
\t\t}
'''
if old not in text:raise SystemExit('Unexpected HotA combination block')
text=text.replace(old,new,1)
old='''\t\t\tif (hotaSpecialA != 0 || hotaSpecialB != 0 || hotaAmount != 44)
\t\t\t\tlogGlobal->warn("Map '%s': Town at %s: Constructing town-specific special buildings in event is not implemented!", mapName, position.toString());
'''
new=old+'''\t\t\tif (hotaSpecialA != 0 || hotaSpecialB != 0 || hotaAmount != 44)
\t\t\t\tstd::cout << "HA_TOWN_BITS " << position.x << " " << position.y << " " << position.z << " " << object->subID << " " << hotaAmount << " " << static_cast<uint32_t>(hotaSpecialA) << " " << static_cast<uint16_t>(hotaSpecialB) << std::endl;
\t\t\tconst uint64_t flags=static_cast<uint32_t>(hotaSpecialA) | (static_cast<uint64_t>(static_cast<uint16_t>(hotaSpecialB)) << 32);
\t\t\tif(flags)
\t\t\t{
\t\t\t\tunsigned int players=0;
\t\t\t\tfor(const auto & color : event.players)if(color.getNum()>=0 && color.getNum()<8)players |= 1u << color.getNum();
\t\t\t\tstd::cout << "HA_TOWN_EVENT " << position.x << " " << position.y << " " << position.z << " " << eventID << " " << event.firstOccurrence << " " << event.nextOccurrence << " " << int(event.humanAffected) << " " << int(event.computerAffected) << " " << object->getOwner().getNum() << " " << players << std::endl;
\t\t\t}
\t\t\tif(flags && (hotaAmount<0 || hotaAmount>48))
\t\t\t\tstd::cout << "HA_TOWN_UNSUPPORTED " << position.x << " " << position.y << " " << position.z << " " << eventID << std::endl;
\t\t\tconst auto & mapping=LIBRARY->mapFormat->getMapping(mapHeader->version);
\t\t\tfor(int i=0;i<std::min(hotaAmount,48);++i)
\t\t\t{
\t\t\t\tif(!(flags & (uint64_t(1)<<i)))continue;
\t\t\t\tconst auto townFaction=mapping.remap(FactionID(i/4));
\t\t\t\tif(faction && *faction!=townFaction)continue;
\t\t\t\tif(townFaction.getNum()<0 || static_cast<size_t>(townFaction.getNum())>=LIBRARY->townh->objects.size() || !LIBRARY->townh->objects[townFaction.getNum()] || !LIBRARY->townh->objects[townFaction.getNum()]->town)continue;
\t\t\t\tconst auto building=mapping.remapBuilding(townFaction,BuildingID(18+i%4));
\t\t\t\tif(building==BuildingID::NONE)continue;
\t\t\t\tstd::cout << "HA_TOWN_RULE " << position.x << " " << position.y << " " << position.z << " " << eventID << " " << townFaction.getNum() << " " << building.getNum() << std::endl;
\t\t\t}
'''
if old not in text:raise SystemExit('Unexpected town event block')
text=text.replace(old,new,1)
out=root/'local'/('hota-rule-probe-'+uuid.uuid4().hex[:10])
out.mkdir(parents=True)
generated.write_text(text,encoding='utf8')
try:
 os.chdir(build)
 os.environ['PATH']=r'C:\msys64\ucrt64\bin;C:\msys64\usr\bin;'+os.environ['PATH']
 commands=subprocess.check_output(['ninja','-t','commands','bin/VCMI_lib.dll'],text=True).splitlines()
 compile_command,=[c for c in commands if c.endswith('/lib/mapping/MapFormatH3M.cpp')]
 old_obj=compile_command.split(' -o ')[1].split()[0]
 custom_obj=(out/'RuleProbeH3M.obj').as_posix()
 compile_command=compile_command.replace(old_obj,custom_obj).replace(source.as_posix(),generated.as_posix())
 subprocess.run(compile_command,check=True)
 lines=(build/'build.ninja').read_text(encoding='utf8').splitlines()
 n=next(i for i,l in enumerate(lines) if l.startswith('build bin/VCMI_lib.dll bin/libVCMI_lib.dll.a:'))
 objtext=lines[n].split('CXX_SHARED_LIBRARY_LINKER__vcmi_Release ',1)[1].split(' |',1)[0]
 objects=objtext.split()
 original='lib/CMakeFiles/vcmi.dir/mapping/MapFormatH3M.cpp.obj'
 assert objects.count(original)==1
 objects[objects.index(original)]=custom_obj
 libs=next(l.split(' = ',1)[1] for l in lines[n+1:n+10] if l.strip().startswith('LINK_LIBRARIES = '))
 response=out/'rule-link.rsp'
 response.write_text(' '.join(objects)+' '+libs,encoding='utf8')
 cmd=[r'C:\msys64\ucrt64\bin\g++.exe','-shared','-o',str(out/'VCMI_lib.dll'),
      '-Wl,--out-implib,'+str(out/'rule-import.a'),'-Wl,--major-image-version,0,--minor-image-version,0','@'+str(response)]
 subprocess.run(cmd,check=True)
 bindir=build/'bin'
 raw=(bindir/'HeroesModMapProbe.exe').read_bytes()
 original=b'VCMI_lib.dll\x00';alternate=b'VCMI_rul.dll\x00'
 if len(original)!=len(alternate) or raw.count(original)!=1:
  raise ValueError('Unexpected native checker import table')
 shutil.copyfile(out/'VCMI_lib.dll',bindir/'VCMI_rul.dll')
 (bindir/'HeroesModRuleProbe.exe').write_bytes(raw.replace(original,alternate))
 print('Isolated diagnostic runtime:',out,flush=True)
finally:
 generated.unlink()
