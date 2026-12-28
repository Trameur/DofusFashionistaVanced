# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An exo saved as +1 on a piece that removes a point is shown as the 0 the total counts, and stays stored as it was."""

import json

from chardata.lock_forbid import get_stat_overrides, set_stat_overrides
from chardata.solution import get_solution
from chardata.tests_a_build_sent_in_the_roxx_norm_comes_back_the_same import _NormRoundTrip, _prefix
from chardata.tests_a_cancelled_malus_comes_back_from_the_copied_text import malus_piece
from fashionistapulp.structure import get_structure, set_current_game_version


class AnExoSavedAboveAMalusTests(_NormRoundTrip):

    def test_the_page_and_the_text_show_zero(self):
        for version in ('dofus3', 'beta', 'dofus2', 'touch'):
            with self.subTest(version=version):
                self.version, self.structure = version, get_structure(version)
                piece, stat = malus_piece(self.structure, 'range')
                char, _items = self.make([piece.ankama_id], 'Iop',
                                         {'ap_exo': False, 'mp_exo': False, 'range_exo': False})
                set_current_game_version(version)
                before = get_solution(char).get_stats_gear()['range']
                set_stat_overrides(char, {piece.id: {stat.id: 1}})
                page = self.client.get('%s/solution/%d/' % (_prefix(version), char.id))
                self.assertEqual(before + 1, json.loads(page.context['stats_gear_json'])['range'])
                self.assertEqual(['+0 Range'], [line.strip() for line in page.context['share_text'].splitlines()
                                                if line.endswith(' Range') and line.startswith(' ')])
                char.refresh_from_db()
                self.assertEqual({piece.id: {stat.id: 1}}, get_stat_overrides(char))
