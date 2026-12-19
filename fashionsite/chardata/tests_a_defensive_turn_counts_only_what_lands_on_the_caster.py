# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The defensive turn sums the heals and shields its caster gets at once, lists the rest apart, and equals brute force."""
import itertools
import random
from contextlib import nullcontext
from unittest import mock

from django.test import SimpleTestCase

from chardata import defense_turn
from chardata.spell_combo import cast_limit
from chardata.spell_modifiers import SpellModifier
from fashionistapulp.combat import rules as combat_rules
from fashionistapulp.combat.rules import load_rules
from fashionistapulp.game_versions import main_game

STATS = {'str': 137, 'int': 311, 'cha': 64, 'agi': 22, 'heals': 23, 'finalheals': 0, 'ch': 17,
         'hp': 3187, 'pow': 400, 'dam': 50, 'cridam': 30, 'perspedam': 25, 'final': 40}
LEVEL = 187
CLASS = 'Invented'
HEAL = {'kind': 'heal', 'effect_id': 108, 'min': 21, 'max': 24, 'element': 'fire'}
SHIELD = {'kind': 'shield_percent_level', 'effect_id': 1020, 'min': 130, 'max': 130, 'duration': 2}


FIRST = 9000000


def unknown_steal_share():
    return mock.patch.object(defense_turn, '_rules_and_steal_share', lambda version: (load_rules(version), None))


def _entry(number, rows, cost=3, aims=('self',), critical=None, crit=0, per_turn=0, per_target=0,
           cooldown=0, opens=None, gives=(), takes=(), marks=(), gated=None, side='self', strips=(),
           raises=(), lasts=-1, back=0, back_unless=(), growth=0, locks=()):
    """An invented spell; gated is {state of side: the rows it lands instead while that state stands}, back the AP it gives back unless one of these states stands."""
    if len(gated or {}) > 1:
        raise ValueError('one gate a spell')
    spell_id = FIRST + number

    def part(found):
        ops = [[[], [], 'take', ['self', [state]]] for state in takes]
        ops += [[[], [], 'strip', FIRST + other] for other in strips]
        ops += [[[], [], 'lock', FIRST + other] for other in locks]
        ops += [[[], [], 'give', [who, state, lasts]] for who, states in (('self', gives), ('enemy', marks))
                for state in states]
        ops += [[[], [], 'raise', dict({'by': spell_id, 'place': place}, **boost)] for place, boost in enumerate(raises)]
        for asked, landed in found:
            ops += [[asked if side == 'self' else [], asked if side == 'enemy' else [], 'row',
                     dict(row, by=spell_id, place=place) if row['kind'].startswith('shield') else row]
                    for place, row in enumerate(landed) if row.get('apart') in (None, 'steal')]
        return ops + ([[[-state for state in back_unless], [], 'ap', back]] if back else [])

    parts = [part([([-state for state in gated or ()], rows)]
                  + [([state], others) for state, others in (gated or {}).items()])]
    face = {'normal': rows, 'cast': [0]}
    if critical:
        parts.append(part([([], critical)]))
        face.update(critical=critical, cast=[0, 1])
    entry = {'spell_id': spell_id, 'name': 'Invented %d' % number, 'levels': [1],
             'casting': {'ap': [cost], 'per_turn': [per_turn], 'per_target': [per_target],
                         'cooldown': [cooldown], 'crit': [crit], 'ap_growth': [growth]},
             'rows': [{aim: face for aim in aims}], 'parts': parts,
             'invented': dict(rows=rows, critical=critical, gives=set(gives), takes=set(takes),
                              marks=set(marks), gated=gated or {}, side=side, strips=strips, raises=raises,
                              lasts=lasts, back=back, back_unless=set(back_unless),
                              locks={'Invented %d' % other for other in locks})}
    if opens:
        entry['opens'] = [opens]
    return entry


def _begun(entries):
    """The same entries, each naming the states it needs and no cast of these gives from nothing."""
    stands, before = set(), None
    while stands != before:
        before = set(stands)
        for entry in entries:
            if any(set(needs) <= before for needs, _forbids in (entry.get('opens') or [[[[], []]]])[0] or ()):
                stands |= entry['invented']['gives']
    for entry in entries:
        needed = {state for needs, _forbids in (entry.get('opens') or [[]])[0] or () for state in needs} - stands
        entry.pop('begins_in', None)
        if needed:
            entry['begins_in'] = sorted(needed)
    return entries


class _Invented(SimpleTestCase):

    def turn(self, entries, ap=12, stats=STATS, version='dofus3', **options):
        with mock.patch.object(defense_turn, 'defense_rows', return_value={CLASS: _begun(entries)}):
            return defense_turn.best_defensive_turn(stats, CLASS, LEVEL, version, ap, **options)


class OnlyTheCastersOwnPointsAreSummedTest(_Invented):

    def test_an_ally_heal_stays_outside_the_total_and_is_listed(self):
        alone = self.turn([_entry(1, [SHIELD], per_turn=1)])
        both = self.turn([_entry(1, [SHIELD], per_turn=1),
                          _entry(2, [dict(HEAL, apart='ally')], aims=('enemy',))])
        self.assertEqual((0, 243), (alone['hp'], alone['shield']))
        self.assertEqual((alone['hp'], alone['shield']), (both['hp'], both['shield']))
        self.assertEqual([('Invented 2', 'ally')],
                         [(row['spell'], row['group']) for row in both['apart']])
        self.assertGreater(both['apart'][0]['hp'], 0)

    def test_a_row_only_an_enemy_or_a_summon_gets_never_counts(self):
        for reason in ('enemy', 'summon'):
            with self.subTest(reason=reason):
                turn = self.turn([_entry(1, [dict(HEAL, apart=reason), dict(SHIELD, apart=reason)],
                                         aims=('self', 'enemy'))])
                self.assertEqual((0, 0, []), (turn['hp'], turn['shield'], turn['casts']))
                self.assertEqual({reason: 2}, turn['left_out'])

    def test_later_random_and_lasting_rows_are_listed_in_their_own_group(self):
        rows = [dict(HEAL, apart='later'), dict(HEAL, apart='random'), dict(HEAL, apart='state'),
                {'kind': 'steal', 'effect_id': 94, 'min': 10, 'max': 12, 'element': 'fire',
                 'apart': 'steal'},
                {'kind': 'vitality_percent', 'effect_id': 1078, 'min': 25, 'max': 25, 'duration': 3},
                {'kind': 'resist_percent', 'effect_id': 1076, 'min': 15, 'max': 15, 'duration': 2},
                {'kind': 'heal_transfer', 'effect_id': 90, 'min': 10, 'max': 10}]
        with unknown_steal_share():
            turn = self.turn([_entry(1, rows)])
        self.assertEqual((0, 0), (turn['hp'], turn['shield']))
        self.assertEqual(['later', 'chance', 'conditional', 'steal', 'vitality', 'protection',
                          'transfer'], [row['group'] for row in turn['apart']])

    def test_hp_and_shield_are_two_parts_that_add_up_over_the_casts(self):
        turn = self.turn([_entry(1, [HEAL], cost=4, per_turn=2), _entry(2, [SHIELD], cost=3, per_turn=1)], ap=12)
        self.assertGreater(turn['hp'], 0)
        self.assertGreater(turn['shield'], 0)
        for part in ('hp', 'shield'):
            self.assertAlmostEqual(turn[part], sum(cast[part] for cast in turn['casts']))


class TheRulesOfACastBoundTheTurnTest(_Invented):

    def test_a_shield_counts_no_more_often_than_its_stack(self):
        for stack, counted in ((1, 1), (2, 2), (None, 4)):
            with self.subTest(stack=stack):
                row = dict(SHIELD, stack=stack) if stack else SHIELD
                self.assertEqual(243 * counted, self.turn([_entry(1, [row])])['shield'])

    def test_a_row_its_own_state_stops_counts_once(self):
        turn = self.turn([_entry(1, [SHIELD], gives=[900], gated={900: []})])
        self.assertEqual(243, turn['shield'])

    def test_a_cast_gives_the_state_another_forbids(self):
        turn = self.turn([_entry(1, [SHIELD], per_turn=1, gives=[7]),
                          _entry(2, [SHIELD], per_turn=1, opens=[[[], [7]]])])
        self.assertEqual(['Invented 2', 'Invented 1'], [cast['spell'] for cast in turn['casts']])
        both = self.turn([_entry(1, [SHIELD], per_turn=1, gives=[7], opens=[[[], [8]]]),
                          _entry(2, [SHIELD], per_turn=1, gives=[8], opens=[[[], [7]]])])
        self.assertEqual(1, len(both['casts']))

    def test_no_heal_follows_a_cast_that_makes_the_caster_unhealable(self):
        entries = [_entry(1, [HEAL], per_turn=1, gives=[76]), _entry(2, [HEAL], per_turn=1),
                   _entry(3, [SHIELD], per_turn=1)]
        with mock.patch.object(defense_turn, 'incurable_states', return_value=frozenset((76,))):
            casts = [cast['spell'] for cast in self.turn(entries)['casts']]
            self.assertEqual(3, len(casts))
            self.assertLess(casts.index('Invented 2'), casts.index('Invented 1'))
            entries[1] = _entry(2, [HEAL], per_turn=1, gives=[76])
            self.assertEqual(2, len(self.turn(entries)['casts']))
        for version in defense_turn.VERSIONS:
            with self.subTest(version=version):
                if main_game(version) == 'retro':
                    self.assertEqual(frozenset(), defense_turn.incurable_states(version))
                else:
                    self.assertIn(76, defense_turn.incurable_states(version))

    def test_the_search_equals_brute_force_on_small_cases(self):
        draw = random.Random(5)
        for case in range(700):
            entries = []
            for number in range(draw.randint(2, 5)):
                rows = [draw.choice((dict(HEAL, min=draw.randint(5, 30), max=draw.randint(31, 44)),
                                     dict(SHIELD, min=percent, max=percent),
                                     dict(SHIELD, min=percent, max=percent, stack=draw.randint(1, 2)),
                                     dict(HEAL, apart='ally')))
                        for percent in (draw.randint(20, 300), draw.randint(20, 300))]
                if draw.random() < 0.3:
                    rows = []
                side = draw.choice(('self', 'self', 'enemy'))
                entries.append(_entry(
                    number, rows, cost=draw.randint(2, 5), per_turn=draw.choice((0, 1, 2)),
                    per_target=draw.choice((0, 1, 2)), cooldown=draw.choice((0, 0, 3)),
                    critical=draw.choice((None, [dict(SHIELD, min=310, max=310)])) if rows else None,
                    crit=15, opens=draw.choice((None, None, [[[], [1]]], [[[1], []]], [[[1], []], [[2], [1]]])),
                    gives=draw.choice(((), (), (1,), (2,), (1, 2))), takes=draw.choice(((), (), (1,))),
                    marks=draw.choice(((), (5,))),
                    gated=draw.choice((None, {1: [dict(SHIELD, min=400, max=400)]}, {2: rows[:1]}))
                    if side == 'self' else {5: [dict(SHIELD, min=400, max=400)]}, side=side,
                    strips=draw.choice(((), (), (0,), (1,), (number,))),
                    raises=draw.choice(((), (), ({'stat': 'int', 'min': 90, 'max': 90},),
                                        ({'stat': 'finalheals', 'min': 10, 'max': 20, 'stack': 1},))),
                    lasts=draw.choice((-1, -1, 2, 1)), growth=draw.choice((0, 0, 0, 1))))
            ap = draw.randint(5, 11)
            stats = dict(STATS, hp=draw.choice((150, 400, 3187)))
            with self.subTest(case=case):
                turn = self.turn(entries, ap=ap, stats=stats)
                self.assertAlmostEqual(self._brute_force(entries, ap, stats),
                                       turn['hp'] + turn['shield'], places=6)

    def test_the_search_equals_brute_force_when_casts_give_ap_back_and_raise_base_heals(self):
        draw = random.Random(11)
        gave = raised = 0
        for case in range(500):
            entries = []
            for number in range(draw.randint(3, 5)):
                heal = dict(HEAL, min=draw.randint(5, 30), max=draw.randint(31, 44),
                            base='base_heals_%d' % (FIRST + number))
                percent = draw.randint(20, 300)
                cost = draw.randint(1, 5)
                entries.append(_entry(
                    number, draw.choice(([], [heal], [dict(SHIELD, min=percent, max=percent)],
                                         [heal, dict(SHIELD, min=percent, max=percent, stack=1)])),
                    cost=cost, per_turn=draw.choice((1, 1, 2)), gives=draw.choice(((), (), (1,), (2,))),
                    takes=draw.choice(((), (), (1,))), opens=draw.choice((None, None, None, [[[], [1]]], [[[1], []]])),
                    back=draw.choice((0, 0, 1, 2, cost)), back_unless=draw.choice(((), (), (1,), (2,))),
                    strips=draw.choice(((), (), (), (0,), (1,))), lasts=draw.choice((-1, 2, 1)),
                    raises=draw.choice(((), (), ({'stat': 'ap', 'min': 1, 'max': 1, 'stack': 1},),
                                        ({'stat': 'ap', 'min': 2, 'max': 2},),
                                        ({'stat': 'heals', 'min': 30, 'max': 30, 'stack': 2, 'by': 1, 'place': 0},),
                                        tuple({'stat': 'base_heals_%d' % (FIRST + other), 'min': 9, 'max': 9,
                                               'stack': draw.choice((1, 2))} for other in range(3))))))
            ap = draw.randint(3, 8)
            stats = dict(STATS, hp=draw.choice((400, 3187, 3187)))
            bounds = {name: draw.choice((0, getattr(defense_turn, name)))
                      for name in ('MOST_STANDINGS', 'MOST_STATES_TRIED', 'MOST_RAISERS')}
            with self.subTest(case=case, **bounds), mock.patch.multiple(defense_turn, **bounds):
                turn = self.turn(entries, ap=ap, stats=stats)
                gave += turn['ap_back'] > 0
                raised += sum(cast['hp'] for cast in turn['casts']) > 0
                self.assertAlmostEqual(self._brute_force(entries, ap, stats),
                                       turn['hp'] + turn['shield'], places=6)
        self.assertGreater(min(gave, raised), 100)

    def test_the_search_equals_brute_force_when_casts_lock_other_spells(self):
        draw = random.Random(11)
        changed = 0
        for case in range(300):
            entries = []
            for number in range(draw.randint(3, 5)):
                percent = draw.randint(20, 300)
                entries.append(_entry(
                    number, draw.choice(([], [dict(SHIELD, min=percent, max=percent)], [HEAL])),
                    cost=draw.randint(1, 4), per_turn=draw.choice((0, 1, 2)),
                    opens=draw.choice((None, None, [[[1], []]], [[[2], []]])),
                    gives=draw.choice(((), (1,), (2,))), takes=draw.choice(((), (), (1,), (2,))),
                    gated=draw.choice((None, {1: [dict(SHIELD, min=400, max=400)]})),
                    raises=draw.choice(((), (), ({'stat': 'int', 'min': 90, 'max': 90},))),
                    lasts=draw.choice((-1, 1)), locks=draw.sample(range(5), draw.choice((0, 1, 2)))))
            ap = draw.randint(5, 10)
            with self.subTest(case=case):
                turn = self.turn(entries, ap=ap)
                self.assertAlmostEqual(self._brute_force(entries, ap, STATS), turn['hp'] + turn['shield'], places=6)
            free = [dict(entry, parts=[[op for op in part if op[2] != 'lock'] for part in entry['parts']])
                    for entry in entries]
            with mock.patch.object(defense_turn, 'defense_rows', return_value={CLASS: free}):
                unlocked = defense_turn.best_defensive_turn(STATS, CLASS, LEVEL, 'dofus3', ap)
            changed += unlocked['hp'] + unlocked['shield'] > turn['hp'] + turn['shield'] + 1e-6
        self.assertGreater(changed, 30)

    def _brute_force(self, entries, ap, stats):
        by_name = {entry['name']: entry for entry in entries}
        limits = {name: cast_limit(casting['per_turn'][0], casting['per_target'][0], casting['cooldown'][0])
                  for name, entry in by_name.items() for casting in [entry['casting']]}
        # A cast that does nothing for the turn is no reason to take a state for granted
        with mock.patch.object(defense_turn, 'defense_rows', return_value={CLASS: entries}):
            reasons = {spell.name for spell in defense_turn._useful(
                defense_turn._class_casts(CLASS, LEVEL, 'dofus3'), defense_turn.incurable_states('dofus3'))}
        best = 0.0

        def ap_of(boosts):
            return sum(amount * times for (_by, stat, amount, _stack), times in boosts.items() if stat == 'ap')

        def given_back(spell, known):
            return 0 if spell['back_unless'] & known else spell['back']

        def ways_in(entry, held):
            return [set(needs) for needs, forbids in (entry.get('opens') or [[[[], []]]])[0]
                    if set(needs) <= held and not set(forbids) & held]

        def points(rows, now, before):
            worth = [(0, 0) if row.get('apart') or row.get('stack') and before.get(place, 0) >= row['stack']
                     else defense_turn.row_worth(row, now, LEVEL, 'dofus3') for place, row in enumerate(rows)]
            return sum(hp for hp, _shield in worth), [shield for _hp, shield in worth]

        def walk(left, casts, known, assumed, marks, healed, total, shields, stacks, boosts, locked):
            nonlocal best
            if not assumed:
                best = max(best, total)
            for name, entry in by_name.items():
                cost = entry['casting']['ap'][0] + entry['casting']['ap_growth'][0] * casts.count(name)
                spell = entry['invented']
                if (cost > left or limits[name] and casts.count(name) >= limits[name]
                        or name in locked or not ways_in(entry, known)):
                    continue
                used = name in reasons and any(needs & assumed for needs in ways_in(entry, known)) and not any(
                    not needs & assumed for needs in ways_in(entry, known))
                rows = spell['rows']
                for state, others in spell['gated'].items():
                    if state in (known if spell['side'] == 'self' else marks):
                        rows = others
                gone = {'Invented %d' % number for number in spell['strips']}
                now = dict(stats)
                for (_by, stat, amount, _stack), times in boosts.items():
                    now[stat] = now.get(stat, 0) + amount * times
                before = {} if name in gone else stacks.get(name, {})
                hp, landed = points(rows, now, before)
                if spell['critical']:
                    odds = (entry['casting']['crit'][0] + stats['ch']) / 100.0
                    crit_hp, crit_landed = points(spell['critical'], now, before)
                    hp += (crit_hp - hp) * odds
                    shield = sum(landed) + (sum(crit_landed) - sum(landed)) * odds
                else:
                    shield = sum(landed)
                hp = min(hp, stats['hp'] - healed)
                kept = {by: worth for by, worth in shields.items() if by not in gone}
                lost = sum(shields.values()) - sum(kept.values())
                kept[name] = kept.get(name, 0) + shield
                piled = {by: found for by, found in stacks.items() if by not in gone}
                piled[name] = dict(piled.get(name, {}))
                for place, (row, worth) in enumerate(zip(rows, landed)):
                    if worth and row.get('stack'):
                        piled[name][place] = piled[name].get(place, 0) + 1
                raised = {key: times for key, times in boosts.items() if key[0] not in gone}
                for boost in spell['raises']:
                    key = boost.get('by', name), boost['stat'], (boost['min'] + boost['max']) / 2.0, boost.get('stack')
                    if not boost.get('stack') or raised.get(key, 0) < boost['stack']:
                        raised[key] = raised.get(key, 0) + 1
                still = set() if used else assumed - spell['takes'] - spell['gives']
                if assumed and not used and not still:
                    continue
                gained = given_back(spell, known) + ap_of(raised) - ap_of(boosts)
                walk(left - cost + gained, casts + [name], (known - spell['takes']) | spell['gives'], still,
                     marks | spell['marks'], healed + hp, total + hp + shield - lost, kept, piled, raised,
                     locked | spell['locks'])

        def turns_before(size):
            for casts in itertools.product(entries, repeat=size):
                if any(0 < (limits[entry['name']] or 0) < casts.count(entry) for entry in casts):
                    continue
                left, room, locked = {}, ap, set()
                for entry in casts:
                    spell = entry['invented']
                    if not spell['gives'] or not ways_in(entry, set(left)) or entry['casting']['ap'][0] > room or (
                            entry['name'] in locked):
                        break
                    locked |= spell['locks']
                    room += given_back(spell, set(left)) - entry['casting']['ap'][0] + sum(
                        boost['min'] for boost in spell['raises'] if boost['stat'] == 'ap')
                    left = {state: lasts for state, lasts in left.items() if state not in spell['takes']}
                    left.update(dict.fromkeys(spell['gives'], spell['lasts']))
                else:
                    yield {state for state, lasts in left.items() if lasts != 1}

        starts = [set()]
        for needed in {state for entry in entries for needs, _forbids in (entry.get('opens') or [[]])[0]
                       for state in needs}:
            if any(needed in entry.get('begins_in', ()) for entry in entries):
                starts.append({needed})
                continue
            for size in (1, 2):
                ways = [states for states in turns_before(size) if needed in states]
                if ways:
                    starts.append(set.intersection(*ways))
                    break
        for held in starts:
            walk(ap, [], held, held, set(), 0.0, 0.0, {}, {}, {}, set())
        return best


class ACastThatLocksASpellTest(_Invented):

    def stances(self, *locks):
        """A stance that opens the big shield, and another one that gives the state doubling the small one."""
        big, small, double = (dict(SHIELD, min=percent, max=percent) for percent in (400, 100, 200))
        return [_entry(1, [], cost=1, per_turn=1, gives=(1,), takes=(2,), lasts=1, locks=locks),
                _entry(2, [], cost=1, per_turn=1, gives=(2,), takes=(1,), lasts=1, locks=locks),
                _entry(3, [big], cost=3, per_turn=1, opens=[[[1], []]]),
                _entry(4, [small], cost=3, per_turn=1, gated={2: [double]})]

    def names(self, turn):
        return [cast['spell'] for cast in turn['casts']]

    def test_no_spell_is_cast_after_the_one_that_locks_it(self):
        free, locked = self.turn(self.stances()), self.turn(self.stances(1, 2))
        self.assertLessEqual({'Invented 1', 'Invented 2'}, set(self.names(free)))
        self.assertFalse({'Invented 1', 'Invented 2'} <= set(self.names(locked)))
        self.assertGreater(free['shield'], locked['shield'])
        self.assertEqual([], locked['assumed'])

    def test_a_spell_locked_later_in_the_turn_is_still_cast_before(self):
        turn = self.turn([_entry(1, [dict(SHIELD, min=300, max=300)], per_turn=1),
                          _entry(2, [SHIELD], per_turn=1, locks=(1,))], ap=6)
        self.assertEqual(['Invented 1', 'Invented 2'], self.names(turn))


class TheStatesOfTheTurnTest(_Invented):

    def test_the_heals_of_a_turn_stop_at_the_max_hp_and_leave_the_ap_to_shields(self):
        heal = {'kind': 'heal_percent_max_hp', 'effect_id': 1109, 'min': 70, 'max': 70}
        turn = self.turn([_entry(1, [heal], per_turn=3), _entry(2, [SHIELD], per_turn=2)], ap=12)
        self.assertEqual(STATS['hp'], turn['hp'])
        self.assertEqual(486, turn['shield'])
        self.assertEqual(4, len(turn['casts']))

    def test_a_row_gated_on_a_state_counts_after_a_cast_that_gives_it(self):
        strong = dict(SHIELD, min=300, max=300)
        mask = _entry(1, [], cost=1, per_turn=1, gives=[98])
        reader = _entry(2, [SHIELD], per_turn=1, gated={98: [strong]}, aims=('enemy',))
        self.assertEqual(243, self.turn([reader])['shield'])
        turn = self.turn([reader, mask])
        self.assertEqual(561, turn['shield'])
        self.assertEqual(['Invented 1', 'Invented 2'], [cast['spell'] for cast in turn['casts']])
        self.assertEqual([], turn['assumed'])

    def test_a_state_only_a_row_reads_is_never_assumed_to_stand(self):
        strong = dict(SHIELD, min=300, max=300)
        reader = _entry(1, [SHIELD], per_turn=1, gated={98: [strong]})
        dear = _entry(2, [SHIELD], cost=9, per_turn=1, opens=[[[98], []]])
        turn = self.turn([reader, dear], ap=3)
        self.assertEqual((243, []), (turn['shield'], turn['assumed']))
        both = self.turn([reader, dear], ap=12)
        self.assertEqual(243 + 561, both['shield'])
        self.assertEqual([98], [found['state'] for found in both['assumed']])

    def test_the_turn_names_the_states_it_takes_for_granted(self):
        turn = self.turn([_entry(1, [SHIELD], per_turn=1, opens=[[[498], []]])])
        self.assertEqual([{'state': 498, 'name': 'Drunk', 'spell': 'Invented 1', 'why': 'needed'}],
                         turn['assumed'])
        turn = self.turn([_entry(1, [dict(SHIELD, by_card=[3360])], per_turn=1)])
        self.assertEqual([{'state': 3360, 'name': 'Armed', 'spell': 'Invented 1', 'why': 'card'}],
                         turn['assumed'])

        turn = self.turn([_entry(1, [dict(SHIELD, by_card=[5176])], per_turn=1)])
        self.assertEqual([{'state': 5176, 'name': None, 'spell': 'Invented 1', 'why': 'card'}], turn['assumed'])

    def test_of_two_turns_worth_the_same_the_one_that_assumes_least_is_kept(self):
        shown = _entry(1, [dict(SHIELD, by_card=[3360])], per_turn=1)
        begun = _entry(2, [SHIELD], per_turn=1, opens=[[[498], []]])
        plain = _entry(3, [SHIELD], per_turn=1)
        for entries in ([shown, begun, plain], [plain, begun, shown]):
            turn = self.turn(entries, ap=3)
            self.assertEqual((243, ['Invented 3'], []),
                             (turn['shield'], [cast['spell'] for cast in turn['casts']], turn['assumed']))
        more = _entry(1, [dict(SHIELD, min=131, max=131, by_card=[3360])], per_turn=1)
        self.assertEqual(['Invented 1'], [cast['spell'] for cast in self.turn([more, plain], ap=3)['casts']])

    def test_a_state_a_cast_removes_no_longer_stands_behind_the_card(self):
        taker = _entry(1, [dict(SHIELD, min=200, max=200)], per_turn=1, takes=[3360], gives=[5])
        shown = _entry(2, [dict(SHIELD, by_card=[3360])], per_turn=1, opens=[[[5], []]])
        with mock.patch.object(defense_turn, 'turn_starts', return_value=[]):
            self.assertEqual(374, self.turn([taker, shown])['shield'])

    def test_a_cast_opens_on_any_one_of_its_criteria(self):
        for needed in (515, 517):
            giver = _entry(1, [], cost=1, per_turn=1, gives=[needed])
            turn = self.turn([giver, _entry(2, [SHIELD], per_turn=1, opens=[[[515], []], [[517], []]])])
            with self.subTest(needed=needed):
                self.assertEqual((243, []), (turn['shield'], turn['assumed']))
        unread = _entry(1, [SHIELD], per_turn=1)
        unread['opens'] = [None]
        self.assertEqual([], self.turn([unread])['casts'])

    def test_a_mark_a_cast_puts_on_the_enemy_opens_the_shield_that_reads_it(self):
        marker = _entry(1, [], cost=3, per_turn=2, marks=[290], aims=('enemy',))
        reader = _entry(2, [], cost=2, per_turn=1, gated={290: [SHIELD]}, side='enemy', aims=('enemy',))
        self.assertEqual(0, self.turn([reader])['shield'])
        turn = self.turn([reader, marker])
        self.assertEqual((243, ['Invented 1', 'Invented 2']),
                         (turn['shield'], [cast['spell'] for cast in turn['casts']]))

    def test_a_build_with_no_stat_still_gets_a_turn(self):
        rows = [dict(HEAL, element='best'), SHIELD]
        self.assertEqual((0, 243), tuple(self.turn([_entry(1, rows, per_turn=1)], stats={})[part]
                                         for part in ('hp', 'shield')))
        for version in defense_turn.VERSIONS:
            for char_class in defense_turn.defense_rows(version):
                with self.subTest(version=version, char_class=char_class):
                    self.assertEqual(0, defense_turn.best_defensive_turn(
                        {}, char_class, LEVEL, version, 12)['hp'])

    def test_a_steal_heals_its_sourced_share_or_stays_apart(self):
        steal = {'kind': 'steal', 'effect_id': 94, 'min': 10, 'max': 10, 'element': 'fire', 'apart': 'steal'}
        dealt = (10 * (100 + 311 + 400) // 100 + 50) * 1.25 * 1.4
        for version, healed in (('dofus3', int(int(dealt) * 0.5)), ('beta', int(int(dealt) * 0.5)),
                                ('dofus2', int(int(dealt) * 0.5)), ('dofus3', 0)):
            with nullcontext() if healed else unknown_steal_share():
                turn = self.turn([_entry(1, [steal], per_turn=1, aims=('enemy',))], version=version)
            with self.subTest(version=version):
                self.assertEqual(healed, turn['hp'])
                self.assertEqual({'counted': bool(healed), 'share': 0.5 if healed else None,
                                  'why_not': None if healed else 'heal_share_unknown'}, turn['steals'])
                self.assertEqual([] if healed else ['steal'], [row['group'] for row in turn['apart']])

    def test_a_steal_heals_half_its_damage_floored_at_each_step_and_dofus_3_adds_no_final_heals(self):
        stats = dict(dict.fromkeys(defense_turn.READ_STATS, 0), **dict(STATS, final=50, finalheals=20))
        for version, healed in (('dofus3', 129), ('beta', 129), ('dofus2', 130 * 120 // 100)):
            with self.subTest(version=version):
                self.assertEqual(173, 139 * 125 // 100)
                self.assertEqual((259, 260), (173 * 150 // 100, 139 * 125 * 150 // 10000))
                self.assertEqual(healed, defense_turn.heal_of_steal(11, stats, 'fire', False, 0.5, version))

    def test_an_items_base_damage_raises_what_a_steal_heals(self):
        steal = {'kind': 'steal', 'effect_id': 94, 'min': 10, 'max': 10, 'element': 'fire', 'apart': 'steal'}
        raised = {FIRST + 1: [SpellModifier('base_damage', 6, 'Invented item')]}
        plain = [_entry(1, [steal], per_turn=1, aims=('enemy',))]
        dearer = [_entry(1, [dict(steal, min=16, max=16)], per_turn=1, aims=('enemy',))]
        self.assertEqual(self.turn(dearer, version='dofus2')['hp'],
                         self.turn(plain, version='dofus2', modifiers=raised)['hp'])
        heal = [_entry(1, [HEAL], per_turn=1)]
        self.assertEqual(self.turn(heal)['hp'], self.turn(heal, modifiers=raised)['hp'])

    def test_the_turn_says_how_much_hp_the_caster_is_supposed_to_miss(self):
        heal = {'kind': 'heal_percent_max_hp', 'effect_id': 1109, 'min': 70, 'max': 70}
        for count, missing in ((1, 2230), (2, STATS['hp'])):
            with self.subTest(count=count):
                self.assertEqual(missing, self.turn([_entry(1, [heal], per_turn=count)])['missing_hp'])
        self.assertEqual(0, self.turn([_entry(1, [SHIELD])])['missing_hp'])

    def test_a_later_cast_takes_off_the_shield_of_the_spell_it_strips(self):
        for strips, left in (((1,), 374), ((9,), 243 + 374)):
            shield = _entry(1, [SHIELD], per_turn=1, gives=[7], opens=[[[], [8]]])
            later = _entry(2, [dict(SHIELD, min=200, max=200)], per_turn=1, gives=[8], opens=[[[7], []]],
                           strips=strips)
            with self.subTest(strips=strips):
                self.assertEqual(left, self.turn([shield, later])['shield'])

    def test_a_state_taken_for_granted_brings_only_what_the_turn_before_leaves(self):
        strong = dict(SHIELD, min=300, max=300)
        first = _entry(1, [], cost=1, per_turn=1, gives=[515])
        second = _entry(2, [], cost=2, per_turn=1, gives=[516], opens=[[[515], []]])
        reader = _entry(3, [SHIELD], per_turn=1, gated={516: [strong]}, opens=[[[515], []]])
        turn = self.turn([first, second, reader], ap=3)
        self.assertEqual((243, [515]), (turn['shield'], [found['state'] for found in turn['assumed']]))
        self.assertEqual(561, self.turn([first, second, reader], ap=5)['shield'])
        fleeting = _entry(1, [], cost=1, per_turn=1, gives=[515], lasts=1)
        self.assertEqual(0, self.turn([fleeting, reader], ap=3)['shield'])

    def test_a_turn_before_of_two_casts_leaves_a_state_one_cast_cannot(self):
        for cost, shield in ((3, 243), (4, 0)):
            first = _entry(1, [], cost=cost, per_turn=1, gives=[5])
            second = _entry(2, [], cost=cost, per_turn=1, gives=[515], opens=[[[5], []]])
            reader = _entry(3, [SHIELD], cost=6, per_turn=1, opens=[[[515], []]])
            with self.subTest(cost=cost):
                self.assertEqual(shield, self.turn([first, second, reader], ap=6)['shield'])

    def test_no_state_the_client_keeps_to_itself_is_named_as_a_condition(self):
        for version in defense_turn.VERSIONS:
            names = defense_turn._generated(version)['states']
            with self.subTest(version=version):
                self.assertGreater(len(names), 1 if main_game(version) == 'retro' else 15)
                self.assertEqual([], [name for name in names.values() if name.startswith('[!]')])
                self.assertIsNone(defense_turn.state_name(5176, version))


class TheHealAndShieldRulesTest(_Invented):

    def test_a_heal_reads_its_stat_and_heals_and_no_damage_bonus(self):
        self.assertEqual(21 * 411 // 100 + 23, defense_turn.heal_of_roll(21, STATS, 'fire', 'dofus3'))
        bare = {key: value for key, value in STATS.items()
                if key not in ('pow', 'dam', 'cridam', 'perspedam', 'final')}
        for version in defense_turn.VERSIONS:
            with self.subTest(version=version):
                self.assertEqual(defense_turn.heal_of_roll(21, bare, 'fire', version),
                                 defense_turn.heal_of_roll(21, STATS, 'fire', version))

    def test_final_heals_multiply_after_the_flat_heals_and_floor_where_the_game_has_them(self):
        stats = dict(STATS, finalheals=15)
        for version in defense_turn.VERSIONS:
            with self.subTest(version=version):
                self.assertEqual(109 if main_game(version) in ('touch', 'retro') else 125,
                                 defense_turn.heal_of_roll(21, stats, 'fire', version))

    def test_a_best_element_heal_reads_the_highest_characteristic(self):
        self.assertEqual(defense_turn.heal_of_roll(30, STATS, 'fire', 'dofus3'),
                         defense_turn.heal_of_roll(30, STATS, 'best', 'dofus3'))

    def test_a_share_of_max_hp_reads_neither_stat_nor_heals(self):
        row = {'kind': 'heal_percent_max_hp', 'effect_id': 1109, 'min': 7, 'max': 7}
        boosted = dict(STATS, heals=200, finalheals=50, int=900)
        for version in defense_turn.VERSIONS:
            for stats in (STATS, boosted):
                with self.subTest(version=version, heals=stats['heals']):
                    self.assertEqual((223, 0), defense_turn.row_worth(row, stats, LEVEL, version))

    def test_a_shield_rounds_as_its_version_does(self):
        self.assertEqual({'dofus3': 94, 'beta': 94, 'dofus2': 94, 'touch': 93, 'touchbeta': 93}, {
            version: defense_turn.percent_of_level(187, 50, version) for version in defense_turn.VERSIONS
            if defense_turn.has_shields(version)})
        self.assertEqual((92, 93), tuple(
            defense_turn.percent_of_level(185, 50, version) for version in ('dofus3', 'dofus2')))
        self.assertEqual((319, 319, 318), tuple(
            defense_turn.percent_of_hp(3187, 10, version) for version in ('dofus3', 'beta', 'dofus2')))

    def test_a_steal_on_touch_is_halved_before_the_percent_damage(self):
        stats = dict(STATS, agi=0, pow=0, dam=0, airdam=0, heals=40, perspedam=100, final=0, negfinal=0)
        for version, healed in (('touch', 10), ('dofus2', 11)):
            with self.subTest(version=version):
                self.assertEqual(healed, defense_turn.heal_of_steal(11, stats, 'air', False, 0.5, version))

    def test_a_steal_on_retro_heals_half_the_damage_rounded_down_and_at_least_1(self):
        stats = dict(STATS, agi=0, pow=0, dam=0, airdam=0, perspedam=0, final=0, heals=40, finalheals=50)
        for roll, healed in ((51, 25), (2, 1), (1, 1), (0, 0)):
            for version in ('retro', 'retrobeta'):
                with self.subTest(version=version, roll=roll):
                    self.assertEqual(healed, defense_turn.heal_of_steal(roll, stats, 'air', False, 0.5, version))

    def test_mot_soignant_5_heals_77_to_94_at_449_intelligence_and_34_heals_on_retro(self):
        stats = dict(int=449, heals=34, pow=300, perspedam=50)
        for version in ('retro', 'retrobeta'):
            with self.subTest(version=version):
                self.assertEqual([77, 94], [defense_turn.heal_of_roll(roll, stats, 'fire', version)
                                            for roll in (8, 11)])

    def test_the_rule_is_sourced_from_the_client_or_the_games_text_in_each_versions_record(self):
        for version in defense_turn.VERSIONS:
            record = combat_rules.load_rules(version)
            for field in ('heal_stages', 'shield_rules'):
                with self.subTest(version=version, field=field):
                    self.assertNotEqual(combat_rules.UNKNOWN, record.field(field))
                    kinds = {source['kind'] for source in record.field('sources')[field]}
                    if main_game(version) == 'retro':
                        self.assertIn('ankama_text', kinds)
                        self.assertEqual(field == 'heal_stages', 'fan_last_resort' in kinds)
                        continue
                    self.assertIn('client_code', kinds)
                    self.assertLessEqual(kinds, {'client_code', 'ankama_text'})

    def test_a_version_without_a_sourced_rule_gets_no_turn(self):
        for version in ('dofus3', 'retro'):
            record = combat_rules.read_record(combat_rules.record_path(version))
            record['heal_stages'] = combat_rules.UNKNOWN
            with self.subTest(version=version), \
                    mock.patch.dict(combat_rules._LOADED, {version: combat_rules.RuleSet(record)}):
                self.assertIsNone(self.turn([_entry(1, [SHIELD])], version=version))
