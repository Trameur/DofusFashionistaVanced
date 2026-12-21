# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A cast whose hit waits for its target to suffer trap damage (Chakra Concentration) lands it when a later move of the
turn sets off a trap, read from the client's rows: once a turn, whichever side of it the trap was laid."""
from types import SimpleNamespace
from unittest import mock

from django.core.cache import caches
from django.test import SimpleTestCase

from chardata import weight_tuning as tuning
from chardata.spell_combo import best_turn, castable_spells, one_cast_damage, same_turn, turn_tables
from chardata.tests import itemscraper_module
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta')
CHAKRA_CONCENTRATION = 12903
CHAKRA, LETHAL_TRAP, CALAMITY, FEAR, DEVIOUSNESS = (
    'Chakra Concentration', 'Lethal Trap', 'Calamity', 'Fear', 'Deviousness')
FRAGMENTATION_TRAP = 'Fragmentation Trap'
STATS = {'str': 900, 'int': 100, 'cha': 100, 'agi': 100, 'pow': 100, 'dam': 40, 'hp': 4000, 'ap': 12}

TRAP, CHILD, MOVER, RIDER, STEAL = 600, 601, 602, 604, 605
FREE_CELL_FLAGS = 616
POINT = {'shape': 80, 'param1': 1, 'param2': 0}


def _row(effect_id, mask, triggers='I', dice=(0, 0), flags=0):
    return {'effect_id': effect_id, 'dice': {'min': dice[0], 'max': dice[1]}, 'value': 0, 'triggers': triggers,
            'target_mask': mask, 'flags': flags, 'random': 0, 'zone': dict(POINT)}


def _spell(spell_id, *rows):
    return {'ankama_id': spell_id, 'name_en': 'spell %d' % spell_id, 'level_requirements': [1],
            'description_fr': '', 'levels': [{'grade': 1, 'flags': 0, 'effects': list(rows)}]}


def _trap():
    block = {'kind': 'trap', 'effect_id': 400, 'spell_id': CHILD, 'waits': 'trap', 'grades': [1],
             'normal': [{'element': 'FIRE', 'ranges': ['17-19'], 'triggers': 'I', 'situation': 'A|80,1,0'}]}
    spell = _spell(TRAP, _row(400, 'a,A', dice=(CHILD, 1)))
    spell['levels'][0]['flags'] = FREE_CELL_FLAGS
    spell['damage_templates'] = {'placed': [block]}
    return spell


def _rider(triggers='DT', card=(12, 0)):
    return _spell(RIDER, _row(950, 'A'), _row(2828, 'A,F50000', dice=card), _row(1160, 'A', triggers, (STEAL, 1)))


def _book(rider=None, moves=True):
    reader = itemscraper_module('removal_marks')
    trap = _trap()
    spells = [trap, _spell(MOVER, _row(5 if moves else 8, 'A,a')), rider or _rider(),
              _spell(STEAL, _row(2828, 'A', dice=(12, 0)))]
    return reader.read({'Sram': {TRAP, MOVER, RIDER}}, spells, 'dofus3', {'Sram': {TRAP, MOVER, RIDER}},
                       {RIDER: {0: 'trap_damage'}}, {}, lambda spell, count: {'ap': [3] * count},
                       {TRAP: reader.trap_hits(trap, [0])}).get('Sram', {})


class TheGeneratorTests(SimpleTestCase):

    def test_a_hit_the_card_previews_on_trap_damage_rides_the_traps_of_its_class(self):
        self.assertEqual({'trigger': 'trap_damage', 'rows': [0], 'hits': 1, 'rides': 'trap'},
                         _book()['marks'][RIDER])

    def test_a_hit_on_trap_damage_the_card_does_not_preview_rides_nothing(self):
        self.assertNotIn(RIDER, _book(_rider(card=(10, 0)))['marks'])

    def test_a_hit_on_another_trigger_rides_nothing(self):
        self.assertNotIn(RIDER, _book(_rider(triggers='DM'))['marks'])

    def test_a_hit_on_trap_damage_rides_nothing_when_no_move_sets_a_trap_off(self):
        self.assertNotIn(RIDER, _book(moves=False).get('marks', {}))

    def test_chakra_concentration_rides_the_sram_traps(self):
        for version in VERSIONS:
            marks, _hands, _elements = turn_tables(version, 'Sram')
            self.assertEqual({'trigger': 'trap_damage', 'rows': [0, 1, 2, 3], 'hits': 1, 'rides': 'trap'},
                             marks['marks'][CHAKRA_CONCENTRATION], version)


def _stats(version):
    stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
    stats.update(STATS)
    return stats


class TheTurnTests(SimpleTestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.addCleanup(set_current_game_version, 'dofus3')

    def _turn(self, order, version='dofus3'):
        turn = same_turn(_stats(version), castable_spells('Sram', 200, version), 30,
                         [(name, 0) for name in order], game_version=version)
        return turn and [round(damage, 6) for _name, damage in turn]

    def _steal(self, version):
        chakra = next(spell for spell in castable_spells('Sram', 200, version) if spell.name == CHAKRA)
        steal, _later = one_cast_damage(_stats(version), chakra.mark_hit, game_version=version)
        return steal

    def test_a_trap_set_off_after_chakra_concentration_lands_its_steal_too(self):
        for version in VERSIONS:
            _laid, moved = self._turn([LETHAL_TRAP, DEVIOUSNESS], version)
            steal = self._steal(version)
            self.assertGreater(steal, 0.0)
            self.assertEqual([0.0, 0.0, round(moved + steal, 6)],
                             self._turn([CHAKRA, LETHAL_TRAP, DEVIOUSNESS], version), version)

    def test_the_trap_can_be_laid_before_or_after_chakra_concentration(self):
        for version in VERSIONS:
            self.assertEqual(self._turn([CHAKRA, LETHAL_TRAP, DEVIOUSNESS], version),
                             self._turn([LETHAL_TRAP, CHAKRA, DEVIOUSNESS], version), version)

    def test_chakra_concentration_after_the_move_lands_nothing(self):
        for version in VERSIONS:
            laid, moved = self._turn([LETHAL_TRAP, DEVIOUSNESS], version)
            self.assertEqual([laid, moved, 0.0], self._turn([LETHAL_TRAP, DEVIOUSNESS, CHAKRA], version), version)

    def test_a_move_that_sets_off_no_trap_lands_no_steal(self):
        for version in VERSIONS:
            (alone,) = self._turn([DEVIOUSNESS], version)
            self.assertEqual([0.0, alone], self._turn([CHAKRA, DEVIOUSNESS], version), version)

    def test_chakra_concentration_steals_once_a_turn_however_many_traps_land(self):
        for version in VERSIONS:
            _laid, lethal = self._turn([LETHAL_TRAP, FEAR], version)
            _laid, calamity = self._turn([CALAMITY, FEAR], version)
            turn = self._turn([CHAKRA, LETHAL_TRAP, CALAMITY, FEAR, FEAR], version)
            self.assertEqual([0.0, 0.0, 0.0], turn[:3], version)
            self.assertAlmostEqual(lethal + calamity + self._steal(version), sum(turn), places=5, msg=version)

    def _every_order(self, spells, ap):
        """[(AP spent, names)] of every order of these casts within the AP and their cast limits."""
        out = []

        def grow(order, spent):
            if order:
                out.append((spent, order))
            for spell in spells:
                if (spent + spell.cost <= ap
                        and not (spell.limit and order.count(spell.name) >= spell.limit)):
                    grow(order + (spell.name,), spent + spell.cost)
        grow((), 0)
        return out

    def test_the_best_turn_with_chakra_concentration_matches_every_order_tried(self):
        most = 14
        for version in VERSIONS:
            stats = _stats(version)
            castables = castable_spells('Sram', 200, version)
            for names in ((CHAKRA, LETHAL_TRAP, CALAMITY, FEAR), (CHAKRA, LETHAL_TRAP, FRAGMENTATION_TRAP, FEAR),
                          (CHAKRA, LETHAL_TRAP, FEAR, DEVIOUSNESS)):
                spells = [spell for spell in castables if spell.name in names]
                self.assertEqual(len(names), len(spells))
                worth = [(spent, sum(damage for _name, damage in turn))
                         for spent, order in self._every_order(spells, most)
                         for turn in [same_turn(stats, spells, most, [(name, 0) for name in order],
                                                game_version=version)] if turn]
                for ap in range(5, most + 1):
                    with self.subTest(version=version, spells=names, ap=ap):
                        caches['best_turn'].clear()
                        total, _order = best_turn(stats, spells, ap, game_version=version)
                        self.assertAlmostEqual(max(value for spent, value in worth if spent <= ap), total, places=6)


def _castable(spell_id, cost, alternatives=(), waiting=(), **more):
    return SimpleNamespace(spell_id=spell_id, cost=cost, plain_alternatives=[list(a) for a in alternatives],
                           alternatives=[], waiting_plain=list(waiting), **more)


class TheGateTests(SimpleTestCase):

    def _share(self, castables):
        reference = {'Cls': [{'id': 1, 'name': {'en': 'Hit'}, 'description': {'en': 'Inflicts Fire damage.'}}]}
        with mock.patch('chardata.spell_reference.get_spell_reference', return_value=reference), \
                mock.patch('chardata.spell_buffs.get_damage_spells_for_version', return_value={'Cls': []}), \
                mock.patch('chardata.spell_combo.castable_spells', return_value=castables):
            return tuning.visible_damage_share('Cls', 200, 'dofus3')

    def _casts(self, moves):
        hit = SimpleNamespace(min_dam=28, max_dam=31)
        trap = SimpleNamespace(min_dam=39, max_dam=43)
        steal = SimpleNamespace(min_dam=12, max_dam=12)
        return [_castable(1, 3, [[hit]], **({'removes': {'trap': 1}} if moves else {})),
                _castable(2, 3, waiting=[(trap, 'trap')], mark={'trigger': 'trap', 'hits': 1, 'placed': True}),
                _castable(3, 3, waiting=[(steal, 'trap_damage')],
                          mark={'trigger': 'trap_damage', 'hits': 1, 'placed': False, 'rides': 'trap'})]

    def test_a_hit_riding_a_trap_a_move_sets_off_is_seen(self):
        self.assertEqual(1.0, self._share(self._casts(moves=True)))

    def test_a_hit_riding_a_trap_no_move_sets_off_still_waits(self):
        self.assertLess(self._share(self._casts(moves=False)), 1.0)
