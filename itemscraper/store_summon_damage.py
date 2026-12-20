#!/usr/bin/env python3
"""Writes what the summons of the class spells land, read from one version's own client files."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for folder in (ROOT / 'itemscraper', ROOT / 'fashionistapulp'):
    if str(folder) not in sys.path:
        sys.path.append(str(folder))

from fashionistapulp.combat.target_masks import PLAYER_LETTERS, mask_tokens, reaches_a_player  # noqa: E402
from generate_defense_spells import criterion_states  # noqa: E402
from get_spells import BOMB_EFFECT_ID, PLACED_BY_EFFECT, _unwrap_array, effect_id_of  # noqa: E402
from store_monster_grades import grade_fields, summoner_shares  # noqa: E402
from store_monster_spells import (  # noqa: E402
    BEST_ELEMENT, GIVES_STATE, _agree, _is_client_only, _labels, _level_at, _table, damage_kind,
    effects_running_a_spell, parse_grade_mapping, relays_damage, starting_states, strip_display_markup, summon_effects)

VERSIONS = ('dofus3', 'beta')
OUT = ROOT / 'fashionsite' / 'chardata' / 'summon_damage'

SCALING_TEXT = re.compile(r"gains \+(\d+)% of its characteristics per level\..*?"
                          r"only affects the following characteristics:\n((?:\u2022 [^\n]+\n)+)", re.DOTALL)
CHARACTERISTICS = ('strength', 'intelligence', 'chance', 'agility')
POWER = 'percent_damage_bonus'
DAMAGE_STATS = CHARACTERISTICS + (POWER, 'damage_bonus') + tuple(
    '%s_damage_bonus' % element for element in ('earth', 'fire', 'water', 'air', 'neutral'))

KILLS, GIVES_POWER = 141, 138
RUN_BY_THE_CASTER = frozenset((1160, 2960, 2160, 1017))
RUN_BY_THE_TARGET = frozenset((792,))
RUN_BY_THE_SUMMONER = frozenset((2794,))
NOW, TURN_BOUNDS, DEATH = 'I', frozenset(('TB', 'TE')), 'X'
ENEMY, ITSELF, SUMMONER = 'enemy', 'itself', 'summoner'
LETTERS = {ENEMY: PLAYER_LETTERS, ITSELF: frozenset('alsmj'), SUMMONER: frozenset('agh')}
ONE_CELL = 'P'
TEST = re.compile(r'(\*?)([eEvVfF])(\d+)$')
GATE = re.compile(r'\*?[eEvV]\d+$')
FULL_LIFE = 100

RAISES_ITS_DAMAGE = re.compile(
    r'(?<!without )damage(?! received| sustained)|power|critical|strength|intelligence|chance|agility', re.I)
OPENS_THE_TARGET = re.compile(r'damage sustained|damage received|resistance', re.I)
PUSHES = re.compile(r'^Pushes back (?!.*without damage)')

NEEDS_A_STATE, READS_A_LIFE, HITS_FOR_ITS_SUMMONER, HAS_NO_TURN, ONLY_PUSHES, NO_SUCH_GRADE = (
    'needs_a_state', 'reads_a_life', 'hits_for_its_summoner', 'has_no_turn', 'only_pushes', 'no_such_grade')


def stop(where, why):
    raise SystemExit('%s: %s' % (where, why))


def scaling_rule(texts):
    """The % of its own characteristics a summon gains per level of its summoner, as the game states it."""
    found = {match.groups() for match in map(SCALING_TEXT.search, texts.values()) if match}
    if len(found) != 1:
        stop('summon levels', '%d texts state what a summon gains per level' % len(found))
    percent, names = found.pop()
    raised = {name.strip('\u2022 ').lower() for name in names.strip().split('\n')}
    missing = [name for name in CHARACTERISTICS if name not in raised]
    if missing:
        stop('summon levels', 'the game no longer raises %s' % ', '.join(missing))
    return int(percent)


class Reader:
    """One raw folder, read for what its class summons land."""

    def __init__(self, raw_dir):
        self.monsters, self.spells, self.levels, self.effects, self.breeds, self.variants = (
            _table(str(raw_dir / ('%s.json' % name)))
            for name in ('monsters', 'spells', 'spell_levels', 'effects', 'breeds', 'spell_variants'))
        self.texts = _labels(str(raw_dir))['en']
        self.runs = effects_running_a_spell(self.effects, self.texts)
        self.summons = frozenset(summon_effects(self.effects, self.texts)) - {BOMB_EFFECT_ID}
        self.kinds = {}
        for effect_id, effect in self.effects.items():
            kind = damage_kind(effect_id, effect, _agree(self.label(effect_id), True))
            if kind:
                self.kinds[effect_id] = kind

    def label(self, effect_id):
        return self.texts.get(str((self.effects.get(effect_id) or {}).get('descriptionId'))) or ''

    def name(self, record):
        return strip_display_markup(self.texts.get(str(record.get('nameId'))) or '')

    def class_spells(self):
        """{spell id: breed id}, the variants included."""
        spells = {}
        for breed_id, breed in self.breeds.items():
            spells.update(dict.fromkeys(_unwrap_array(breed.get('breedSpellsId')), breed_id))
        for variant in self.variants.values():
            if variant['breedId'] in self.breeds:
                spells.update(dict.fromkeys(_unwrap_array(variant['spellIds']), variant['breedId']))
        return {spell_id: breed for spell_id, breed in spells.items() if spell_id in self.spells}

    def ranks(self, spell_id):
        return [self.levels[level_id] for level_id in _unwrap_array(self.spells[spell_id].get('spellLevels'))
                if level_id in self.levels]

    def level_at(self, row, where):
        child = _level_at(row.get('diceNum'), row.get('diceSide'), self.spells, self.levels)
        if child is None:
            stop(where, 'runs spell %s grade %s, which the dump does not hold'
                 % (row.get('diceNum'), row.get('diceSide')))
        return child


def holds(mask, who, caster, states, monster_id):
    """Whether a row's mask takes `who`, every fighter at full life and in the states {fighter: states} gives."""
    tokens = mask_tokens(mask)
    if not LETTERS[who] & set(tokens) and not (who == caster and 'C' in tokens):
        return False
    named = []
    for token in tokens:
        test = TEST.match(token)
        if test is None:
            continue
        of_the_caster, letter, number = test.group(1), test.group(2), int(test.group(3))
        if letter in 'eE':
            met = (number in states[caster if of_the_caster else who]) == (letter == 'E')
        elif letter in 'vV':
            met = (FULL_LIFE < number) == (letter == 'V')
        else:
            same = who == ITSELF and number == monster_id
            if letter == 'F':
                named.append(same)
                continue
            met = not same
        if not met:
            return False
    return not named or any(named)


class Summon:
    """One monster at one grade, as a class spell brings it."""

    def __init__(self, reader, monster, grade, where):
        self.reader, self.monster, self.grade, self.where = reader, monster, grade, where
        self.start = reader.levels.get(grade.get('startingSpellId'))
        self.states = frozenset(starting_states(self.start, reader.runs, reader.spells, reader.levels)
                                if self.start else ())

    def attack_levels(self):
        position = [each['grade'] for each in _unwrap_array(self.monster['grades'])].index(self.grade['grade'])
        mappings = _unwrap_array(self.monster['spellGrades'])
        for index, spell_id in enumerate(_unwrap_array(self.monster['spells'])):
            if spell_id not in self.reader.spells:
                continue
            grades = parse_grade_mapping(mappings[index])
            level = _level_at(spell_id, grades[position] if position < len(grades) else None,
                              self.reader.spells, self.reader.levels)
            if level is None:
                stop(self.where, 'spell %s of monster %s has no grade for it' % (spell_id, self.monster['id']))
            yield spell_id, level

    def opened(self, level):
        sides = criterion_states(level.get('statesCriterion'))
        if sides is None:
            stop(self.where, 'cannot read the criterion %r' % level.get('statesCriterion'))
        return any(needed <= self.states and not forbidden & self.states for needed, forbidden in sides)

    def steps(self, level, caster=ITSELF, on=ENEMY, trigger=NOW, seen=frozenset()):
        """What one cast does, in order: ('hit', caster, element, low, high), ('power', amount), ('dies',) and
        ('life', label) for a hit that reads a life."""
        where = '%s, %s of monster %s' % (self.where, self.reader.name(self.reader.spells[level['spellId']]),
                                          self.monster['id'])
        rows = [row for row in _unwrap_array(level['effects']) if not _is_client_only(row)]
        for row in rows:
            effect_id, triggers = effect_id_of(row), set((row.get('triggers') or '').split('|'))
            kind = self.reader.kinds.get(effect_id)
            runs = effect_id in self.reader.runs or effect_id in PLACED_BY_EFFECT and effect_id != BOMB_EFFECT_ID
            if trigger == DEATH and not seen:
                if DEATH not in triggers:
                    continue
            elif NOW not in triggers and not (TURN_BOUNDS & triggers and (kind or runs) and on == ENEMY):
                continue
            reached = self._reached(row, caster, on)
            if not reached:
                continue
            if kind:
                if ENEMY not in reached:
                    continue
                if row.get('delay') or row.get('random'):
                    stop(where, 'a hit that waits or is drawn')
                if kind not in ('damage', 'steal'):
                    yield ('life', effect_id)
                else:
                    element = self.reader.effects[effect_id].get('elementId')
                    yield ('hit', caster, element if element in range(5) else BEST_ELEMENT,
                           row['diceNum'], max(row['diceNum'], row['diceSide']))
            elif runs:
                done = list(self._run(row, effect_id, reached, caster, on, seen, where))
                if not row.get('delay'):
                    yield from done
                elif any(step[0] in ('hit', 'life') for step in done):
                    stop(where, 'a hit that waits or is drawn')
            elif row.get('delay'):
                continue
            elif effect_id == KILLS:
                if ITSELF in reached:
                    yield ('dies',)
            elif effect_id == GIVES_POWER:
                if ITSELF in reached:
                    yield ('power', row['diceNum'])
            elif effect_id == GIVES_STATE:
                yield from (('state', who, row['value']) for who in reached)
            elif (ITSELF in reached and RAISES_ITS_DAMAGE.search(self.reader.label(effect_id))
                  or ENEMY in reached and OPENS_THE_TARGET.search(self.reader.label(effect_id))):
                yield ('unread', effect_id)
            elif ENEMY in reached and PUSHES.search(self.reader.label(effect_id)):
                yield ('push',)

    def _reached(self, row, caster, on):
        states = {ENEMY: frozenset(), ITSELF: self.states, SUMMONER: frozenset()}
        tokens = set(mask_tokens(row.get('targetMask')))
        zone = row.get('zoneDescr') or {}
        one_cell = not zone.get('shape') or chr(zone['shape']) == ONE_CELL
        return [who for who in (ENEMY, ITSELF, SUMMONER)
                if (who == on or who == caster and 'C' in tokens or who != caster and not one_cell)
                and holds(row.get('targetMask'), who, caster, states, self.monster['id'])]

    def _run(self, row, effect_id, reached, caster, on, seen, where):
        child = self.reader.level_at(row, where)
        if child['id'] in seen:
            return
        seen = seen | {child['id']}
        if effect_id in RUN_BY_THE_CASTER or effect_id in PLACED_BY_EFFECT:
            for who in reached:
                yield from self.steps(child, caster, who, seen=seen)
        elif effect_id in RUN_BY_THE_TARGET:
            for who in reached:
                if who != ENEMY:
                    yield from self.steps(child, who, who, seen=seen)
        elif effect_id in RUN_BY_THE_SUMMONER:
            for who in reached:
                yield from self.steps(child, who, on, seen=seen)
        else:
            stop(where, 'runs a spell through effect %s' % effect_id)

    def _hits_somehow(self):
        return any(relays_damage(level, self.reader.kinds, self.reader.runs, self.reader.spells, self.reader.levels)
                   or any(self.reader.kinds.get(effect_id_of(row)) and not _is_client_only(row)
                          and reaches_a_player(row.get('targetMask')) for row in _unwrap_array(level['effects']))
                   for level in [level for _spell_id, level in self.attack_levels()] + [self.start] * bool(self.start))

    def _tested_states(self):
        """The states a hit or the criterion of an attack asks about, in every spell the attacks run."""
        tested, seen = set(), set()
        waiting = [level for _spell_id, level in self.attack_levels()]
        for level in waiting:
            tested.update(int(state) for state in re.findall(r'HS[=!](\d+)', level.get('statesCriterion') or ''))
        while waiting:
            level = waiting.pop()
            if level['id'] in seen:
                continue
            seen.add(level['id'])
            for row in _unwrap_array(level['effects']):
                effect_id = effect_id_of(row)
                if _is_client_only(row):
                    continue
                if self.reader.kinds.get(effect_id):
                    tested.update(int(state) for state in re.findall(r'[eE](\d+)', row.get('targetMask') or ''))
                elif effect_id in self.reader.runs:
                    waiting.append(self.reader.level_at(row, self.where))
        return tested

    def _cast(self, spell_id, level):
        """One castable attack, None when it lands nothing and raises nothing."""
        steps, rows, dies = list(self.steps(level)), [], False
        if ('dies',) in steps and self.start:
            steps += self.steps(self.start, trigger=DEATH)
        for step in steps:
            if step[0] == 'hit':
                rows.append({'element': step[2], 'min': step[3], 'max': step[4]})
            elif step[0] == 'power' and not dies:
                rows.append({'power': step[1]})
            elif step[0] == 'unread' and not dies:
                stop(self.where, 'cannot price effect %s (%s) of spell %s'
                     % (step[1], strip_display_markup(self.reader.label(step[1])), spell_id))
            dies = dies or step[0] == 'dies'
        given = {step[2] for step in steps if step[0] == 'state'}
        if rows and given & self._tested_states():
            stop(self.where, 'spell %s gives a state its hits ask about' % spell_id)
        if not level['apCost'] and not level['maxCastPerTurn'] and not level['maxCastPerTarget']:
            stop(self.where, 'spell %s is free and has no limit' % spell_id)
        cast = self._limits(spell_id, level, rows)
        if dies:
            cast['dies'] = True
        if any('power' in row for row in rows):
            cast['stack'] = level['maxStack']
        return cast if rows else None

    def _hits_whatever_the_states(self, level, caster=ITSELF, on=ENEMY, gates=(), seen=frozenset()):
        """(what its path asks, step) for each hit a spell could land, and each effect that could raise one."""
        where = '%s, spell %s' % (self.where, level['spellId'])
        for row in _unwrap_array(level['effects']):
            if _is_client_only(row):
                continue
            tokens = mask_tokens(row.get('targetMask'))
            asked = gates + tuple(token for token in tokens if GATE.match(token))
            reached = self._reached(dict(row, targetMask=','.join(
                token for token in tokens if not GATE.match(token))), caster, on)
            effect_id = effect_id_of(row)
            kind = self.reader.kinds.get(effect_id)
            if kind:
                if ENEMY in reached:
                    element = self.reader.effects[effect_id].get('elementId')
                    yield (asked, ('hit', caster, element if element in range(5) else BEST_ELEMENT, row['diceNum'],
                                   max(row['diceNum'], row['diceSide']))
                           if kind in ('damage', 'steal') else ('life', effect_id))
            elif effect_id in self.reader.runs or effect_id in PLACED_BY_EFFECT and effect_id != BOMB_EFFECT_ID:
                child = self.reader.level_at(row, where)
                if child['id'] in seen:
                    continue
                for who in reached:
                    turned = who != ENEMY and effect_id in RUN_BY_THE_TARGET
                    if who == ENEMY and effect_id in RUN_BY_THE_TARGET:
                        continue
                    given = who if turned or effect_id in RUN_BY_THE_SUMMONER else caster
                    yield from self._hits_whatever_the_states(
                        child, given, on if effect_id in RUN_BY_THE_SUMMONER else who, asked, seen | {child['id']})
            elif ITSELF in reached and RAISES_ITS_DAMAGE.search(self.reader.label(effect_id)):
                yield (asked, ('raise', effect_id))

    def highest(self):
        """The most an unsettled summon can land: each attack in the state that makes it hit the hardest, or the hits
        of its own spell when it has no turn. None when a life or an effect that raises its hits decides."""
        if self.grade['actionPoints']:
            levels = list(self.attack_levels())
        else:
            levels = [(self.start['spellId'], self.start)] if self.start else []
        casts, own, raised = [], False, False
        for spell_id, level in levels:
            by_gate = {}
            for asked, step in self._hits_whatever_the_states(level):
                if step[0] == 'life':
                    return None
                raised = raised or step[0] == 'raise'
                if step[0] == 'hit':
                    own = own or step[1] == ITSELF
                    row = {'element': step[2], 'min': step[3], 'max': step[4]}
                    by_gate.setdefault(asked, []).append(row if step[1] == ITSELF else dict(row, by=SUMMONER))
            if by_gate:
                rows = max(by_gate.values(), key=lambda rows: sum(row['min'] + row['max'] for row in rows))
                casts.append(self._limits(spell_id, level, rows) if self.grade['actionPoints'] else {
                    'spell': spell_id, 'ap': 0, 'per_turn': 1, 'per_target': 0, 'cooldown': 0, 'rows': rows})
        return self._fighter(casts) if casts and not (own and raised) else None

    @staticmethod
    def _limits(spell_id, level, rows):
        return {'spell': spell_id, 'ap': level['apCost'], 'per_turn': level['maxCastPerTurn'],
                'per_target': level['maxCastPerTarget'], 'cooldown': level['minCastInterval'], 'rows': rows}

    def _fighter(self, casts):
        fields = grade_fields(self.monster['id'], self.grade)
        summoner_shares(self.grade, fields)  # raises on a share the client gains
        bonus = self.grade['bonusCharacteristics']
        return {'ap': self.grade['actionPoints'],
                'stats': {name: self.grade[fields[name]] for name in DAMAGE_STATS if self.grade[fields[name]]},
                'summoner_shares': {name: bonus[fields[name]] for name in DAMAGE_STATS if bonus.get(fields[name])},
                'casts': casts}

    def record(self):
        """What the data file holds of it, None when it never hits nor pushes."""
        grade = self.grade
        out = {'monster': self.monster['id'], 'monster_name': self.reader.name(self.monster)}
        opened = [(spell_id, level) for spell_id, level in self.attack_levels() if self.opened(level)]
        steps = [step for _spell_id, level in opened for step in self.steps(level)]
        hits = [step for step in steps if step[0] == 'hit']
        if any(step[0] == 'life' for step in steps):
            return dict(out, unknown=READS_A_LIFE)
        if any(step[1] != ITSELF for step in hits):
            return dict(out, unknown=HITS_FOR_ITS_SUMMONER)
        if not hits and not (('dies',) in steps and self.start and any(
                step[0] == 'hit' for step in self.steps(self.start, trigger=DEATH))):
            if self._hits_somehow():
                highest = self.highest()
                return dict(out, unknown=NEEDS_A_STATE if grade['actionPoints'] else HAS_NO_TURN,
                            **({'highest': highest} if highest else {}))
            return dict(out, unknown=ONLY_PUSHES) if ('push',) in steps else None
        raised = [step for step in (self.steps(self.start, on=ITSELF) if self.start else ())
                  if step[0] in ('hit', 'life', 'power', 'unread')]
        if raised:
            stop(self.where, 'the starting spell of monster %s does %s' % (self.monster['id'], raised))
        return dict(out, **self._fighter([cast for cast in (self._cast(*each) for each in opened) if cast]))


def summon_of_a_rank(reader, spell_id, rank):
    """What the summon of one rank of a class spell lands, None when the spell summons nothing that hits."""
    where = '%s (%s)' % (reader.name(reader.spells[spell_id]), spell_id)
    records = []
    for row in _unwrap_array(rank['effects']):
        if effect_id_of(row) not in reader.summons or _is_client_only(row) or row.get('delay'):
            continue
        monster = reader.monsters.get(row['diceNum'])
        if monster is None:
            stop(where, 'summons monster %s, which the dump does not hold' % row['diceNum'])
        grades = _unwrap_array(monster['grades'])
        asked = [grade for grade in grades if grade['grade'] == row['diceSide']]
        if not asked and len(grades) == 1:
            asked = grades
        record = Summon(reader, monster, (asked or grades[-1:])[0], where).record()
        if record and not asked:
            record = {key: record[key] for key in ('monster', 'monster_name')}
            record['unknown'] = NO_SUCH_GRADE
        if record and record not in records:
            records.append(record)
    if len(records) > 1:
        stop(where, 'summons several monsters that hit, %s' % [record['monster'] for record in records])
    return records[0] if records else None


def build(raw_dir, version, tag):
    reader = Reader(Path(raw_dir))
    table = {'version': version, 'tag': tag, 'percent_per_level': scaling_rule(reader.texts), 'spells': {}}
    for spell_id in sorted(reader.class_spells()):
        ranks = []
        for rank in reader.ranks(spell_id):
            summon = summon_of_a_rank(reader, spell_id, rank)
            if summon:
                ranks.append({'level': rank['minPlayerLevel'], 'ap': rank['apCost'], 'summon': summon})
        if ranks:
            table['spells'][str(spell_id)] = {'name': reader.name(reader.spells[spell_id]), 'ranks': ranks}
    if not table['spells']:
        stop(version, 'no class spell of %s summons anything that hits' % raw_dir)
    return table


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game-version', choices=VERSIONS, required=True)
    parser.add_argument('--tag', required=True, help='raw folder to read')
    parser.add_argument('--raw-dir', type=Path, help='the folder itself, itemscraper/raw/<tag> when left out')
    parser.add_argument('--out', type=Path, default=OUT)
    args = parser.parse_args(argv)
    path = args.out / ('%s.json' % args.game_version)
    try:
        table = build(args.raw_dir or ROOT / 'itemscraper' / 'raw' / args.tag, args.game_version, args.tag)
    except SystemExit as reason:
        if not path.exists():
            raise
        # Only the weight tuner reads the file: a summon it cannot price must not undo a game update
        print('Attention: the summon damage of %s is not updated, %s' % (args.game_version, reason))
        return 0
    args.out.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as handle:
        json.dump(table, handle, ensure_ascii=False, indent=1, sort_keys=True)
        handle.write('\n')
    last = [spell['ranks'][-1]['summon'] for spell in table['spells'].values()]
    print('%s %s: %d summoning spells, %d with numbers, %d unknown' % (
        args.game_version, args.tag, len(last), sum('casts' in summon for summon in last),
        sum('unknown' in summon for summon in last)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
