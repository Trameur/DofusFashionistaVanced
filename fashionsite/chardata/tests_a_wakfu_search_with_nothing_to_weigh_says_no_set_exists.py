# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A Wakfu search left without a piece, an aptitude, a rune, a sublimation or a passive to weigh
ends like any other search without a set, and not on a server error."""

import os
import time

from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_search
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char
from fashionistapulp.structure import get_structure


class AWakfuSearchWithNothingToWeighTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        if not os.path.exists(data.database_path()):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')

    def test_no_set_exists_with_or_without_a_minimum(self):
        every = tuple(item.id for item in get_structure('wakfu').get_items_list())
        for preset in ('damage_melee_single', 'tank', 'heal', 'mule'):
            for minimums in (None, {'ap': 12}):
                with self.subTest(preset=preset, minimums=minimums):
                    asked = wakfu_search.Search(make_char(self.owner, level=50, preset=preset))
                    asked.arguments.update(
                        forbidden=every, minimums=minimums, aptitudes=None, runes='none',
                        sublimations='none', passives='none')
                    with self.assertRaises(wakfu_search.NoSet) as none:
                        asked.run(time.monotonic() + 60)
                    self.assertEqual(wakfu_search.INFEASIBLE, none.exception.cause)
