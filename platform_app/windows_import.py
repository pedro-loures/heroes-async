"""Windows setup. Only copy known game files from a user-selected source."""
from pathlib import Path
import json,os,sys,zipfile,hashlib,time
import windows_player as player

def find_game(folder):
    if folder.name.lower() in ('data','maps'):folder=folder.parent
    level=[folder]
    for depth in range(3):
        found=[p for p in level if (p/'Data').is_dir() and (p/'Maps').is_dir()]
        if len(found)==1:return found[0]
        if found:raise ValueError('Several games found. Select the exact Heroes III folder.')
        if depth==2:break
        level=[c for p in level for c in p.iterdir() if c.is_dir() and not c.is_symlink() and not c.is_junction()]
        if len(level)>200:break
    raise ValueError('Choose the Heroes III folder containing Data and Maps, or its parent folder.')

def install_first_zip(path):
    """Publish only a fully verified initial import. Never overwrite a profile."""
    import tempfile
    from update_state import activity_lock
    dest=player.DATA
    dest.parent.mkdir(parents=True,exist_ok=True)
    with activity_lock(player.HOME):
        if dest.exists():
            raise ValueError('Game data already exists. Choose your game folder to add missing files.')
        with tempfile.TemporaryDirectory(dir=dest.parent) as temporary:
            stage=Path(temporary)/'content'
            import_zip(path,destination=stage)
            stage.rename(dest)

def import_zip(path,*,destination=None):
    destination=player.DATA if destination is None else destination
    files=json.loads((player.BASE/'content.json').read_text())
    needed={'Data/'+name:h for name,h in files.items()}
    needed.update({'Mp3/'+name:h for name,h in player.music_manifest().items()})

    lookup={key.casefold():key for key in needed}
    groups={}
    with zipfile.ZipFile(path) as z:
        for item in z.infolist():
            parts=item.filename.replace('\\','/').casefold().rsplit('/',2)
            if len(parts)<2 or '..' in parts[0].split('/'):continue
            key=lookup.get('/'.join(parts[-2:]))
            if not key:continue
            group=groups.setdefault(parts[0] if len(parts)==3 else '',{})
            if key in group:raise ValueError('Duplicate game files. Choose a ZIP containing a single installation.')
            group[key]=item
        if not groups:raise ValueError('No Heroes III data found. Choose a ZIP with Data and Maps folders.')
        required=['Data/'+n for n in files]
        valid=[g for g in groups.values() if all(k in g for k in required)]
        if len(valid)>1:raise ValueError('Choose a ZIP containing a single Heroes III installation.')
        if not valid:
            best=max(groups.values(),key=lambda g:sum(k in g for k in required))
            missing=', '.join(k for k in required if k not in best)
            raise ValueError('Choose the complete game folder or ZIP. Missing '+missing)
        group=valid[0]
        for d in ('Maps','Data','Mp3'):(destination/d).mkdir(parents=True,exist_ok=True)
        size=sum(item.file_size for item in group.values())
        done=0
        for index,(key,item) in enumerate(group.items(),1):
            if item.file_size>(768 if key.startswith('Data/') else 16)*1024**2:
                raise ValueError('Unexpected file size for '+key)
            # Destination names come from the packaged manifest, never from ZIP paths.
            dest=destination/key
            digest=hashlib.sha256()
            current=0
            last=time.monotonic()
            def report():
                if os.environ.get('HEROES_IMPORT_PROGRESS')=='1':
                    print(f'CHECK|{done+current}|{size}|{index}|{len(group)}|{current}|{item.file_size}|{key}',flush=True)
            report()
            with z.open(item) as src,dest.open('xb') as out:
                while block:=src.read(1024*1024):
                    digest.update(block)
                    out.write(block)
                    current+=len(block)
                    if time.monotonic()-last>=.2:
                        report()
                        last=time.monotonic()
            if digest.hexdigest()!=needed[key]:
                dest.unlink()
                if key in required:raise ValueError('Incompatible '+key+'. Choose the matching Heroes III Complete game files.')
            report()
            done+=current
        from lobby_art import cache_menu
        base=next(key for key,items in groups.items() if items is group)
        from map_inventory import scan,save_report
        prefix=base+'/' if base else ''
        found,skipped=scan(archive=z,prefix=prefix,destination=destination/'Maps')
        if not found:raise ValueError('Choose a ZIP with a Maps folder containing playable classic scenarios.')
        save_report(destination,found,skipped)
        cache_menu(destination,archive=z,prefix=prefix)

if __name__=='__main__':
    try:
        source=Path(os.environ['HEROES_SETUP_SOURCE'])
        if source.is_dir():player.configure(find_game(source))
        elif source.is_file() and source.suffix.lower()=='.zip':import_zip(source)
        else:raise ValueError('Select a game folder or ZIP available on this PC.')
    except (zipfile.BadZipFile,RuntimeError,EOFError):
        sys.exit('Choose a complete, unencrypted ZIP or select the extracted game folder.')
    except ValueError as exc:sys.exit(str(exc))
    except OSError:sys.exit('Check available disk space and make sure your game files are downloaded and readable.')
