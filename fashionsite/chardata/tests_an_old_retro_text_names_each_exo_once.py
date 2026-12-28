# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The text of a Retro build solved before the exo count names the exo of a worn piece on that piece alone."""

import pickle

from django.test import RequestFactory
from django.utils import translation

from chardata.char_blobs import read_char_blob
from chardata.lock_forbid import set_stat_overrides
from chardata.solution import get_solution
from chardata.solution_view import _build_share_text
from chardata.tests_a_build_sent_in_the_roxx_norm_comes_back_the_same import _NormRoundTrip
from chardata.tests_a_cancelled_malus_comes_back_from_the_copied_text import malus_piece
from fashionistapulp.exo_options import takes_an_exo
from fashionistapulp.structure import set_current_game_version


class AnOldRetroTextTests(_NormRoundTrip):

    version = 'retro'

    def line(self, piece, typed):
        """(AP exos the total counts, the exo line of the text)."""
        char, _items = self.make([piece.ankama_id], 'Iop', {'ap_exo': 1, 'mp_exo': 0, 'range_exo': 0})
        minimal = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
        del minimal.exo_option_tops_owned
        char.minimal_solution = pickle.dumps(minimal)
        char.save()
        set_current_game_version('retro')
        ap = self.structure.get_stat_by_key('ap').id
        if typed is not None:
            set_stat_overrides(char, {piece.id: {ap: typed}})
        solution = get_solution(char)
        with translation.override('en'):
            text = _build_share_text(RequestFactory().get('/'), char, solution)
        return solution.exo_points['ap'], [line for line in text.splitlines() if line.startswith('Exos')]

    def test_an_exo_typed_on_a_piece_is_not_named_twice(self):
        malus, stat = malus_piece(self.structure, 'ap')
        plain = next(item for item in self.structure.get_items_list()
                     if stat.id not in dict(item.stats) and takes_an_exo(self.structure, item)
                     and not item.removed and item.ankama_id
                     and self.structure.get_item_by_ankama_id(item.ankama_id) is item)
        for piece, typed in ((malus, 0), (plain, 1)):
            with self.subTest(piece=piece.name):
                self.assertEqual((1, ['Exos: AP 0 / MP 0 / Range 0']), self.line(piece, typed))

    def test_an_exo_no_piece_holds_stays_named(self):
        malus, _stat = malus_piece(self.structure, 'ap')
        self.assertEqual((1, ['Exos: AP 1 / MP 0 / Range 0']), self.line(malus, None))
