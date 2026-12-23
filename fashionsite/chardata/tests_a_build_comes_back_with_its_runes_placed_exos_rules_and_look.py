# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Our file and our share link bring back the runes, the placed exos, the TemporiX rules and the preview's look of a build."""

import copy
import json

from chardata import fashionista_build
from chardata.complete_build_fixtures import COLORS, CompleteBuildTestCase
from chardata.encoded_char_id import encode_char_id
from chardata.solution import get_solution
from chardata.tests_an_exported_build_comes_back_the_same import _prefix

GAMES = ('dofus3', 'beta', 'dofus2', 'touch', 'retro')


class RunesPlacedExosRulesAndLookTests(CompleteBuildTestCase):

    def _assert_the_same(self, original, held, copied):
        self.assertEqual(held, self.held_by(copied))
        self.same_beside_the_pieces(original, copied)
        self.assertEqual((COLORS, 'hat'), (copied.colors, copied.hidden_parts))
        self.assertEqual(get_solution(original).get_stats_total(),
                         get_solution(copied).get_stats_total())

    def test_our_file_brings_them_back(self):
        for game in GAMES:
            with self.subTest(game):
                char, held = self.complete(game)
                _preview, copied = self.paste(game, json.dumps(self._export(char)))
                self._assert_the_same(char, held, copied)

    def test_our_share_link_brings_them_back(self):
        for game in GAMES:
            with self.subTest(game):
                char, held = self.complete(game)
                _preview, copied = self.paste(game, 'https://dofusfashionista.gg%s/s/Essai/%s/' % (
                    _prefix(game), encode_char_id(char.id)))
                self._assert_the_same(char, held, copied)

    def test_the_preview_names_the_transcendence_rune(self):
        char, held = self.complete('dofus3')
        preview, _copied = self.paste('dofus3', json.dumps(self._export(char)))
        self.assertContains(preview, 'id="import-link-transcendences"')

    def test_a_rune_or_an_exo_the_piece_cannot_hold_is_left_out_and_said(self):
        char, held = self.complete('dofus3')
        sent = self._export(char)
        weapon = next(entry for entry in sent['items']
                      if isinstance(entry, dict) and 'transcendence' in entry)
        weapon.update(transcendence=1, dracorune='power>nothing', exo='vit')
        sent['temporix'] = True
        sent['look'] = {'colors': ['red'], 'hidden': ['hat']}
        read = fashionista_build.check(copy.deepcopy(sent))
        codes = [warning['code'] for warning in read.warnings]
        self.assertEqual(2, codes.count('rune_not_on_piece'))
        for code in ('exo_not_on_piece', 'temporix_not_in_game', 'look_ignored'):
            self.assertIn(code, codes)
        self.assertEqual([], read.build['transcendences'])
        self.assertEqual({'hidden': ['hat']}, read.build['look'])

    def test_a_file_whose_exo_sits_on_a_piece_needs_no_exo_options(self):
        char, held = self.complete('dofus3')
        sent = self._export(char)
        del sent['exos']
        read = fashionista_build.check(sent)
        self.assertIs(True, read.build['exo_options']['ap_exo'])
