# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The hit of a trap leaves stacks on its caster that a later cast of the turn reads and takes off (Pitfall: base
damage, Perfidy: AP cost), read from the client's rows: only a trap set off in the turn counts, up to the stacks the
game allows."""
from unittest import mock

from django.core.cache import caches
from django.test import SimpleTestCase

from chardata import spell_combo
from chardata.removal_marks import set_off_by_cast
from chardata.spell_combo import (Castable, best_turn, castable_spells, counter_face, counter_views_by_cast,
                                  one_cast_damage, same_turn, turn_tables)
from chardata.spells_view import _with_counter_note
from chardata.tests import itemscraper_module
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta')
PITFALL_ID, PERFIDY_ID, TOXIC_INJECTION_ID, MORTUARY_MARK_ID = 12932, 12949, 12940, 14313
PITFALL_STACKS, PERFIDY_STACKS = 12971, 12972
LETHAL_TRAP, CALAMITY, TRICKY_TRAP, MIRY_TRAP, FRAGMENTATION_TRAP = (
    'Lethal Trap', 'Calamity', 'Tricky Trap', 'Miry Trap', 'Fragmentation Trap')
FEAR, DEVIOUSNESS, PERQUISITION, PITFALL, PERFIDY = 'Fear', 'Deviousness', 'Perquisition', 'Pitfall', 'Perfidy'
TRAPS = (LETHAL_TRAP, CALAMITY, TRICKY_TRAP, MIRY_TRAP, FRAGMENTATION_TRAP)
MOVERS = (FEAR, DEVIOUSNESS, PERQUISITION)
STACK = 'Stack %d'
STATS = {'str': 900, 'int': 100, 'cha': 100, 'agi': 100, 'pow': 100, 'dam': 40, 'hp': 4000, 'ap': 12}

TRAP, CHILD, MOVER, RUNS, STACKS, READER, PASSIVE = 600, 601, 602, 603, 604, 605, 606
STATE = 3763
FREE_CELL_FLAGS = 616
POINT = {'shape': 80, 'param1': 1, 'param2': 0}


def _row(effect_id, mask, dice=(0, 0), value=0, duration=0):
    return {'effect_id': effect_id, 'dice': {'min': dice[0], 'max': dice[1]}, 'value': value, 'triggers': 'I',
            'target_mask': mask, 'flags': 0, 'random': 0, 'zone': dict(POINT), 'duration': duration, 'delay': 0}


def _spell(spell_id, *rows, name=None, max_stack=-1):
    return {'ankama_id': spell_id, 'name_en': name or 'spell %d' % spell_id, 'level_requirements': [1],
            'description_fr': '', 'levels': [{'grade': 1, 'flags': 0, 'max_stack': max_stack, 'effects': list(rows)}]}


def _trap():
    block = {'kind': 'trap', 'effect_id': 400, 'spell_id': CHILD, 'waits': 'trap', 'grades': [1],
             'normal': [{'element': 'FIRE', 'ranges': ['17-19'], 'triggers': 'I', 'situation': 'A|80,1,0'}]}
    spell = _spell(TRAP, _row(400, 'a,A', dice=(CHILD, 1)))
    spell['levels'][0]['flags'] = FREE_CELL_FLAGS
    spell['damage_templates'] = {'placed': [block]}
    return spell


def _book(stack=(293, 8), resets=True, given_by='Reader', groups=4, cap=3):
    """The class tables of a trap whose hit runs, on its caster in a state, a spell stacking on the reader."""
    reader = itemscraper_module('removal_marks')
    trap = _trap()
    own = [_row(stack[0], 'C', dice=(READER, 0), value=stack[1], duration=-1)] if stack[0] == 293 else []
    spells = [trap, _spell(CHILD, _row(97, 'A', dice=(17, 19)), _row(792, 'C', dice=(RUNS, 1))),
              _spell(RUNS, _row(792, 'C,*E%d' % STATE, dice=(STACKS, 1))),
              _spell(STACKS, _row(stack[0], 'C', dice=(READER, 0), value=stack[1], duration=-1), max_stack=cap),
              _spell(READER, _row(97, 'a,A', dice=(28, 32)), *own,
                     *([_row(406, 'C', value=STACKS)] if resets else []), name='Reader', max_stack=cap),
              _spell(PASSIVE, _row(950, 'C', value=STATE, duration=-1), name=given_by),
              _spell(MOVER, _row(5, 'A,a'))]
    return reader.read({'Sram': {TRAP, MOVER, READER}}, spells, 'dofus3', {'Sram': {TRAP, READER}}, {}, {},
                       lambda spell, count: {'ap': [3] * count}, {TRAP: reader.trap_hits(trap, [0])},
                       {READER: [[index] for index in range(groups)]}).get('Sram', {})


class TheGeneratorTests(SimpleTestCase):

    def test_stacks_a_trap_hit_leaves_on_the_base_damage_of_a_spell_that_takes_them_off_are_its_counter(self):
        sram = _book()
        self.assertEqual({READER: {'id': STACKS, 'start': 0, 'fed': True,
                                   'faces': [((('<', 1),), [0]), ((('=', 1),), [1]), ((('=', 2),), [2]),
                                             ((('>', 2),), [3])],
                                   'moves': [[(-1, (('=', 1),)), (-2, (('=', 2),)), (-3, (('=', 3),))]]}},
                         sram['counters'])
        self.assertEqual({STACKS: [(1, (('<', 3),))]}, sram['marks'][TRAP]['steps'])

    def test_stacks_a_trap_hit_leaves_on_an_ap_cost_lower_it_by_one_each(self):
        counter = _book(stack=(285, 1))['counters'][READER]
        self.assertEqual([((('>', 0),), -1), ((('>', 1),), -1), ((('>', 2),), -1)], counter['ap'])
        self.assertNotIn('faces', counter)

    def test_stacks_no_cast_of_the_class_takes_off_are_no_counter(self):
        sram = _book(resets=False)
        self.assertNotIn('counters', sram)
        self.assertNotIn('steps', sram['marks'][TRAP])

    def test_stacks_run_in_a_caster_state_no_spell_of_the_readers_name_gives_stop_the_generator(self):
        with self.assertRaisesRegex(SystemExit, 'caster states'):
            _book(given_by='Another')

    def test_stack_groups_that_do_not_match_the_stacks_stop_the_generator(self):
        with self.assertRaisesRegex(SystemExit, 'Stack groups'):
            _book(groups=3)

    def test_the_sram_traps_raise_the_counters_of_pitfall_and_perfidy(self):
        for version in VERSIONS:
            marks, _hands, _elements = turn_tables(version, 'Sram')
            counters = marks['counters']
            self.assertEqual({PITFALL_ID, PERFIDY_ID}, set(counters), version)
            self.assertEqual((PITFALL_STACKS, 6), (counters[PITFALL_ID]['id'], len(counters[PITFALL_ID]['faces'])))
            self.assertEqual((PERFIDY_STACKS, [-1] * 4),
                             (counters[PERFIDY_ID]['id'], [step for _gates, step in counters[PERFIDY_ID]['ap']]))
            placed = [mark for mark in marks['marks'].values() if mark.get('placed')]
            self.assertTrue(placed)
            for mark in placed:
                self.assertEqual({PITFALL_STACKS: [(1, (('<', 5),))], PERFIDY_STACKS: [(1, (('<', 4),))]},
                                 mark['steps'], version)

    def test_a_cooldown_and_bare_states_a_trap_hit_leaves_are_no_counter(self):
        for version in VERSIONS:
            marks, _hands, _elements = turn_tables(version, 'Sram')
            self.assertFalse({TOXIC_INJECTION_ID, MORTUARY_MARK_ID} & set(marks['counters']), version)


def _stats(version):
    stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
    stats.update(STATS)
    return stats


def _castables(version, names=None):
    spells = castable_spells('Sram', 200, version)
    return spells if names is None else [spell for spell in spells if spell.name in names]


def _at(castable, value):
    """The cast as it lands at this value of its counter, priced alone."""
    return castable.counter_views[counter_face(castable.counter, value)]


class TheTurnTests(SimpleTestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.addCleanup(set_current_game_version, 'dofus3')

    def _turn(self, order, version='dofus3'):
        turn = same_turn(_stats(version), _castables(version), 40, [(name, 0) for name in order], game_version=version)
        return turn and [round(damage, 6) for _name, damage in turn]

    def _alone(self, castable, value, version):
        return round(one_cast_damage(_stats(version), _at(castable, value), game_version=version)[0], 6)

    def _reader(self, version, name):
        return next(spell for spell in _castables(version) if spell.name == name)

    def test_pitfall_gains_its_stack_for_each_trap_set_off_before_it(self):
        for version in VERSIONS:
            pitfall = self._reader(version, PITFALL)
            self.assertLess(self._alone(pitfall, 0, version), self._alone(pitfall, 1, version))
            self.assertEqual(self._alone(pitfall, 0, version), self._turn([PITFALL], version)[-1], version)
            self.assertEqual(self._alone(pitfall, 1, version),
                             self._turn([LETHAL_TRAP, DEVIOUSNESS, PITFALL], version)[-1], version)
            self.assertEqual(self._alone(pitfall, 2, version),
                             self._turn([LETHAL_TRAP, FEAR, CALAMITY, FEAR, PITFALL], version)[-1], version)

    def test_a_trap_laid_but_not_set_off_leaves_pitfall_as_it_was(self):
        for version in VERSIONS:
            self.assertEqual(self._turn([PITFALL], version)[-1], self._turn([LETHAL_TRAP, PITFALL], version)[-1])
            self.assertEqual(self._turn([PITFALL], version)[-1],
                             self._turn([LETHAL_TRAP, PITFALL, DEVIOUSNESS], version)[1], version)

    def test_pitfall_takes_its_stacks_off_when_cast(self):
        for version in VERSIONS:
            turn = self._turn([LETHAL_TRAP, DEVIOUSNESS, PITFALL, PITFALL], version)
            self.assertEqual(self._turn([PITFALL], version)[-1], turn[-1], version)

    def test_pitfall_counts_five_traps_at_most(self):
        laid = [TRICKY_TRAP, FEAR, MIRY_TRAP, FEAR, LETHAL_TRAP, FEAR, CALAMITY, DEVIOUSNESS, FRAGMENTATION_TRAP,
                DEVIOUSNESS, MIRY_TRAP, PERQUISITION]
        for version in VERSIONS:
            pitfall = self._reader(version, PITFALL)
            self.assertEqual(6, sum(times for landed in set_off_by_cast(_castables(version), [(n, 0) for n in laid])
                                    for _name, times in landed), version)
            self.assertEqual(self._alone(pitfall, 5, version), self._turn(laid + [PITFALL], version)[-1], version)
            self.assertLess(self._alone(pitfall, 4, version), self._alone(pitfall, 5, version))

    def _costs(self, order, version):
        castables = _castables(version)
        return [cast.cost for cast, _at_value in counter_views_by_cast(castables, [(name, 0) for name in order])]

    def test_perfidy_costs_one_ap_less_for_each_trap_set_off_before_it_down_to_two(self):
        for version in VERSIONS:
            self.assertEqual([6], self._costs([PERFIDY], version))
            self.assertEqual([3, 2, 5], self._costs([LETHAL_TRAP, FEAR, PERFIDY], version))
            laid = [TRICKY_TRAP, FEAR, MIRY_TRAP, FEAR, LETHAL_TRAP, FEAR, CALAMITY, DEVIOUSNESS, FRAGMENTATION_TRAP,
                    DEVIOUSNESS]
            self.assertEqual(2, self._costs(laid + [PERFIDY], version)[-1], version)
            self.assertEqual(6, self._costs(laid + [PERFIDY, PERFIDY], version)[-1], version)

    def test_perfidy_cast_with_no_trap_to_set_off_costs_its_full_ap(self):
        for version in VERSIONS:
            for names in ([PERFIDY], [PERFIDY, LETHAL_TRAP], [PERFIDY, FEAR]):
                caches['best_turn'].clear()
                self.assertEqual((0.0, []), best_turn(_stats(version), _castables(version, names), 5,
                                                      game_version=version), names)
            self.assertGreater(one_cast_damage(_stats(version), self._reader(version, PERFIDY),
                                               game_version=version)[0], 0.0)

    def test_the_damage_panel_names_the_stack_pitfall_was_cast_at(self):
        pitfall = self._reader('dofus3', PITFALL)
        self.assertIn('Stack 2', _with_counter_note('', pitfall, {PITFALL_STACKS: 2}))
        self.assertEqual('', _with_counter_note('', pitfall, {PITFALL_STACKS: 0}))
        self.assertEqual('', _with_counter_note('', self._reader('dofus3', PERFIDY), {PERFIDY_STACKS: 2}))


def _every_order(spells, ap):
    """Every order of these casts within their cast limits whose AP, Perfidy at its least, stays within the AP."""
    least = {spell.name: spell.cost - 4 * (spell.name == PERFIDY) for spell in spells}
    out = []

    def grow(order, spent):
        if order:
            out.append(order)
        for spell in spells:
            if (spent + least[spell.name] <= ap
                    and not (spell.limit and order.count(spell.name) >= spell.limit)):
                grow(order + (spell.name,), spent + least[spell.name])
    grow((), 0)
    return out


def _by_hand(order):
    """[(the traps it sets off, the Pitfall stacks, the Perfidy stacks)] of each cast: a laid trap waits, each move
    sets one off, Pitfall counts five and Perfidy four at most, each taking its own off."""
    waiting = pitfall = perfidy = 0
    out = []
    for name in order:
        landed = 1 if name in MOVERS and waiting else 0
        out.append((landed, pitfall, perfidy))
        waiting += (name in TRAPS) - landed
        if name == PITFALL:
            pitfall = 0
        if name == PERFIDY:
            perfidy = 0
        pitfall, perfidy = min(pitfall + landed, 5), min(perfidy + landed, 4)
    return out


class TheBruteForceTests(SimpleTestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.addCleanup(set_current_game_version, 'dofus3')

    def test_the_best_turn_with_trap_counters_matches_every_order_counted_by_hand(self):
        most = 14
        for version in VERSIONS:
            stats = _stats(version)
            for names in ((LETHAL_TRAP, FEAR, DEVIOUSNESS, PITFALL), (LETHAL_TRAP, TRICKY_TRAP, FEAR, PERFIDY),
                          (LETHAL_TRAP, CALAMITY, FEAR, PITFALL, PERFIDY)):
                spells = _castables(version, names)
                self.assertEqual(len(names), len(spells))
                by_name = {spell.name: spell for spell in spells}
                priced = {}

                def alone(name, value):
                    spell = by_name[name].spell
                    if (name, value) not in priced:
                        priced[(name, value)] = one_cast_damage(stats, Castable(
                            spell, len(spell.level_req) - 1, False, group=STACK % value if name == PITFALL else None),
                            game_version=version)[0]
                    return priced[(name, value)]

                worth = []
                for order in _every_order(spells, most):
                    turn = same_turn(stats, spells, most, [(name, 0) for name in order], game_version=version)
                    if not turn:
                        continue
                    total = spent = 0.0
                    for (name, damage), (_landed, pitfall, perfidy) in zip(turn, _by_hand(order)):
                        if name == PITFALL:
                            damage, cost = alone(name, pitfall), by_name[name].cost
                        elif name == PERFIDY:
                            damage, cost = alone(name, 0), by_name[name].cost - perfidy
                        else:
                            cost = by_name[name].cost
                        total += damage
                        spent += cost
                    worth.append((spent, total))
                for ap in range(5, most + 1):
                    with self.subTest(version=version, spells=names, ap=ap):
                        caches['best_turn'].clear()
                        total, _order = best_turn(stats, spells, ap, game_version=version)
                        self.assertAlmostEqual(max(value for spent, value in worth if spent <= ap), total, places=6)


SET_OFF_ALL = ('Lethal Trap', 'Calamity', 'Fragmentation Trap', 'Miry Trap', 'Tricky Trap', 'Malevolent Trap',
               'Frightful Trap', FEAR, PERQUISITION, PITFALL, PERFIDY)


class TheCeilingTests(SimpleTestCase):
    """The traps still settable bound Pitfall and Perfidy in the ceiling: the turn it prunes to is the one found
    without it."""

    def setUp(self):
        set_current_game_version('dofus3')
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)

    def _turn(self, stats, spells, ap):
        caches['best_turn'].clear()
        total, order = best_turn(stats, spells, ap, game_version='dofus3', caster_level=200)
        return round(total, 4), [name for name, _damage in order]

    def test_the_best_turn_with_trap_counters_is_the_one_found_without_a_ceiling(self):
        spells = _castables('dofus3', SET_OFF_ALL)
        self.assertEqual(len(SET_OFF_ALL), len(spells))
        for chars, ap in (({'str': 900}, 12), ({'str': 500, 'int': 500, 'cha': 500}, 12),
                          ({'str': 500, 'int': 500, 'cha': 500}, 14)):
            stats = {stat.key: 0 for stat in get_structure('dofus3').get_stats_list()}
            stats.update({'str': 100, 'int': 100, 'cha': 100, 'agi': 100, 'pow': 100, 'dam': 40, 'hp': 4000})
            stats.update(chars)
            with self.subTest(chars=chars, ap=ap):
                bounded = self._turn(stats, spells, ap)
                with mock.patch.object(spell_combo, '_whole', lambda value: False):
                    unbounded = self._turn(stats, spells, ap)
                self.assertEqual(unbounded[0], bounded[0])
