"""Read New Game graphics in memory from the player's classic Heroes III archives."""
import struct
import zlib


def portrait(hero):
    # The Conflux portraits restart at zero for each of the two classes.
    classes = ('kn','cl','rn','dr','al','wz','hr','dm','dk','nc','ov','wl','br','bm','bs','wh','pl','el')
    number = hero if hero < 128 else hero % 8
    return f'hpl{number:03}{classes[hero//8]}.pcx'


def members(path, wanted):
    """Read only named records. Archive entries never become filesystem paths."""
    with path.open('rb') as f:
        header = f.read(92)
        count, = struct.unpack_from('<I', header, 8)
        if header[:3] != b'LOD' or not 0 < count <= 50000:
            return
        entries = f.read(32*count)
        if len(entries) != 32*count:
            return
        for key, offset, size, _, packed in struct.iter_unpack('<16s4I', entries):
            name = key.partition(b'\0')[0].lower().decode('ascii', 'replace')
            if name not in wanted or not 12 <= size <= 256000 or packed > 256000:
                continue
            wanted.remove(name)
            if offset < 92+32*count:
                continue
            f.seek(offset)
            raw = f.read(packed or size)
            if packed:
                decoder = zlib.decompressobj()
                try:
                    raw = decoder.decompress(raw, size+1)
                except zlib.error:
                    continue
                if not decoder.eof:
                    continue
            if len(raw) == size:
                yield name, raw


def ppm(w, h, pixels, palette):
    if len(pixels) != w*h or len(palette) != 768:
        raise ValueError('Incomplete palette or pixels')
    rgb = bytearray(3*w*h)
    for c in range(3):
        rgb[c::3] = pixels.translate(palette[c::3])
    return f'P6 {w} {h} 255\n'.encode() + rgb


def pcx(data, w, h):
    if len(data) != 780+w*h or struct.unpack_from('<III', data) != (w*h,w,h):
        raise ValueError('Unexpected PCX')
    return ppm(w, h, data[12:-768], data[-768:])


def frame(data, index, w, h):
    """Only full-size, single-group, row-compressed DEF icons used by this screen."""
    count, = struct.unpack_from('<I', data, 788)
    if struct.unpack_from('<4I', data) != (71,w,h,1) or not 0 <= index < count <= 64:
        raise ValueError('Unexpected DEF')
    start, = struct.unpack_from('<I', data, 800+13*count+index*4)
    length, *layout = struct.unpack_from('<8I', data, start)
    if layout != [1,w,h,w,h,0,0] or start+32+length > len(data):
        raise ValueError('Unexpected frame')
    block = data[start+32:start+32+length]
    pixels = bytearray()
    for row, pos in enumerate(struct.unpack_from(f'<{h}I', block)):
        end = (row+1)*w
        while len(pixels) < end:
            color, n = struct.unpack_from('BB', block, pos)
            pos += 2
            n += 1
            if len(pixels)+n > end or (color == 255 and pos+n > len(block)):
                raise ValueError('Invalid DEF run')
            if color == 255:
                pixels.extend(block[pos:pos+n])
                pos += n
            else:
                pixels.extend(bytes([color])*n)
    return ppm(w, h, pixels, data[16:784])


def load(game):
    pictures, names = {}, []
    portraits = {portrait(i): i for i in range(144)}
    flags = {f'aoflgb{letter}.def': i for i,letter in enumerate('rbygopts')}
    sprites = {'itpt.def': ('town',58,64,range(0,18,2)),
               'scnrstar.def': ('bonus',48,32,range(11)),
               'scnrmpsz.def': ('size',29,23,range(4))}
    for filename, wanted in [('H3bitmap.lod', set(portraits)|{'hotraits.txt','hpsrand.pcx'}),
                             ('H3sprite.lod', set(flags)|set(sprites)|{'itpa.def'})]:
        try:
            for key, raw in members(game/'Data'/filename, wanted):
                try:
                    if key in portraits:
                        pictures['hero', portraits[key]] = pcx(raw,58,64)
                    elif key == 'hotraits.txt':
                        rows = raw.decode('cp1252','replace').splitlines()[2:146]
                        names = [r.partition('\t')[0].strip()[:32] for r in rows]
                    elif key == 'hpsrand.pcx':
                        pictures['hero',-1] = pcx(raw,48,32)
                    elif key == 'itpa.def':
                        pictures['town',-1] = frame(raw,38,48,32)
                    elif key in flags:
                        pictures['flag',flags[key]] = frame(raw,0,42,50)
                    else:
                        kind,w,h,indices = sprites[key]
                        for i,index in enumerate(indices):
                            pictures[kind,i] = frame(raw,index,w,h)
                except (struct.error,ValueError):
                    continue
        except (OSError,struct.error):
            continue
    return pictures, names
