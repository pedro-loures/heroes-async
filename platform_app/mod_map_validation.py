"""Parse VCMI's native map probe for choice validation.

Map execution remains subject to native engine checks.
"""
import hashlib
import json
import re


def unsupported_rules(output, key):
    """Summarize warnings VCMI attributes to this map, without exposing log paths."""
    marker="Map '"+key+"':"
    categories=set()
    for line in output.splitlines():
        if marker not in line:
            continue
        warning=line.split(marker,1)[1].lower()
        if not any(text in warning for text in ('not implemented','not supported','not yet supported')):
            continue
        if 'hiring of defeated heroes' in warning:
            categories.add('restrictions on hiring defeated heroes')
        elif 'ban hero recruitment' in warning:
            categories.add('hero recruitment restrictions')
        elif 'combined artifacts' in warning:
            categories.add('restrictions on combined artifacts')
        elif 'allowed difficulties' in warning:
            categories.add('allowed difficulty levels')
        elif 'special buildings in event' in warning:
            categories.add('town buildings from map events')
        else:
            categories.add('other map-specific rules')
    return sorted(categories)


def parse(output, *, key=None):
    header=None
    players={}
    heroes={}
    disposed={}
    difficulty_mask=None
    recruitment_mask=0
    combo_counts=None
    combo_bits={}
    town_rules=set()
    colors={'red':0,'blue':1,'tan':2,'green':3,'orange':4,'purple':5,'teal':6,'pink':7}
    for line in output.splitlines():
        difficulty=re.search(r"Map '([^']+)': List of allowed difficulties \((\d+)\) is not implemented!",line)
        recruitment=re.search(r"Map '([^']+)': option to ban hero recruitment for (\w+) is not implemented!!",line,re.I)
        if difficulty and (key is None or difficulty.group(1)==key):
            mask=int(difficulty.group(2))
            if not 0<mask<32 or (difficulty_mask is not None and difficulty_mask!=mask):
                raise ValueError('Invalid map difficulty restriction')
            difficulty_mask=mask
        elif recruitment and (key is None or recruitment.group(1)==key):
            color=recruitment.group(2).lower()
            if color not in colors:raise ValueError('Invalid map recruitment restriction')
            recruitment_mask |= 1<<colors[color]
        elif line.startswith('HA_COMBO_COUNT '):
            fields=line.split()
            if len(fields)!=3 or combo_counts is not None:raise ValueError('Invalid artifact restriction data')
            combo_counts=tuple(map(int,fields[1:]))
            if any(value<0 or value>4096 for value in combo_counts):raise ValueError('Invalid artifact restriction data')
        elif line.startswith('HA_COMBO_BIT '):
            fields=line.split()
            if len(fields)!=3:raise ValueError('Invalid artifact restriction data')
            index,artifact=map(int,fields[1:])
            if index<0 or index in combo_bits:raise ValueError('Invalid artifact restriction data')
            combo_bits[index]=artifact
        elif line.startswith('HA_TOWN_UNSUPPORTED '):
            raise ValueError('This map has unsupported town-event rules')
        elif line.startswith('HA_TOWN_RULE '):
            fields=line.split()
            if len(fields)!=7:raise ValueError('Invalid town-event data')
            rule=tuple(map(int,fields[1:]))
            if any(value<0 for value in rule):
                raise ValueError('Invalid town-event data')
            town_rules.add(rule)
        elif line.startswith('HA_HEADER '):
            if header is not None:raise ValueError('Duplicate map header')
            parts=line.split()
            if len(parts)!=4:raise ValueError('Invalid map header')
            width,height,missing=map(int,parts[1:])
            if width<=0 or height<=0 or missing!=0:raise ValueError('Map needs unavailable mods')
            header={'width':width,'height':height}
        elif line.startswith('HA_PLAYER '):
            left,marker,right=line.partition(' FACTIONS')
            fields=left.split()
            if not marker or len(fields)!=10:raise ValueError('Invalid player data')
            seat,human,ai,team,default_hero,default_faction,random,custom_hero,hero_choice=map(int,fields[1:])
            factions=list(map(int,right.split()))
            if (seat not in range(8) or seat in players or human not in (0,1) or ai not in (0,1)
                or not (human or ai) or random not in (0,1) or hero_choice not in (0,1) or len(factions)!=len(set(factions))
                or any(f<0 for f in factions)):
                raise ValueError('Invalid map player')
            players[seat]={'human':bool(human),'ai':bool(ai),'team':team,'defaultHero':default_hero,'customHero':custom_hero,
                           'defaultFaction':default_faction,'randomFaction':bool(random),'heroChoice':bool(hero_choice),'factions':sorted(factions)}
        elif line.startswith('HA_HERO '):
            fields=line.split()
            if len(fields)!=3:raise ValueError('Invalid hero data')
            hero,faction=map(int,fields[1:])
            if hero<0 or faction<0 or hero in heroes:raise ValueError('Invalid hero mapping')
            heroes[hero]=faction
        elif line.startswith('HA_DISPOSED '):
            fields=line.split()
            if len(fields)!=3:raise ValueError('Invalid hero restriction')
            hero,mask=map(int,fields[1:])
            if hero<0 or not 0<=mask<256:raise ValueError('Invalid hero restriction')
            disposed[hero]=disposed.get(hero,255)&mask
    if header is None or not players or not any(p['human'] for p in players.values()):
        raise ValueError('Incomplete native map information')
    result={'header':header,'players':{str(k):players[k] for k in sorted(players)},
            'heroes':{str(k):heroes[k] for k in sorted(heroes)},
            'disposed':{str(k):disposed[k] for k in sorted(disposed)}}
    if difficulty_mask is not None:
        result['difficultyMask']=difficulty_mask
    if recruitment_mask:
        result['recruitmentMask']=recruitment_mask
    if combo_bits:
        if (combo_counts is None or combo_counts[0]!=combo_counts[1] or
            any(i>=combo_counts[0] or artifact<0 for i,artifact in combo_bits.items()) or
            len(set(combo_bits.values()))!=len(combo_bits)):
            raise ValueError('This map needs matching combination-artifact definitions')
        result['disabledCombinations']=sorted(combo_bits.values())
    if town_rules:
        if any(x>=header['width'] or y>=header['height'] or z>1 for x,y,z,_,_,_ in town_rules):
            raise ValueError('Invalid town-event location')
        result['townRules']=[list(rule) for rule in sorted(town_rules)]
    return result


def digest(info):
    return hashlib.sha256(json.dumps(info,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def validate_choice(info,seat,choice):
    """Check native header faction and hero constraints, not full game eligibility."""
    if type(seat)!=int or not isinstance(choice,list) or len(choice)!=3 or any(type(x)!=int for x in choice):
        raise ValueError('Invalid choice')
    player=info['players'].get(str(seat))
    if not player or not player['human']:raise ValueError('Seat unavailable')
    faction,hero,bonus=choice
    if bonus not in (-1,0,1,2):raise ValueError('Invalid bonus')
    if faction==-1:
        if hero!=-1 or bonus==2:raise ValueError('Choose a faction first')
    elif faction not in player['factions']:
        raise ValueError('Faction unavailable')
    if bonus==0 and not player['heroChoice']:raise ValueError('Artifact bonus unavailable')
    if hero!=-1:
        if not player['heroChoice']:raise ValueError('This map does not allow selecting a hero')
        if info['heroes'].get(str(hero))!=faction:raise ValueError('Hero unavailable for this faction')
        if not info['disposed'].get(str(hero),255)&(1<<seat):raise ValueError('Hero unavailable for this seat')
        if player['customHero']>=0 and hero!=player['customHero']:raise ValueError('This map has a fixed hero')
    return True

