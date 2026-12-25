# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The closest set a failure page shows and keeps wears the runes its solve chose and the Retro exos it counted, through the session's JSON."""

from copy import deepcopy
from types import SimpleNamespace

from chardata.closest_set import closest_minimal
from chardata.dracorune_fixtures import (BetaModelTestCase, SmallModel, bare, build_input, element_move,
                                         piece)
from chardata.fashion_action import _closest_found
from chardata.tests_the_closest_set_keeps_the_exos_its_solve_placed import through_the_session
from chardata.transcendence_fixtures import plain_piece, trans_input
from fashionistapulp.modelresult import ModelResultMinimal, model_result_from_minimal
from fashionistapulp.structure import get_structure, set_current_game_version


class TheClosestSetKeepsTheRunesItsSolvePlacedTests(BetaModelTestCase):

    def kept(self, model, model_input):
        """(the solve's set, the same set back from the session)."""
        solved = self.solve(model, model_input)
        return solved, closest_minimal(through_the_session(_closest_found(model, [])), model_input)

    def test_a_dracorune_stays_on_its_piece(self):
        source, target = element_move()
        solved, kept = self.kept(SmallModel([piece('Hat', {source: 50})]),
                                 build_input({target: 1}, 1))
        self.assertTrue(solved.dracorunes)
        self.assertEqual(solved.dracorunes, kept.dracorunes)

    def test_a_transcendence_rune_stays_on_its_piece(self):
        solved, kept = self.kept(SmallModel([piece('Hat', {'vit': 100})]), trans_input({'ap': 1000}, 1))
        self.assertTrue(solved.transcendences)
        self.assertEqual(solved.transcendences, kept.transcendences)

    def test_two_copies_of_a_ring_keep_their_own_rune_and_exo(self):
        ring = plain_piece('Ring', {})
        model_input = build_input({})
        minimal = ModelResultMinimal.from_item_id_list([ring.id, ring.id], model_input.get_old_input(), {})
        minimal.transcendences = {'ring1': (ring.id, 7)}
        minimal.placed_exos = {'ring2': (ring.id, 'ap')}
        model = SimpleNamespace(
            get_result_minimal=lambda: minimal, get_shortfall=lambda _shortfalls: 0, get_stats=dict,
            get_candidate_pool=dict, get_search_state=lambda: {'values': {}})
        kept = closest_minimal(through_the_session(_closest_found(model, [])), model_input)
        self.assertEqual((minimal.transcendences, minimal.placed_exos),
                         (kept.transcendences, kept.placed_exos))

    def test_an_entry_kept_before_the_runes_reads_as_before(self):
        minimal = closest_minimal(through_the_session({'items': [], 'stats': {}}), build_input({}))
        self.assertEqual((None, None, None),
                         (minimal.dracorunes, minimal.transcendences, minimal.exo_assumed))


class TheClosestRetroSetKeepsTheExosItsSolveCountedTests(BetaModelTestCase):

    def test_the_only_forgeable_piece_shows_the_exo_the_solve_took(self):
        set_current_game_version('retro')
        hat = next(item for item in get_structure('retro').get_available_items_list()
                   if item.forgeable and item.set is None
                   and get_structure('retro').get_type_name_by_id(item.type) == 'Hat')
        model = SmallModel([bare(deepcopy(hat), {'vit': 1})])
        model_input = build_input({'ap': 1, 'mp': 1000, 'vit': 1})
        model_input.options = dict(model_input.options, ap_exo=True, mp_exo=True)
        solved = self.solve(model, model_input)
        kept = closest_minimal(through_the_session(_closest_found(model, [])), model_input)
        totals = [model_result_from_minimal(one).get_stats_total() for one in (solved, kept)]
        self.assertEqual([(0, 1), (0, 1)], [(one['ap'], one['mp']) for one in totals])
