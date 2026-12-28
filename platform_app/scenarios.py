"""Pinned local scenarios with the same four seat colors as the async pilot."""
import json
from functools import lru_cache
from engine import BIN, MAP_HASH, RULES, SEATS, client_path
from map_inventory import source, header

CLIENT=client_path('HeroesAsyncDisplay')
MAPS={'Arrogance':MAP_HASH,'Arrogance Allied':'16962a9eeadc6f87d3a8848059a7c3b29e2530b66a9ecb090794a0d9894a2332'}
DEFAULT=dict(map='Arrogance',players=[[-1,-1] for _ in SEATS])


def describe(setup):
    if not isinstance(setup,dict) or set(setup) not in ({'map','players'},{'map','players','difficulty','bonus','computer'}) or setup['map'] not in tuple(MAPS):
        raise ValueError('Unknown scenario.')
    picks=setup['players']
    if not isinstance(picks,list) or len(picks)!=len(SEATS):
        raise ValueError('Choose three human starting positions.')
    used=set()
    extended='difficulty' in setup
    if extended:
        difficulty=setup['difficulty']
        bonus=setup['bonus']
        if type(difficulty)!=int or not 0<=difficulty<=4 or not isinstance(bonus,list) or len(bonus)!=4 or any(type(b)!=int or not -1<=b<=2 for b in bonus):
            raise ValueError('Invalid difficulty or starting bonus.')
    for pair in picks+([setup['computer']] if extended else []):
        if not isinstance(pair,list) or len(pair)!=2 or any(type(i)!=int for i in pair):
            raise ValueError('Invalid starting options.')
        faction,hero=pair
        # Both pinned maps have the same allowed-hero mask. Hero 4 is disabled.
        if not -1<=faction<9 or (hero!=-1 and (hero<0 or hero//16!=faction or hero==4)):
            raise ValueError('Choose an available hero of that faction.')
        if hero!=-1 and hero in used:raise ValueError('Starting heroes must be unique.')
        used.add(hero)
    if setup==DEFAULT or setup==dict(DEFAULT,computer=[-1,-1],difficulty=1,bonus=[-1]*4):return RULES
    if extended:picks=setup
    return RULES.replace(MAP_HASH,MAPS[setup['map']])+'|'+json.dumps(picks,separators=(',',':'))


def parse(rules):
    if rules==RULES:return DEFAULT
    if isinstance(rules,str) and len(rules)<256 and '|' in rules:
        prefix,values=rules.split('|',1)
        for name,digest in MAPS.items():
            if prefix==RULES.replace(MAP_HASH,digest):
                raw=json.loads(values)
                setup=raw if isinstance(raw,dict) else dict(map=name,players=raw)
                if describe(setup)==rules:return setup
    raise ValueError('Incompatible scenario settings.')


def resolve(name):
    path=source()/(name+'.h3m')
    info=header(path)
    if not info or info['digest']!=MAPS[name]:raise ValueError('Different map version installed.')
    return path,info


@lru_cache(maxsize=1)
def available():
    if not CLIENT.is_file():return []
    maps=[]
    for name in MAPS:
        try:_,info=resolve(name)
        except (OSError,ValueError):continue
        maps.append(dict(name=name,size=info['size'],levels=info['levels'],teams=info['teams']))
    return maps


def expanded(setup):
    describe(setup)
    return dict(dict(computer=[-1,-1],difficulty=1,bonus=[-1]*4),**setup)


def options(setup):
    setup=expanded(setup)
    choices=setup['players']+[setup['computer']]
    rows=[str(setup['difficulty'])]
    for seat,(town,hero),bonus in zip((*SEATS,6),choices,setup['bonus']):
        rows.append(f'{seat} {town} {hero} {bonus}')
    return ' '.join(rows)
