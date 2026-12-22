# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A trap laid in the turn lands its hit when a later cast surely moves the one target along a line onto it, one trap
per move, the casts doing so read from the client's rows."""
from types import SimpleNamespace
from unittest import mock

from django.core.cache import caches
from django.test import SimpleTestCase

from chardata import weight_tuning as tuning
from chardata.spell_combo import PLACED_LABEL, best_turn, castable_spells, one_cast_damage, same_turn, turn_tables
from chardata.tests import itemscraper_module
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta')
LETHAL_TRAP, CALAMITY, FEAR, DEVIOUSNESS = 'Lethal Trap', 'Calamity', 'Fear', 'Deviousness'
TRICKY_TRAP, FRAGMENTATION_TRAP = 'Tricky Trap', 'Fragmentation Trap'
STATS = {'str': 900, 'int': 100, 'cha': 100, 'agi': 100, 'pow': 100, 'dam': 40, 'hp': 4000, 'ap': 12}

TRAP, CHILD, MOVER, HITTING_MOVER = 600, 601, 602, 603
FREE_CELL_FLAGS = 616
THROWN_FLAGS = 612
CLIENT_ONLY = 16
POINT, CROSS, RING = (80, 1, 0), (88, 1, 0), (79, 1, 0)


def _zone(shape):
    return {'shape': shape[0], 'param1': shape[1], 'param2': shape[2]}


def _row(effect_id, mask, zone=POINT, triggers='I', flags=0, child=0):
    return {'effect_id': effect_id, 'dice': {'min': child, 'max': 1 if child else 0}, 'value': 0,
            'triggers': triggers, 'target_mask': mask, 'flags': flags, 'random': 0, 'zone': _zone(zone)}


def _placed(zone=POINT, triggers='I', mask='A'):
    return {'element': 'FIRE', 'ranges': ['17-19'], 'triggers': triggers,
            'situation': '%s|%s' % (mask, ','.join(map(str, zone)))}


def _trap(hits, laid=POINT, flags=FREE_CELL_FLAGS):
    block = {'kind': 'trap', 'effect_id': 400, 'spell_id': CHILD, 'waits': 'trap', 'grades': [1], 'normal': hits}
    return {'ankama_id': TRAP, 'name_en': 'Trap', 'level_requirements': [1], 'description_fr': '',
            'levels': [{'grade': 1, 'flags': flags, 'effects': [_row(400, 'a,A', laid, child=CHILD)]}],
            'damage_templates': {'placed': [block]}}


def _spell(spell_id, *rows):
    return {'ankama_id': spell_id, 'name_en': 'spell %d' % spell_id, 'level_requirements': [1],
            'description_fr': '', 'levels': [{'grade': 1, 'flags': 0, 'effects': list(rows)}]}


def _reader():
    return itemscraper_module('removal_marks')


def _book(move=None, hits=None, laid=POINT, flags=FREE_CELL_FLAGS):
    trap = _trap(hits or [_placed()], laid, flags)
    spells = [trap, _spell(MOVER, move or _row(5, 'A,a')), _spell(HITTING_MOVER, _row(6, 'a,A,*e6052'))]
    reader = _reader()
    placed = {TRAP: reader.trap_hits(trap, list(range(len(hits or [0]))))}
    return reader.read({'Sram': {TRAP, MOVER, HITTING_MOVER}}, spells, 'dofus3',
                       {'Sram': {TRAP, HITTING_MOVER}}, {}, {}, lambda spell, count: {'ap': [2] * count}, placed)


class TheGeneratorTests(SimpleTestCase):

    def test_a_trap_that_needs_a_free_cell_is_a_mark_a_move_sets_off(self):
        sram = _book()['Sram']
        self.assertEqual({TRAP: {'trigger': 'trap', 'rows': [0], 'hits': 1, 'placed': True}}, sram['marks'])
        self.assertEqual({'trap': {MOVER: [1], HITTING_MOVER: [1]}}, sram['removes'])

    def test_a_trap_row_that_spares_the_trap_cell_is_not_its_hit(self):
        self.assertEqual([0], _reader().trap_hits(_trap([_placed(), _placed(RING, mask='a,A')]), [0, 1]))
        self.assertEqual([1], _reader().trap_hits(_trap([_placed(), _placed(CROSS)], CROSS), [0, 1]))

    def test_a_trap_row_read_without_a_zone_is_not_counted_as_its_hit(self):
        zoneless = dict(_placed(), situation='A|')
        self.assertEqual([1], _reader().trap_hits(_trap([zoneless, _placed()]), [0, 1]))

    def test_a_trap_row_that_ticks_at_turn_end_is_not_its_hit(self):
        self.assertEqual([1], _reader().trap_hits(_trap([_placed(triggers='TE'), _placed()]), [0, 1]))

    def test_a_swap_a_teleport_or_an_area_push_sets_off_no_trap(self):
        for move in (_row(8, 'A'), _row(4, 'A'), _row(5, 'A', CROSS)):
            with self.subTest(effect=move['effect_id'], shape=move['zone']['shape']):
                self.assertNotIn(MOVER, _book(move)['Sram']['removes']['trap'])

    def test_a_move_only_on_allies_sets_off_no_trap(self):
        self.assertNotIn(MOVER, _book(_row(5, 'a'))['Sram']['removes']['trap'])

    def test_a_move_made_only_in_a_caster_state_sets_off_no_trap(self):
        self.assertNotIn(MOVER, _book(_row(5, 'A,*E700'))['Sram']['removes']['trap'])

    def test_a_move_the_card_only_shows_sets_off_no_trap(self):
        self.assertNotIn(MOVER, _book(_row(5, 'A', flags=CLIENT_ONLY))['Sram']['removes']['trap'])

    def test_a_cast_that_only_moves_is_listed_to_cast(self):
        self.assertEqual([MOVER], [entry['spell_id'] for entry in _book()['Sram']['casts']])

    def test_a_damaging_trap_laid_under_its_target_stops_the_generator(self):
        with self.assertRaisesRegex(SystemExit, 'spell %d: its trap can be laid under its target' % TRAP):
            _book(flags=THROWN_FLAGS)

    def test_the_sram_traps_are_set_off_by_fear_and_its_pushes_and_pulls(self):
        for version in VERSIONS:
            marks, _hands, _elements = turn_tables(version, 'Sram')
            self.assertEqual({12904, 12908, 12939, 12947}, set(marks['removes']['trap']), version)
            self.assertEqual({12906, 12914, 12916, 12918, 12920, 12921, 12931, 12941, 12942, 12948, 12950},
                             {spell_id for spell_id, mark in marks['marks'].items() if mark.get('placed')}, version)
            self.assertEqual(([0, 1], [1], [0]), tuple(marks['marks'][spell_id]['rows']
                                                       for spell_id in (12921, 12918, 12941)), version)

    def test_vendetta_is_set_off_by_the_arrows_that_push_their_target(self):
        for version in VERSIONS:
            marks, _hands, _elements = turn_tables(version, 'Cra')
            self.assertEqual({32473}, set(marks['marks']), version)
            self.assertEqual({32426, 32531}, set(marks['removes']['trap']), version)


def _stats(version, **more):
    stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
    stats.update(STATS)
    stats.update(more)
    return stats


class TheTurnTests(SimpleTestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.addCleanup(set_current_game_version, 'dofus3')

    def _turn(self, order, version='dofus3', **more):
        turn = same_turn(_stats(version, pshdam=more.pop('pshdam', 0)), castable_spells('Sram', 200, version), 30,
                         [(name, 0) for name in order], game_version=version, **more)
        return turn and [round(damage, 6) for _name, damage in turn]

    def test_a_move_after_the_trap_lands_its_hit(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                (alone,) = self._turn([DEVIOUSNESS], version)
                trap = next(spell for spell in castable_spells('Sram', 200, version) if spell.name == LETHAL_TRAP)
                hit, _later = one_cast_damage(_stats(version), trap.mark_hit, game_version=version)
                self.assertGreater(hit, 0.0)
                self.assertEqual([0.0, round(alone + hit, 6)], self._turn([LETHAL_TRAP, DEVIOUSNESS], version))

    def test_a_move_before_the_trap_lands_nothing(self):
        for version in VERSIONS:
            (alone,) = self._turn([DEVIOUSNESS], version)
            self.assertEqual([alone, 0.0], self._turn([DEVIOUSNESS, LETHAL_TRAP], version), version)

    def test_one_move_lands_one_trap(self):
        for version in VERSIONS:
            _laid, lethal = self._turn([LETHAL_TRAP, FEAR], version)
            _laid, calamity = self._turn([CALAMITY, FEAR], version)
            for order in ([LETHAL_TRAP, CALAMITY, FEAR], [CALAMITY, LETHAL_TRAP, FEAR]):
                *laid, moved = self._turn(order, version)
                self.assertEqual([0.0, 0.0], laid)
                self.assertIn(moved, (lethal, calamity), (version, order))

    def test_each_trap_laid_waits_for_its_own_move(self):
        for version in VERSIONS:
            _laid, lethal = self._turn([LETHAL_TRAP, FEAR], version)
            self.assertEqual([0.0, 0.0, lethal, lethal, 0.0],
                             self._turn([LETHAL_TRAP, LETHAL_TRAP, FEAR, FEAR, FEAR], version), version)

    def test_two_traps_waiting_both_land_with_two_moves_whichever_was_laid_first(self):
        for version in VERSIONS:
            _laid, lethal = self._turn([LETHAL_TRAP, FEAR], version)
            _laid, calamity = self._turn([CALAMITY, FEAR], version)
            for order in ([CALAMITY, LETHAL_TRAP, FEAR, FEAR], [LETHAL_TRAP, CALAMITY, FEAR, FEAR]):
                *laid, first, second = self._turn(order, version)
                self.assertEqual([0.0, 0.0], laid)
                self.assertEqual(sorted((lethal, calamity)), sorted((first, second)), (version, order))

    def test_a_trap_with_a_face_under_half_life_lands_its_face_at_full_life(self):
        for version in VERSIONS:
            trap = next(spell for spell in castable_spells('Sram', 200, version) if spell.name == LETHAL_TRAP)
            digest = trap.spell.get_effects_digest()
            (row,) = [indexes[0] for label, indexes in digest.aggregates
                      if (PLACED_LABEL.match(label).group(2) or '').endswith('of its HP or more')]
            expected = digest.non_crit_dams[len(trap.spell.level_req) - 1][row]
            self.assertEqual([[(expected.min_dam, expected.max_dam)]],
                             [[(effect.min_dam, effect.max_dam) for effect in face]
                              for face in trap.mark_hit.alternatives], version)

    def test_a_push_that_ends_on_a_trap_deals_no_pushback_damage(self):
        for version in VERSIONS:
            pushed = dict(pushback=True, caster_level=200, pshdam=50)
            (alone,) = self._turn([DEVIOUSNESS], version, caster_level=200)
            (alone_pushed,) = self._turn([DEVIOUSNESS], version, **pushed)
            self.assertGreater(alone_pushed, alone, version)
            self.assertEqual(self._turn([LETHAL_TRAP, DEVIOUSNESS], version, caster_level=200),
                             self._turn([LETHAL_TRAP, DEVIOUSNESS], version, **pushed), version)

    def test_the_best_turn_lays_the_trap_before_the_move_that_sets_it_off(self):
        spells = [spell for spell in castable_spells('Sram', 200, 'dofus3') if spell.name in (LETHAL_TRAP, DEVIOUSNESS)]
        total, order = best_turn(_stats('dofus3'), spells, 6, game_version='dofus3')
        self.assertEqual([LETHAL_TRAP, DEVIOUSNESS], [name for name, _damage in order])
        self.assertEqual(round(total, 6), sum(self._turn([LETHAL_TRAP, DEVIOUSNESS])))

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

    def test_the_best_turn_with_traps_matches_every_order_tried(self):
        most = 14
        for version in VERSIONS:
            stats = _stats(version)
            castables = castable_spells('Sram', 200, version)
            for names in ((LETHAL_TRAP, CALAMITY, FEAR, DEVIOUSNESS), (LETHAL_TRAP, CALAMITY, TRICKY_TRAP, FEAR),
                          (LETHAL_TRAP, FRAGMENTATION_TRAP, FEAR)):
                spells = [spell for spell in castables if spell.name in names]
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

    def _trap(self):
        row = SimpleNamespace(min_dam=39, max_dam=43)
        return _castable(2, 3, waiting=[(row, 'trap')], mark={'trigger': 'trap', 'hits': 1, 'placed': True})

    def test_a_trap_a_move_sets_off_is_seen(self):
        hit = SimpleNamespace(min_dam=28, max_dam=31)
        self.assertEqual(1.0, self._share([_castable(1, 3, [[hit]], removes={'trap': 1}), self._trap()]))

    def test_a_trap_no_move_sets_off_still_waits(self):
        hit = SimpleNamespace(min_dam=28, max_dam=31)
        self.assertLess(self._share([_castable(1, 3, [[hit]]), self._trap()]), 1.0)
