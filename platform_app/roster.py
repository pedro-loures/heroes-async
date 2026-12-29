"""Validate private hosted turn settings against installed, pinned maps."""
import json,re,zlib
import engine,hota
from engine import BASE, BIN, RULES, client_path
from map_inventory import header,source,scan
CLIENT=client_path('HeroesAsyncRoster')
MAPS={m['name']:m for m in json.loads((BASE/'cloud/maps.json').read_text())}
PREFIX=RULES.split(':')[0]+':'

MISSING='This game needs the same map version as the host. Open Options → Maps and add the matching folder or ZIP.'

def restrictions(info):
    if info.get('expansion')=='hota':return dict(expansion='hota',seats=info['seats'])
    return {k:info[k] for k in ('seats','human','ai','masks','excluded','fixed','teams','victory','loss','heroSeats')}

def installed():
    return {**scan(source())[0],**hota.installed()}

def lookup(name):
    if name in MAPS:return MAPS[name]
    return resolve(name)[1]

def check_room(room):
    name=room['map']
    if room.get('scenario',{}).get('kind')=='vcmi':
        import mod_map_runtime
        profile,_=mod_map_runtime.locate(room.get('modSet'))
        info=mod_map_runtime.check_room(room,profile)
        return dict(room['scenario'],digest=name[4:],nativeMetadata=info['metadata'])
    if name in MAPS:
        if 'scenario' in room:raise ValueError(MISSING)
        return MAPS[name]
    info=lookup(name)
    if info.get('expansion')=='hota' and room.get('modSet')!=hota.CATALOG['modSet']:
        raise ValueError('This game needs a matching HotA version.')
    actual=restrictions(info)
    if json.dumps(actual,sort_keys=True)!=json.dumps(room.get('scenario'),sort_keys=True):
        raise ValueError(MISSING)
    return info

def validate_players(name,humans,picks,*,allow_open=False):
    """Apply the same map and hero constraints to invitations, picks and saved games."""
    validate_spec(lookup(name),humans,picks,allow_open=allow_open)

def validate_spec(m,humans,picks,*,allow_open=False):
    if (not isinstance(humans,list) or not isinstance(picks,list)
        or not 1<=len(humans)==len(picks)<=8
        or any(type(s)!=int or s not in m.get('human',m['seats']) for s in humans) or sorted(set(humans))!=humans):
        raise ValueError()
    if any(s not in humans and s not in m.get('ai',m['seats']) for s in m['seats']):
        raise ValueError('Invite a person for every human-only colour.')
    used=set()
    if m.get('kind')=='vcmi':
        import mod_map_validation
        for seat,choice in zip(humans,picks):
            if choice is None and allow_open:continue
            mod_map_validation.validate_choice(m['nativeMetadata'],seat,choice)
            if choice[1]!=-1:
                if choice[1] in used:raise ValueError('A hero is already selected')
                used.add(choice[1])
        return
    for seat,choice in zip(humans,picks):
        if choice is None and allow_open:continue
        if not isinstance(choice,list):raise ValueError()
        town,hero,bonus=choice
        index=m['seats'].index(seat)
        mask=m['masks'][index]
        if m.get('expansion')=='hota':
            # Keep old rules readable. The HotA header uses bits 9 and 10
            # for Cove and Factory, while the pinned VCMI IDs are 10 and 11.
            allowed=mask | ((mask & 0x600)<<1)
            if (any(type(n)!=int for n in choice) or not -1<=bonus<=2 or
                (town==-1 and (hero!=-1 or bonus==2)) or
                (town!=-1 and not (0<=town<=11 and allowed & (1<<town))) or
                (hero!=-1 and (not 0<=hero<=255 or hero in used))):raise ValueError()
            if hero!=-1:used.add(hero)
            continue
        fixed=m.get('fixed',[-1]*8)
        if fixed[index]!=-1 and hero not in (-1,fixed[index]):raise ValueError()
        if hero!=-1 and hero in fixed and hero!=fixed[index]:raise ValueError()
        if (any(type(n)!=int for n in choice) or not -1<=bonus<=2
            or (town==-1 and (hero!=-1 or bonus==2))
            or (town!=-1 and not (0<=town<=8 and mask & (1<<town)))
            or (hero!=-1 and (hero<0 or hero//16!=town or hero in used or hero in m['excluded']))):
            raise ValueError()
        if hero!=-1 and 'heroSeats' in m and not bytes.fromhex(m['heroSeats'])[hero] & (1<<seat):
            raise ValueError()
        used.add(hero)

def parse(rules):
    try:
        prefix,raw=rules.split('|v2:')
        setup=json.loads(raw)
        m=check_room(setup)
        humans=setup['humans']
        picks=setup['choices']
        fields=({'map','humans','choices'} if setup['map'] in MAPS else {'map','humans','choices','scenario'})
        if 'difficulty' in setup:
            difficulty_for(setup,m.get('nativeMetadata'))
            fields.add('difficulty')
        if 'modSet' in setup:
            if not isinstance(setup['modSet'],str) or not re.fullmatch('[0-9a-f]{64}',setup['modSet']):raise ValueError()
            fields.add('modSet')
        if prefix!=PREFIX+m['digest'] or set(setup)!=fields:
            raise ValueError()
        validate_spec(m,humans,picks)
        return setup
    except (TypeError,KeyError,ValueError,AttributeError) as e:
        if str(e)==MISSING or str(e).startswith(('This game needs','Install and enable','VCMI could not load','The map checker is damaged')):raise
        raise ValueError('Invalid hosted roster or starting choices.') from e

def resolve(name,*,details=False):
    if name in hota.CATALOG['maps']:
        path=engine.DATA/'Expansions/HotA/Maps'/(name+'.h3m')
        if not path.is_file() or engine.sha(path.read_bytes())!=name[4:]:raise ValueError(MISSING)
        return path,dict(hota.CATALOG['maps'][name],expansion='hota',digest=name[4:],file=path.name)
    if name not in MAPS and not re.fullmatch('map-[0-9a-f]{64}',name):raise ValueError(MISSING)
    expected=MAPS[name]['digest'] if name in MAPS else name[4:]
    path=source()/(name+'.h3m')
    if not path.is_file():
        item=installed().get(name)
        if not item:raise ValueError(MISSING)
        path=source()/item['file']
    try:info=header(path,details=details,extended=name not in MAPS)
    except (OSError,ValueError,EOFError,OverflowError,zlib.error):raise ValueError(MISSING) from None
    if not info or info['digest']!=expected or not info['human']:raise ValueError(MISSING)
    if name in MAPS and (info['human']!=MAPS[name]['seats'] or info['ai']!=MAPS[name]['seats']):
        raise ValueError(MISSING)
    return path,info

def difficulties(setup, native_metadata=None):
    mask=(native_metadata or {}).get('difficultyMask',hota.CATALOG['maps'].get(setup.get('map'),{}).get('difficulty',31))
    if type(mask)!=int or not 0<mask<32:raise ValueError('Invalid map difficulty restriction')
    return [i for i in (1,2,3,4,0) if mask & (1<<i)]

def difficulty_for(setup,native_metadata=None):
    allowed=difficulties(setup,native_metadata)
    value=setup.get('difficulty',allowed[0])
    if type(value)!=int or value not in allowed:raise ValueError('This difficulty is unavailable on this map.')
    return value

def options(setup,native_metadata=None):
    difficulty=difficulty_for(setup,native_metadata)
    return str(difficulty)+' '+' '.join(' '.join(map(str,[s,*p])) for s,p in zip(setup['humans'],setup['choices']))
