"""Build-time checks for pinned, standalone JSON-only VCMI mods."""
import hashlib, io, json, re, urllib.request, zipfile
from pathlib import Path
import mod_policy as policy
from mod_policy import require

SOURCE = Path(__file__).with_name('verified_mods.json')
ID = r'[a-z0-9][a-z0-9_-]{0,63}'

def unique(pairs):
    require(len(dict(pairs)) == len(pairs), 'duplicate field')
    return dict(pairs)

def load(raw):
    mods = json.loads(raw, object_pairs_hook=unique)
    require(isinstance(mods,list), 'expected an array')
    seen = set()
    for m in mods:
        require(isinstance(m,dict) and set(m)==set('id name version hint revision bytes sha256 conflicts files'.split()), 'incorrect fields')
        for field,pattern in [('id',ID), ('revision',r'[0-9a-f]{40}'), ('version',r'\d+(\.\d+){1,3}'), ('sha256',r'[0-9a-f]{64}')]:
            require(isinstance(m[field],str) and re.fullmatch(pattern,m[field],re.ASCII),field)
        key=m['id']
        require(key not in seen,'duplicate '+key)
        seen.add(key)
        for field,limit in [('name',36),('hint',73)]:
            value=m[field]
            require(isinstance(value,str) and value.strip() and value.isprintable() and len(value)<=limit,field)
        policy.check_inventory(m)
        require(isinstance(m['conflicts'],list) and all(isinstance(c,str) and c!=key and re.fullmatch(ID,c) for c in m['conflicts']),'conflicts')
        for digest in m['files'].values():
            require(isinstance(digest,str) and re.fullmatch('[0-9a-f]{64}',digest),'invalid file digest')
    return mods

def url(m):
    return 'https://codeload.github.com/vcmi-mods/'+m['id']+'/zip/'+m['revision']

def fetch(address,limit=1000000):
    with urllib.request.urlopen(address,timeout=30) as response:
        data=response.read(limit+1)
    require(len(data)<=limit,'oversized response')
    return data

def verify(m):
    key,rev=m['id'],m['revision']
    api='https://api.github.com/repos/vcmi-mods/'+key
    commit=json.loads(fetch(api+'/commits/'+rev))
    require(commit['sha']==rev,'commit mismatch')
    tree=json.loads(fetch(api+'/git/trees/'+commit['commit']['tree']['sha']+'?recursive=1'))
    require(tree['truncated'] is False,'incomplete inventory')
    blobs={i['path']:i for i in tree['tree'] if i['type']!='tree'}
    prefix=policy.check_tree(m,blobs)
    data=fetch(url(m),m['bytes'])
    require(len(data)==m['bytes'] and hashlib.sha256(data).hexdigest()==m['sha256'],key+' ZIP mismatch')
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        expected={key+'-'+rev+'/'+prefix+p:p for p in m['files']}
        for item in archive.infolist():
            if item.is_dir():continue
            path=expected.pop(item.filename,None)
            policy.check_member(path,item.file_size)
            content=archive.read(item)
            require(hashlib.sha256(content).hexdigest()==m['files'][path],path+' mismatch')
            if path==policy.MANIFEST:
                info=json.loads(content.decode('utf-8-sig'))
                policy.check_manifest(m,info)
        require(not expected,'incomplete ZIP')

def stamp(mods):
    rules=[SOURCE.with_name(name).read_text(encoding='utf8') for name in ('mod_policy.py','native_mods.inc','build_native_mods.py')]
    return 'HARegistry-'+hashlib.sha256(json.dumps([rules,mods],sort_keys=True).encode()).hexdigest()

def check_manager(data,mods):
    require(stamp(mods).encode() in data,'rebuild with python -B tools/build_native_mods.py first')

def native_code():
    mods=load(SOURCE.read_bytes())
    rows=[]
    for m in mods:
        verify(m)
        values=[m['id'],m['name'],m['version'],m['bytes'],url(m),m['sha256'],m['conflicts'],list(m['files'].items())]
        def cpp(v):
            if isinstance(v,(tuple,list)):return '{'+','.join(map(cpp,v))+'}'
            return json.dumps(v,ensure_ascii=False)
        rows.append(cpp(values))
    return (f'static constexpr int reviewedFileLimit = {policy.MAX_FILE_BYTES};\n'
            '__attribute__((used)) static const char registryStamp[]="'+stamp(mods)+'";\n'
            'static const QVector<ReviewedMod> reviewedMods={'+',\n'.join(rows)+'};')
