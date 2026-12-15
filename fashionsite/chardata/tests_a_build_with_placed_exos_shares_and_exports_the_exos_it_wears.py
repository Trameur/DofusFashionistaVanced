# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Where the solve placed each exo on a piece, the share text and the fashionista-build export name the exos the build wears, not the options asked, so a copy read back counts the same points; a build saved before keeps sending its options."""

import pickle

from django.utils import translation

from chardata.char_blobs import read_char_blob
from chardata.solution import get_solution
from chardata.solution_view import _share_exo_line
from chardata.tests_an_exported_build_comes_back_the_same import (
    POINTS, _RoundTrip, _example_items)
from fashionistapulp.structure import get_structure, set_current_game_version

ALL_ASKED = {'ap_exo': True, 'mp_exo': True, 'range_exo': True}


class ABuildWithPlacedExosSharesAndExportsTheExosItWearsTests(_RoundTrip):

    def _original(self, placed):
        char = self._build('dofus3', _example_items('dofus3'), 'Iop', 200,
                           dict.fromkeys(POINTS, 100), {}, dict(ALL_ASKED))
        if placed is not None:
            minimal = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
            minimal.placed_exos = placed(minimal.item_per_slot)
            char.minimal_solution = pickle.dumps(minimal)
            char.save()
        return char

    def _mp_on_a_piece_without_mp(self, item_per_slot):
        structure = get_structure('dofus3')
        mp = structure.get_stat_by_key('mp').id
        slot, item_id = next((slot, item_id) for slot, item_id in sorted(item_per_slot.items())
                             if item_id and slot != 'mount'
                             and mp not in dict(structure.get_item_by_id(item_id).stats))
        return {slot: (item_id, 'mp')}

    def _gear(self, char, key):
        set_current_game_version(char.game_version)
        try:
            return get_solution(char).get_stats_gear()[key]
        finally:
            set_current_game_version('dofus3')

    def test_the_export_names_the_exos_the_solve_placed(self):
        payload = self._export(self._original(self._mp_on_a_piece_without_mp))
        self.assertEqual({'ap': False, 'mp': True, 'range': False}, payload['exos'])

    def test_a_solve_that_placed_none_exports_none(self):
        payload = self._export(self._original(lambda _slots: {}))
        self.assertEqual({'ap': False, 'mp': False, 'range': False}, payload['exos'])

    def test_a_build_saved_before_the_placement_exports_its_options(self):
        payload = self._export(self._original(None))
        self.assertEqual({'ap': True, 'mp': True, 'range': True}, payload['exos'])

    def test_the_copy_read_back_counts_the_same_points(self):
        for placed in (lambda _slots: {}, self._mp_on_a_piece_without_mp):
            with self.subTest(placed=placed):
                original = self._original(placed)
                _preview, copy = self._send_back_and_confirm(self._export(original), 'Iop')
                for key in ('ap', 'mp', 'range'):
                    self.assertEqual(self._gear(original, key), self._gear(copy, key), key)

    def test_the_share_text_names_the_exos_the_solve_placed(self):
        cases = ((self._mp_on_a_piece_without_mp, 'Exos: AP 0 / MP 1 / Range 0'),
                 (lambda _slots: {}, 'Exos: AP 0 / MP 0 / Range 0'),
                 (None, 'Exos: AP 1 / MP 1 / Range 1'))
        for placed, line in cases:
            with self.subTest(line=line):
                char = self._original(placed)
                set_current_game_version('dofus3')
                with translation.override('en'):
                    self.assertEqual(line, _share_exo_line(char, get_solution(char)))
