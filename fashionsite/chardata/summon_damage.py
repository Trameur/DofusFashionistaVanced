# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""What the summons of a class land, from summon_damage/<version>.json. Only the weight tuner's blind gate reads it:
no turn, page or solve may."""
import json
import os

from chardata.monster_damage import ATTACK_STATS, POWER, hit_with

_DIRECTORY = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'summon_damage')
_CACHE = {}
NO_LIMIT = 99


def summon_table(game_version):
    """The version's file, empty when it has none."""
    if game_version not in _CACHE:
        path = os.path.join(_DIRECTORY, '%s.json' % game_version)
        if os.path.isfile(path):
            with open(path, encoding='utf-8') as handle:
                _CACHE[game_version] = json.load(handle)
        else:
            _CACHE[game_version] = {'spells': {}}
    return _CACHE[game_version]


def rank_at(spell, level):
    """The highest rank of a class spell open at that level, None below the first one."""
    opened = [rank for rank in spell['ranks'] if rank['level'] <= level]
    return max(opened, key=lambda rank: rank['level']) if opened else None


def stats_of(summon, level, percent_per_level, summoner=None):
    """Its own characteristics raised by the summoner's level, plus the share it takes of the summoner's."""
    stats = {}
    for name in ATTACK_STATS:
        own = summon['stats'].get(name, 0)
        if name in ('strength', 'intelligence', 'chance', 'agility'):
            own = own * (100 + percent_per_level * level) // 100
        stats[name] = own + (summoner or {}).get(name, 0) * summon['summoner_shares'].get(name, 0) // 100
    return stats


def casts_allowed(cast):
    """How many times one turn lets the summon cast it on a single target."""
    limits = [limit for limit in (cast['per_turn'], cast['per_target']) if limit]
    if cast['cooldown'] or cast.get('dies'):
        limits.append(1)
    return min(limits or [NO_LIMIT])


def turn_damage(summon, stats, summoner=None):
    """The most one summon lands on one target in one of its turns, with its full AP; the summoner's own
    characteristics raise the rows it casts itself."""
    of_the_summoner = {name: (summoner or {}).get(name, 0) for name in ATTACK_STATS}
    casts = summon['casts']

    def best(ap, left, powers):
        most = 0.0
        for index, cast in enumerate(casts):
            if cast['ap'] > ap or not left[index]:
                continue
            landed, given = 0.0, powers
            for row in cast['rows']:
                if 'power' in row:
                    if cast['stack'] <= 0 or given[index] < cast['stack'] * row['power']:
                        given = given[:index] + (given[index] + row['power'],) + given[index + 1:]
                    continue
                boosted = (of_the_summoner if row.get('by') == 'summoner'
                           else dict(stats, **{POWER: stats[POWER] + sum(given)}))
                landed += sum(hit_with(boosted, row['element'], 'damage', row[end]) for end in ('min', 'max')) / 2.0
            if not cast.get('dies'):
                landed += best(ap - cast['ap'], left[:index] + (left[index] - 1,) + left[index + 1:], given)
            most = max(most, landed)
        return most

    return best(summon['ap'], tuple(casts_allowed(cast) for cast in casts), (0,) * len(casts))


def summoned_damage_per_ap(game_version, spell_id, level, summoner=None, priced=()):
    """(least, most) one turn of the spell's summon lands over the spell's AP cost, the same number twice when the game
    files settle it. Most is None when they do not even bound it. Rows whose (min, max) is in `priced` are the spell's
    own rows already and count for nothing here."""
    table = summon_table(game_version)
    spell = table['spells'].get(str(spell_id))
    rank = spell and rank_at(spell, level)
    if not rank:
        return 0.0, 0.0
    settled = 'unknown' not in rank['summon']
    summon = rank['summon'] if settled else rank['summon'].get('highest')
    if summon is None:
        return 0.0, None
    summon = dict(summon, casts=[
        dict(cast, rows=[row for row in cast['rows'] if 'power' in row or (row['min'], row['max']) not in priced])
        for cast in summon['casts']])
    stats = stats_of(summon, level, table['percent_per_level'], summoner)
    most = turn_damage(summon, stats, summoner) / (rank['ap'] or 1)
    return (most if settled else 0.0), most
