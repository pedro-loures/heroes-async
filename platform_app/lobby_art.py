"""Read only the local menu resources requested by the lobby."""
from functools import lru_cache
import struct
import zlib


def backdrop(path, name):
    # Heroes III's 24-bit PCX stores uncompressed top-down BGR rows.
    with path.open('rb') as f:
        return menu_resource(f,name)


def menu_resource(f,name='gamselbk.pcx'):
    header=f.read(92)
    count=struct.unpack_from('<I',header,8)[0]
    if header[:3]!=b'LOD' or not 0<count<=50000:return
    for key,offset,size,_,packed in struct.iter_unpack('<16s4I',f.read(count*32)):
        if key.split(bytes(1))[0].lower()!=name.encode('ascii'):continue
        if size!=1440012 or packed>1500000 or offset>256*1024*1024:return
        f.seek(offset)
        raw=f.read(packed or size)
        if packed:
            decoder=zlib.decompressobj()
            raw=decoder.decompress(raw,size+1)
            if not decoder.eof:return
        if len(raw)!=size or struct.unpack_from('<III',raw)!=(1440000,800,600):return
        return struct.pack('<2sIII IiiHH6I',b'BM',1440054,0,54,40,800,-600,1,24,0,1440000,0,0,0,0)+raw[12:]


BITMAPS={
    'frame':('HD_GSelP.bmp',763,585),
    'blue':('DlgBluBk.bmp',256,256),
    'navy':('DlgDBlBk.bmp',256,256),
    'gold':('GldBtn.bmp',422,48),
    'leather':('advmap_fill.bmp',256,256),
}


@lru_cache(maxsize=1)
def resources(base):
    images={}
    try:
        from pathlib import Path
        game=Path((base/'local/game-path.txt').read_text(encoding='utf-8-sig').strip())
        for key,(file,w,h) in BITMAPS.items():
            path=game/'_HD3_Data'/'Common'/file
            if not 54<=path.stat().st_size<=2000000:continue
            data=path.read_bytes()
            if data[:2]==b'BM' and struct.unpack_from('<II',data,18)==(w,h):
                images['/art/'+key+'.bmp']=data
        menu=backdrop(game/'Data/HotA.lod','gamselbk.pcx')
        if menu:images['/art/menu.bmp']=menu
    except (OSError,ValueError,struct.error,zlib.error):
        pass
    return images

# The shared desktop player can use the verified classic archives directly.
# These optional overrides are read only during local game import.
def bitmap_ok(data,w,h):
    return (len(data)==1078+((w+3)//4)*4*h and data[:2]==b'BM'
            and struct.unpack_from('<IIiiHHI',data,10)==(1078,40,w,h,1,8,0))


def cache_menu(dest,source=None,archive=None,prefix=''):
    import uuid
    import zipfile
    from pathlib import Path
    cache=dest/'Lobby'
    def read(name,limit,menu=False):
        if archive is not None:
            target=(prefix+name).casefold()
            matches=[f for f in archive.infolist()
                     if f.filename.replace(chr(92),'/').casefold()==target]
            if len(matches)!=1 or matches[0].file_size>limit:return
            stream=archive.open(matches[0])
        else:
            file=Path(source)/name
            if file.is_symlink() or not file.is_file() or file.stat().st_size>limit:return
            if not file.resolve().is_relative_to(Path(source).resolve()):return
            stream=file.open('rb')
        with stream as f:return menu_resource(f) if menu else f.read(limit+1)
    for key in (*BITMAPS,'menu'):
        try:
            if key=='menu':
                data=read('Data/HotA.lod',256*1024*1024,True)
                if not data:continue
            else:
                name,w,h=BITMAPS[key]
                data=read('_HD3_Data/Common/'+name,2000000)
                if not data or not bitmap_ok(data,w,h):continue
            if cache.is_symlink():return
            cache.mkdir(parents=True,exist_ok=True)
            tmp=cache/(uuid.uuid4().hex+'.partial')
            with tmp.open('xb') as out:out.write(data)
            tmp.replace(cache/(key+'.bmp'))
        except (OSError,ValueError,struct.error,zlib.error,zipfile.BadZipFile,RuntimeError,EOFError):
            continue  # Optional art cannot block a valid classic installation.


def desktop_bitmaps(dest):
    images={}
    for key in (*BITMAPS,'menu'):
        try:
            p=dest/'Lobby'/(key+'.bmp')
            if p.stat().st_size>2000000:continue
            data=p.read_bytes()
            if key=='menu':
                if len(data)==1440054 and data[:2]==b'BM':images[key]=data
            elif bitmap_ok(data,*BITMAPS[key][1:]):images[key]=data
        except OSError:pass
    if 'menu' not in images:
        for archive in ('H3ab_bmp.lod','H3bitmap.lod'):
            try:
                menu=backdrop(dest/'Data'/archive,'gamselbk.pcx')
                if menu:
                    images['menu']=menu
                    break
            except (OSError,ValueError,struct.error,zlib.error):pass
    return images
