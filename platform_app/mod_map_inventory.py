"""Read-only inventory of maps in a VCMI mod preset.

This inventory does not make maps playable or alter classic map storage.
"""
import hashlib
import os
import stat
import zipfile
from pathlib import Path

import mod_snapshot

FORMATS={'.h3m','.vmap'}


def _digest(stream):
    digest=hashlib.sha256()
    size=0
    for chunk in iter(lambda:stream.read(1024*1024),b''):
        digest.update(chunk)
        size+=len(chunk)
    return digest.hexdigest(),size


def _unit(root, submod):
    folder=root
    if submod:
        for part in submod.split('.'):
            if not part or part in ('.','..') or '/' in part or '\\' in part:
                raise ValueError('Invalid VCMI submod name')
            folder=folder/'Mods'/part
    if not folder.is_dir() or folder.is_symlink() or getattr(folder,'is_junction',lambda:False)():
        raise ValueError('A selected VCMI submod is missing')
    return folder


def scan(profile,expected=None,*,active=None):
    """List unique map content in enabled roots/submods without extracting it."""
    profile=Path(profile)
    before=mod_snapshot.identify(profile)
    if expected is not None and before!=expected:
        raise ValueError('The selected mods have changed')
    settings=before['identity']['settings']
    found={}
    def inaccessible(error):
        raise error
    def add(name,digest,size,location):
        suffix=Path(name).suffix.lower()
        if suffix not in FORMATS:return
        key='map-'+digest
        record=found.setdefault(key,dict(key=key,digest=digest,format=suffix,size=size,name=Path(name.replace('\\','/')).name,locations=[]))
        if record['format']!=suffix or record['size']!=size:
            raise ValueError('Ambiguous map content')
        record['locations'].append(location)
    for item in before['identity']['mods']:
        root=profile/'Mods'/item['id']
        options=settings.get(item['id']) or {}
        if not isinstance(options,dict) or any(not isinstance(k,str) or type(v) is not bool for k,v in options.items()):
            raise ValueError('Invalid VCMI submod settings')
        selected=([k for k,v in options.items() if v] if active is None else
                  [key[len(item['id'])+1:] for key in active if key.startswith(item['id']+'.')])
        for sub in ['',*selected]:
            unit=_unit(root,sub)
            archive=unit/'content.zip'
            if archive.is_file():
                with zipfile.ZipFile(archive) as bundle:
                    seen=set()
                    for entry in bundle.infolist():
                        parts=entry.filename.replace('\\','/').split('/')
                        if (entry.is_dir() or any(p in ('','.','..') or ':' in p for p in parts)
                            or stat.S_ISLNK(entry.external_attr>>16)
                            or 'maps' not in [p.casefold() for p in parts[:-1]]):continue
                        if Path(parts[-1]).suffix.lower() not in FORMATS:continue
                        key='/'.join(parts).casefold()
                        if key in seen:raise ValueError('Ambiguous map path in mod archive')
                        seen.add(key)
                        with bundle.open(entry) as stream:digest,size=_digest(stream)
                        if size!=entry.file_size:raise ValueError('Incomplete map archive')
                        add(parts[-1],digest,size,dict(mod=item['id'],submod=sub,archive='content.zip',member=entry.filename))
            maps=unit/'content'/'Maps'
            if maps.is_dir():
                for base,dirs,files in os.walk(maps,followlinks=False,onerror=inaccessible):
                    folder=Path(base)
                    dirs[:]=[d for d in dirs if not (folder/d).is_symlink() and not getattr(folder/d,'is_junction',lambda:False)()]
                    for name in files:
                        path=folder/name
                        if path.is_symlink() or not path.is_file() or path.suffix.lower() not in FORMATS:continue
                        with path.open('rb') as stream:digest,size=_digest(stream)
                        add(name,digest,size,dict(mod=item['id'],submod=sub,file=path.relative_to(unit).as_posix()))
    if mod_snapshot.identify(profile)!=before:
        raise ValueError('Mods changed while reading their maps')
    return sorted(found.values(),key=lambda v:(v['name'].casefold(),v['digest']))


def materialize(profile,key,destination,expected,*,active=None):
    """Copy one matching map to a new local path after verifying its preset."""
    import shutil
    profile,destination=Path(profile),Path(destination)
    rows=scan(profile,expected,active=active)
    match=next((row for row in rows if row['key']==key),None)
    if match is None:
        raise ValueError('This mod map is missing or has changed')
    location=match['locations'][0]
    root=profile/'Mods'/location['mod']
    folder=_unit(root,location['submod'])
    created=False
    try:
        with destination.open('xb') as output:
            created=True
            if 'archive' in location:
                with zipfile.ZipFile(folder/location['archive']) as archive, archive.open(location['member']) as source:
                    shutil.copyfileobj(source,output,1024*1024)
            else:
                with (folder/location['file']).open('rb') as source:
                    shutil.copyfileobj(source,output,1024*1024)
        with destination.open('rb') as stream:
            digest,size=_digest(stream)
        if digest!=match['digest'] or size!=match['size'] or mod_snapshot.identify(profile)!=expected:
            raise ValueError('The mod map changed while preparing it')
    except BaseException:
        if created:destination.unlink(missing_ok=True)
        raise
    return match


def materialize_all(profile,destination,expected,*,active=None):
    """Stage all inventoried maps in a fresh directory using content-derived names."""
    import shutil
    profile,destination=Path(profile),Path(destination)
    rows=scan(profile,expected,active=active)
    destination.mkdir(parents=True,exist_ok=False)
    try:
        for row in rows:
            location=row['locations'][0]
            unit=_unit(profile/'Mods'/location['mod'],location['submod'])
            target=destination/(row['key']+row['format'])
            with target.open('xb') as output:
                if 'archive' in location:
                    with zipfile.ZipFile(unit/location['archive']) as bundle, bundle.open(location['member']) as source:
                        shutil.copyfileobj(source,output,1024*1024)
                else:
                    with (unit/location['file']).open('rb') as source:
                        shutil.copyfileobj(source,output,1024*1024)
            with target.open('rb') as stream:
                digest,size=_digest(stream)
            if digest!=row['digest'] or size!=row['size']:
                raise ValueError('A mod map changed while preparing it')
        if mod_snapshot.identify(profile)!=expected:
            raise ValueError('Mods changed while preparing their maps')
        return rows
    except BaseException:
        shutil.rmtree(destination)
        raise
