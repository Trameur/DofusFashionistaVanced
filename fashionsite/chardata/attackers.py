# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The strongest turn of a monster grade on a build, from the game's own dice, characteristics and limits."""

import re
from collections import namedtuple

from chardata.monster_damage import (ATTACK_STATS, CRITICAL_ONLY, NORMAL_ONLY, hit_with,
                                     struck_element)
from chardata.monster_damage import attack_stats as stats_by_grade
from chardata.fight_turns import NEXT_TURN, count_turns, ready_again
from chardata.spell_combo import cast_limit, crit_chance
from chardata.targets import _connect, _table_columns
from chardata.turn_reach import (HIT_REACH, MELEE, MELEE_REACH, MIN_DISTANCE, MIXED, at_reach,
                                 received_at_reach)
from fashionistapulp.combat.mitigation import expected_hit, needs_every_roll
from fashionistapulp.combat.rules import load_rules
from fashionistapulp.combat.target_masks import CONDITION, NEVER, why_it_misses_a_player
from fashionistapulp.dofus_constants import AIR, EARTH, FIRE, NEUTRAL, WATER

TARGET_ELEMENTS = {0: NEUTRAL, 1: EARTH, 2: FIRE, 3: WATER, 4: AIR}
TURN_STATS = ATTACK_STATS + ('action_points', 'critical_hit_bonus', 'critical_damage_bonus')
TURN_BEGIN, TURN_END, LATER_TURN, TRIGGER = 'turn_begin', 'turn_end', 'later_turn', 'trigger'
OWN_TURN = {'TB': TURN_BEGIN, 'TE': TURN_END}
SHARES, RELAYS, SIDES, CONDITIONS = 'shares', 'relays', 'sides', 'conditions'
UNCOUNTED = (SHARES, RELAYS, SIDES, CONDITIONS)
WHOLE_MAP = 63
_STATE_TEST = re.compile(r'HS([=!])(\d+)')
_INNERMOST = re.compile(r'\(([01&|]+)\)')
_READ = re.compile(r'[01](?:[&|][01])*')
_ZONE = re.compile(r'(.)(\d*)(?:,(\d+))?')

Row = namedtuple('Row', 'kind element low high misses when chance zone critical cells repeats',
                 defaults=(None, False))
Spell = namedtuple('Spell', 'id name cost limit cooldown crit criterion relays rows interval critical_spares',
                   defaults=(0, False))
Cast = namedtuple('Cast', 'spell now apart kills drawn cell')
Turn = namedtuple('Turn', 'ap casts needs_state uncounted stats ready', defaults=((),))


def when_it_lands(triggers, delay):
    """None for a hit on cast, else what it waits for."""
    codes = set((triggers or 'I').split('|'))
    if 'I' in codes or codes <= set(OWN_TURN):
        if delay:
            return LATER_TURN
        return None if 'I' in codes else OWN_TURN[min(codes)]
    return TRIGGER


def repeats_each_turn(triggers, duration):
    codes = set((triggers or 'I').split('|'))
    return codes <= set(OWN_TURN) and bool(duration) and (duration > 1 or duration < 0)


def repeating(cast):
    return any(row.repeats and row.kind != 'other' and row.misses is None and row.when in cast.apart
               and distances(row.zone)[0] <= cast.cell <= distances(row.zone)[1]
               for row in cast.spell.rows)


def distances(zone):
    """(nearest, farthest) cell from the aimed one a zone holds."""
    shape, size, inner = _ZONE.match(zone or 'P').groups()
    size, inner = int(size or 0), int(inner or 0)
    if shape in 'aA':
        return 0, WHOLE_MAP
    if shape == 'P':
        return 0, 0
    if shape == 'O':
        return size, size
    if shape in 'Q#':
        return max(inner, 1), size
    return (inner if shape in 'CX+T*G' else 0), size


def cells_between(zone, range_min, range_max):
    """(fewest, most) cells between the caster and a fighter the zone holds, the spell aimed anywhere in its range."""
    nearest, farthest = distances(zone)
    return max(range_min - farthest, nearest - range_max, 0), range_max + farthest


def lands_at(row, reach):
    """Whether the hit can be made at this reach, False when its cells are not known."""
    if row.cells is None:
        return False
    return row.cells[0] <= MELEE_REACH if reach == MELEE else row.cells[1] >= MIN_DISTANCE


def _any_way(text):
    return any('0' not in way for way in text.split('|'))


def meets(criterion, states):
    """Whether a fighter holding these states may cast under this criterion."""
    if not criterion:
        return True
    text = _STATE_TEST.sub(
        lambda test: '%d' % ((int(test.group(2)) in states) == (test.group(1) == '=')), criterion)
    while _INNERMOST.search(text):
        text = _INNERMOST.sub(lambda inner: '%d' % _any_way(inner.group(1)), text)
    return bool(_READ.fullmatch(text)) and _any_way(text)


def read_spells(cursor, game_version, monster_id, grade, stats, language):
    """[Spell] the grade casts, and the states it holds all fight."""
    limits = _table_columns(cursor, 'monster_spell_levels')
    held = ()
    if _table_columns(cursor, 'monster_starting_states'):
        row = cursor.execute('SELECT states FROM monster_starting_states '
                             'WHERE monster_ankama_id = ? AND grade = ?',
                             (monster_id, grade)).fetchone()
        held = tuple(int(state) for state in row[0].split(',')) if row else ()
    cast_at = {}
    for spell_id, mapping in cursor.execute(
            'SELECT spell_ankama_id, grade_mapping FROM monster_spells '
            'WHERE monster_ankama_id = ? ORDER BY position', (monster_id,)):
        grades = [int(part) for part in (mapping or '').split(',') if part.isdigit()]
        if 0 < grade <= len(grades) and grades[grade - 1]:
            cast_at[spell_id] = grades[grade - 1]
    places = ','.join('?' * len(cast_at))
    names = {}
    for spell_id, name in cursor.execute(
            "SELECT spell_ankama_id, name FROM monster_spell_names WHERE language IN ('en', ?) "
            "AND spell_ankama_id IN (%s) ORDER BY language = 'en' DESC" % places,
            [language] + list(cast_at)):
        names[spell_id] = name
    rows = {}
    lasts = 'duration' if 'duration' in _table_columns(cursor, 'monster_spell_damage') else 'NULL'
    for (spell_id, spell_grade, kind, element, low, high, mask, triggers, delay, chance, zone,
         critical, duration) in cursor.execute(
            'SELECT spell_ankama_id, grade, kind, element, dice_num, dice_side, target_mask, '
            'triggers, delay, random, zone, critical, %s FROM monster_spell_damage '
            'WHERE spell_ankama_id IN (%s) ORDER BY spell_ankama_id, position' % (lasts, places),
            list(cast_at)):
        if cast_at[spell_id] == spell_grade:
            rows.setdefault(spell_id, []).append(Row(
                kind, element, low, max(low, high),
                why_it_misses_a_player(mask, monster_id, held),
                when_it_lands(triggers, delay), chance / 100.0 if chance else 1.0, zone, critical,
                repeats=repeats_each_turn(triggers, duration)))
    spells = []
    for (spell_id, spell_grade, cost, range_min, range_max, per_turn, per_target, interval, cooldown,
         crit, criterion, relays, critical_spares) in cursor.execute(
            'SELECT spell_ankama_id, grade, ap_cost, range_min, range_max, max_per_turn, '
            'max_per_target, cast_interval, initial_cooldown, critical_chance, %s FROM monster_spell_levels '
            'WHERE spell_ankama_id IN (%s) ORDER BY spell_ankama_id' % (
                ', '.join(column if column in limits else 'NULL'
                          for column in ('states_criterion', 'relays_damage', 'critical_spares')), places),
            list(cast_at)):
        if cast_at[spell_id] == spell_grade:
            hits = rows.get(spell_id, [])
            if None not in (range_min, range_max):
                hits = [row._replace(cells=cells_between(row.zone, range_min, range_max)) for row in hits]
            spells.append(Spell(
                spell_id, names.get(spell_id) or '#%d' % spell_id, cost or 0,
                cast_limit(per_turn, per_target, interval), max(cooldown or 0, 0),
                crit_chance(crit, {'ch': stats['critical_hit_bonus']}, game_version),
                criterion, bool(relays), hits, max(interval or 0, 0), bool(critical_spares)))
    return spells, frozenset(held)


def mean_hit(stats, row, critical, target, rules):
    """One row's mean damage on the target, through the stages its version's record applies."""
    element = TARGET_ELEMENTS[struck_element(stats, row.element)]
    bonus = stats['critical_damage_bonus'] if critical and row.kind != 'fixed' else 0
    rolls = (range(row.low, row.high + 1) if needs_every_roll(rules) else (row.low, row.high))
    received = (received_at_reach(stats, target)
                if row.when is None and lands_at(row, stats.get(HIT_REACH)) else 0)
    return row.chance * expected_hit(
        [hit_with(stats, row.element, row.kind, roll) + bonus for roll in rolls],
        target.percent_of(element, attacker_is_player=False), rules,
        target.flat_of(element, critical, attacker_is_player=False),
        (100 - received,) if received else ())


def _faces(spell):
    """[(odds, critical, rows)] of a cast, normal then critical."""
    hits = [row for row in spell.rows if row.kind != 'other' and row.misses is None]
    faces = [(1 - spell.crit, False, [row for row in hits if row.critical != CRITICAL_ONLY])]
    if spell.crit:
        # Natural Attack can crit and lists no critical hit: its plain one stands in
        listed = spell.critical_spares or any(row.critical != NORMAL_ONLY for row in spell.rows)
        faces.append((spell.crit, True, [row for row in hits if row.critical != NORMAL_ONLY]
                      if listed else faces[0][2]))
    return faces


def one_cast(spell, stats, target, rules, cell=None):
    """The Cast of a spell from this cell, else from where its rows hit the target hardest, all on one cell."""
    means = [(weight * mean_hit(stats, row, critical, target, rules), row)
             for weight, critical, rows in _faces(spell) for row in rows]
    best = (0.0, 0.0, {}, cell)
    for distance in (sorted({distances(row.zone)[0] for _mean, row in means}) if cell is None else (cell,)):
        now, apart = 0.0, {}
        for mean, row in means:
            nearest, farthest = distances(row.zone)
            if nearest <= distance <= farthest:
                if row.when is None:
                    now += mean
                else:
                    apart[row.when] = apart.get(row.when, 0.0) + mean
        best = max(best, (now, sum(apart.values()), apart, distance), key=lambda each: each[:2])
    landing = [row for _mean, row in means if row.when is None]
    kills = bool(target.hp) and best[3] is not None and all(
        any(row.low >= target.hp and row.chance == 1 and row.when is None
            and distances(row.zone)[0] <= best[3] <= distances(row.zone)[1]
            and mean_hit(stats, row._replace(high=row.low), critical, target, rules) >= target.hp
            for row in rows)
        for odds, critical, rows in _faces(spell) if odds)
    return Cast(spell._replace(limit=1) if kills else spell, best[0],
                {when: mean for when, mean in best[2].items() if mean}, kills,
                any(row.chance < 1 for row in landing), best[3])


def fill_turn(options, ap):
    """{option index: casts} worth the most within the AP; options are (cost, limit or None, worth),
    worth any tuple of whole numbers added and compared in order. A free option is cast to its limit."""
    width = len(options[0][2]) if options else 0
    best = [((0,) * width, ())] * (ap + 1)
    for index, (cost, limit, worth) in enumerate(options):
        if not cost:
            limit = limit or 1
            best = [(tuple(a + limit * b for a, b in zip(total, worth)), counts + ((index, limit),))
                    for total, counts in best]
            continue
        filled = []
        for left in range(ap + 1):
            most = left // cost if limit is None else min(limit, left // cost)
            found = best[left]
            for casts in range(1, most + 1):
                total, counts = best[left - casts * cost]
                total = tuple(a + casts * b for a, b in zip(total, worth))
                if total > found[0]:
                    found = (total, counts + ((index, casts),))
            filled.append(found)
        best = filled
    return dict(best[ap][1])


def _uncounted(spells):
    found = set()
    for spell in spells:
        if spell.relays:
            found.add(RELAYS)
        for row in spell.rows:
            if row.misses == NEVER:
                found.add(SIDES)
            elif row.kind == 'other':
                found.add(SHARES)
            elif row.misses == CONDITION:
                found.add(CONDITIONS)
    return [reason for reason in UNCOUNTED if reason in found]


def _played(ready, ap):
    """[(Cast, times)] worth the most at once, then the most later, within the AP."""
    options = [(cast.spell.cost, cast.spell.limit,
                (round(cast.now * 1000000), round(sum(cast.apart.values()) * 1000000)))
               for cast in ready]
    played = [(ready[index], times) for index, times in fill_turn(options, ap).items()]
    played.sort(key=lambda each: (-each[0].now, -sum(each[0].apart.values()), each[0].spell.name))
    return played


def strongest_turn(spells, held, stats, target, rules):
    """The Turn that deals the most at once to the target, then the most later."""
    ap = max(stats['action_points'], 0)
    within = [spell for spell in spells if spell.cost <= ap]
    castable = [spell for spell in within if meets(spell.criterion, held)]
    hitting = [cast for cast in (one_cast(spell, stats, target, rules) for spell in within)
               if cast.now or cast.apart]
    ready = [cast for cast in hitting if meets(cast.spell.criterion, held)]
    return Turn(ap, _played(ready, ap), [cast.spell.name for cast in hitting if cast not in ready],
                _uncounted(castable), stats, ready)


def shown_total(casts, more=0.0):
    """The panel's total of these casts, plus more."""
    running = more
    for cast, times in casts:
        for _cast in range(times):
            running += cast.now
    return int(round(running))


def turns_to_take(hp, turn):
    """The turns a grade needs to take hp, each the strongest its cooldowns allow, as fight_turns.count_turns."""
    ready_at = {id(cast): cast.spell.cooldown + 1 for cast in turn.ready}

    def play(number):
        played = _played([cast for cast in turn.ready if ready_at[id(cast)] <= number], turn.ap)
        for cast, _times in played:
            ready_at[id(cast)] = ready_again(number, cast.spell.interval)
        return shown_total(played), int(round(sum(
            times * cast.apart.get(when, 0.0) for cast, times in played for when in NEXT_TURN)))

    at_once = sum(times * cast.now for cast, times in turn.casts)
    later = sum(times * sum(cast.apart.values()) for cast, times in _played(
        [cast._replace(now=0.0) for cast in turn.ready], turn.ap))
    return count_turns(hp, play, int(at_once + later) + 2 if turn.casts else 0)


def reached_hits(turn):
    """(whether a hit of the turn can be made at the reach it is read at, the names of the spells played with one that cannot)."""
    reach = turn.stats.get(HIT_REACH)
    landing = [(cast.spell.name, lands_at(row, reach)) for cast, _times in turn.casts
               for _odds, _critical, rows in _faces(cast.spell) for row in rows
               if row.when is None and distances(row.zone)[0] <= cast.cell <= distances(row.zone)[1]]
    return any(lands for _name, lands in landing), list(dict.fromkeys(
        name for name, lands in landing if not lands))


def same_turn(turn, target, rules):
    """The casts of a Turn on another target: as many of each, from the same cells."""
    return [(one_cast(cast.spell, turn.stats, target, rules, cast.cell), times)
            for cast, times in turn.casts]


def outcomes_of(turn, rules):
    """The hits at once of each cast of a Turn, as wearing.let_through reads them, None when a cast draws its hits more than once."""
    def damage(row, critical):
        return lambda target: mean_hit(turn.stats, row._replace(chance=1), critical, target, rules)

    casts = []
    for cast, times in turn.casts:
        outcomes = []
        for odds, critical, rows in _faces(cast.spell):
            other_face = NORMAL_ONLY if critical else CRITICAL_ONLY
            if sum(row.chance for row in cast.spell.rows
                   if row.chance < 1 and row.critical != other_face) > 1.01:
                return None
            here = [row for row in rows if row.when is None
                    and distances(row.zone)[0] <= cast.cell <= distances(row.zone)[1]]
            drawn = [row for row in here if row.chance < 1]
            for one in drawn + [None]:
                chance = 1 - sum(row.chance for row in drawn) if one is None else one.chance
                outcomes.append((odds * chance, [
                    (TARGET_ELEMENTS[struck_element(turn.stats, row.element)], damage(row, critical))
                    for row in here if row.chance == 1 or row is one]))
        casts += [outcomes] * times
    return casts


def knows_monster_spells(game_version):
    """Whether this version's database holds the hits of its monsters."""
    conn = _connect(game_version)
    if conn is None:
        return False
    try:
        return bool(_table_columns(conn.cursor(), 'monster_spell_damage'))
    finally:
        conn.close()


def read_attacker(game_version, monster_id, grade, language='en'):
    """(spells, held states, stats) of a monster grade, None when the game files leave out a term."""
    conn = _connect(game_version)
    if conn is None:
        return None
    try:
        cursor = conn.cursor()
        stats = stats_by_grade(cursor, monster_id, TURN_STATS).get(grade)
        if stats is None or not _table_columns(cursor, 'monster_spell_damage'):
            return None
        return read_spells(cursor, game_version, monster_id, grade, stats, language) + (stats,)
    finally:
        conn.close()


def monster_turn(game_version, monster_id, grade, target, language='en', reach=MIXED):
    """The Turn of a monster grade on a build target fought at this reach, None when the game files leave out a term."""
    attacker = read_attacker(game_version, monster_id, grade, language)
    if attacker is None:
        return None
    spells, held, stats = attacker
    return strongest_turn(spells, held, at_reach(stats, reach, game_version), target, load_rules(game_version))
