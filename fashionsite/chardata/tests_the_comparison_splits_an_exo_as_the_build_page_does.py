# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The comparison takes the exo points of a build from its pieces, as the build page does."""

import json
import re
from unittest import skipIf

from chardata.lock_forbid import set_stat_overrides
from chardata.node_for_tests import NODE, run_node
from chardata.tests_a_build_sent_in_the_roxx_norm_comes_back_the_same import _NormRoundTrip
from chardata.tests_a_cancelled_malus_comes_back_from_the_copied_text import malus_piece

EVAL = "console.log(JSON.stringify(eval('(' + process.argv[1] + ')')))"


@skipIf(NODE is None, 'node is not installed')
class TheComparisonSplitsAnExoTests(_NormRoundTrip):

    def test_the_points_are_those_of_each_build(self):
        piece, stat = malus_piece(self.structure, 'range')
        chars = [self.make([piece.ankama_id], 'Iop', {'ap_exo': False, 'mp_exo': False, 'range_exo': option})[0]
                 for option in (False, True)]
        set_stat_overrides(chars[0], {piece.id: {stat.id: 0}})
        pages = [self.client.get('/solution/%d/' % char.id).context for char in chars]
        html = self.client.get('/compare_sets/%d/%d/' % tuple(char.id for char in chars)).content.decode('utf-8')
        shown = [run_node(EVAL, found, {})
                 for found in re.findall(r'allExoPoints\[compareCharId\] = (.*?);\s*allStatSources', html, re.S)]
        self.assertEqual([json.loads(page['piece_exos_json'])['points'] for page in pages], shown)
        self.assertEqual([1, 1], [points['range'] for points in shown])
