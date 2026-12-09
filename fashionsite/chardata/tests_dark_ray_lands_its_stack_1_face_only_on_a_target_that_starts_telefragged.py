# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Dark Ray lands its Stack 1 face, one Telefrag enemy, only on a target that starts the turn in Telefrag: no cast of the turn telefrags the target, since a Telefrag needs a swap the turn has no board for."""
from django.test import SimpleTestCase

from chardata.spell_combo import Castable, best_turn, castable_spells
from chardata.spell_reference import (get_spell_reference, lasting_target_states,
                                      target_state_face, target_state_moves)
from chardata.tests import itemscraper_module
from fashionistapulp.structure import get_structure, set_current_game_version

DARK_RAY, CLOCK, XELORS_PUNCH = 13253, 13256, 13252
TELEFRAG = 251
VERSIONS = ('dofus3', 'beta')


def _stats(version):
    stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
    stats.update({'int': 800, 'pow': 100, 'firedam': 40, 'ap': 12})
    return stats


def _xelor(version, *spell_ids):
    set_current_game_version(version)
    found = {spell.spell_id: spell for spell in castable_spells('Xelor', 200, version)}
    return [found[spell_id] for spell_id in spell_ids]


def _ranges(castable, group):
    return [(row.min_dam, row.max_dam)
            for row in Castable(castable.spell, 2, False, group=group).hits]


class DarkRayOnATelefragTargetTests(SimpleTestCase):

    def test_dark_ray_grows_on_the_telefrag_state(self):
        for version in VERSIONS:
            self.assertEqual(TELEFRAG, target_state_face(version, DARK_RAY), version)

    def test_no_xelor_cast_telefrags_the_target_and_the_consumers_take_it(self):
        for version in VERSIONS:
            moves = {entry['name']['en']: target_state_moves(version, entry['id'])
                     for entry in get_spell_reference(version)['Xelor']}
            self.assertEqual(set(), {name for name, (given, _taken) in moves.items()
                                     if TELEFRAG in given}, version)
            self.assertIn(TELEFRAG, moves['Dark Ray'][1])
            self.assertIn(TELEFRAG, moves['Clock'][1])
            self.assertNotIn(TELEFRAG, lasting_target_states(version, 'Xelor'))

    def test_a_cast_on_the_fighters_a_teleport_swapped_gives_no_state(self):
        store = itemscraper_module('store_spell_reference')
        give = {'effect_id': 950, 'value': 7, 'target_mask': 'A'}
        children = {9: [{'grade': 1, 'effects': [give]}]}
        swapped = {'effect_id': 1160, 'dice': {'min': 9, 'max': 1}, 'target_mask': 'a,A,T'}
        self.assertEqual((set(), set(), set()),
                         store._target_state_moves([swapped], {7}, children.get))
        plain = dict(swapped, target_mask='a,A')
        self.assertEqual(({7}, set(), set()),
                         store._target_state_moves([plain], {7}, children.get))

    def test_the_telefrag_face_is_the_stack_1_rows(self):
        for version in VERSIONS:
            dark_ray, = _xelor(version, DARK_RAY)
            self.assertEqual(TELEFRAG, dark_ray.face_target_state)
            self.assertEqual(_ranges(dark_ray, 'Stack 1'),
                             [(row.min_dam, row.max_dam) for row in dark_ray.state_view.hits])
            self.assertEqual(_ranges(dark_ray, 'Stack 0'),
                             [(row.min_dam, row.max_dam) for row in dark_ray.hits])
            self.assertNotEqual(_ranges(dark_ray, 'Stack 0'), _ranges(dark_ray, 'Stack 1'))

    def test_dark_ray_reads_stack_0_unless_the_target_starts_in_telefrag(self):
        for version in VERSIONS:
            punch, dark_ray = _xelor(version, XELORS_PUNCH, DARK_RAY)
            stats = _stats(version)
            bare = best_turn(stats, [dark_ray], dark_ray.cost, game_version=version)[0]
            telefrag = best_turn(stats, [dark_ray], dark_ray.cost, game_version=version,
                                 target_states={TELEFRAG})[0]
            self.assertGreater(bare, 0)
            self.assertGreater(telefrag, bare)
            _total, order = best_turn(stats, [punch, dark_ray], punch.cost + dark_ray.cost,
                                      game_version=version)
            self.assertAlmostEqual(bare, dict(order)['Dark Ray'])

    def test_clock_before_dark_ray_consumes_the_telefrag(self):
        for version in VERSIONS:
            clock, dark_ray = _xelor(version, CLOCK, DARK_RAY)
            stats = _stats(version)
            telefrag = best_turn(stats, [dark_ray], dark_ray.cost, game_version=version,
                                 target_states={TELEFRAG})[0]
            _total, order = best_turn(stats, [clock, dark_ray], clock.cost + dark_ray.cost,
                                      game_version=version, target_states={TELEFRAG})
            self.assertEqual(['Dark Ray', 'Clock'], [name for name, _ in order], version)
            self.assertAlmostEqual(telefrag, order[0][1])
