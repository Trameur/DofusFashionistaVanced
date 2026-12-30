# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""What a monster's spells hit for: the game's own dice, and those dice with a grade's characteristics."""

from django.utils.formats import number_format

from fashionistapulp.combat.target_masks import reaches_a_player, why_it_misses_a_player
from fashionistapulp.dofus_constants import raised_by_percent

BEST_ELEMENT = -1
ELEMENT_KEYS = {0: 'neutral', 1: 'earth', 2: 'fire', 3: 'water', 4: 'air', BEST_ELEMENT: 'best'}
MAIN_STATS = {1: 'strength', 2: 'intelligence', 3: 'chance', 4: 'agility', 0: 'strength'}
FLAT_STATS = {element: '%s_damage_bonus' % ELEMENT_KEYS[element] for element in MAIN_STATS}
POWER = 'percent_damage_bonus'
EVERY_ELEMENT_FLAT = 'damage_bonus'
ATTACK_STATS = tuple(sorted(set(MAIN_STATS.values()) | set(FLAT_STATS.values())
                            | {POWER, EVERY_ELEMENT_FLAT}))
NORMAL_ONLY, CRITICAL_ONLY = 0, 1
ABSENT = '-'


def struck_element(stats, element):
    """The element a row hits in: the caster's highest characteristic on a best-element row."""
    if element != BEST_ELEMENT:
        return element
    return max((1, 2, 3, 4), key=lambda each: stats[MAIN_STATS[each]])


def hit_with(stats, element, kind, roll):
    """One roll raised by (element characteristic + Power) %, plus the damage bonuses."""
    if kind == 'fixed':
        return roll
    element = struck_element(stats, element)
    return max(raised_by_percent(roll, stats[MAIN_STATS[element]] + stats[POWER])
               + stats[EVERY_ELEMENT_FLAT] + stats[FLAT_STATS[element]], 0)


def attack_stats(cursor, monster_id, columns=ATTACK_STATS):
    """{grade: {column: value}}, empty when the version's game files leave out one of the terms."""
    present = {row[1] for row in cursor.execute('PRAGMA table_info(monster_grades)')}
    if not present.issuperset(columns):
        return {}
    rows = cursor.execute('SELECT grade, %s FROM monster_grades WHERE monster_ankama_id = ?'
                          % ', '.join(columns), (monster_id,)).fetchall()
    return {row[0]: dict(zip(columns, row[1:])) for row in rows if None not in row}


def _rows_by_spell_grade(cursor, spell_ids):
    from chardata.attackers import TRIGGER, distances, when_it_lands
    rows = {}
    zones = {}
    for (spell_id, grade, kind, element, low, high, mask, chance, triggers, delay,
         zone) in cursor.execute(
            """
            SELECT spell_ankama_id, grade, kind, element, dice_num, dice_side, target_mask,
                   random, triggers, delay, zone
            FROM monster_spell_damage
            WHERE kind != 'other' AND critical != ? AND spell_ankama_id IN (%s)
            ORDER BY spell_ankama_id, grade, position
            """ % ','.join('?' * len(spell_ids)), [CRITICAL_ONLY] + list(spell_ids)):
        hit = (kind, element, low, max(low, high), chance > 0)
        hits = rows.setdefault((spell_id, grade), [])
        if not reaches_a_player(mask):
            continue
        sure = not chance and not why_it_misses_a_player(mask) and when_it_lands(triggers, delay) != TRIGGER
        landed = zones.setdefault((spell_id, grade, hit), set())
        zone = zone if distances(zone)[0] else 'aimed cell'
        if hit not in hits or sure and zone in landed:
            hits.append(hit)
        if sure:
            landed.add(zone)
    return rows


def _span(low, high):
    return '-'.join(number_format(value, 0, force_grouping=True) for value in sorted({low, high}))


def per_grade(values):
    """The cell of each grade in one attribute, empty when no grade differs."""
    return '|'.join(values) if len(set(values)) > 1 else ''


def add_damage_lines(cursor, monster_id, spells, grades):
    """Give each spell its 'hits': one line per element, steal, draw and rank, with a cell per monster grade."""
    stats = attack_stats(cursor, monster_id)
    spell_ids = sorted({spell['id'] for spell in spells})
    rows = _rows_by_spell_grade(cursor, spell_ids) if spell_ids else {}
    for spell in spells:
        lines = {}
        for index, grade in enumerate(grades):
            mapping = spell['spell_grades']
            spell_grade = mapping[grade - 1] if 0 < grade <= len(mapping) else None
            seen = {}
            for kind, element, low, high, drawn in rows.get((spell['id'], spell_grade), ()):
                steals = kind == 'steal'
                same = (element, steals, drawn)
                seen[same] = seen.get(same, 0) + 1
                line = lines.setdefault(
                    same + (seen[same],),
                    {'element': ELEMENT_KEYS[element], 'steals': steals, 'drawn': drawn,
                     'base': [ABSENT] * len(grades), 'own': [ABSENT] * len(grades)})
                line['base'][index] = _span(low, high)
                if grade in stats:
                    line['own'][index] = _span(hit_with(stats[grade], element, kind, low),
                                               hit_with(stats[grade], element, kind, high))
        spell['hits'] = [dict(line, first_base=line['base'][0], first_own=line['own'][0],
                              bases=per_grade(line['base']), owns=per_grade(line['own']))
                         for line in lines.values()]
    return bool(stats)
