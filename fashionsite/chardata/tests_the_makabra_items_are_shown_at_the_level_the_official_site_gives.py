# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Makabra items grow from level 0 with no cap in the client; Ankama's site stops at 100."""
import json
import os

from django.test import SimpleTestCase

from chardata import wakfu_encyclopedia_data as data
from fashionistapulp import wakfu_companions, wakfu_solve
from fashionistapulp.structure import get_structure
from fashionistapulp.wakfu_db import OFFICIAL_LEVEL_CAPS

STATE_ACTION = 304


class TheMakabraItemsAreShownAtTheLevelTheOfficialSiteGivesTests(SimpleTestCase):
    def setUp(self):
        if not os.path.exists(data.database_path()):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')

    def test_every_live_item_that_grows_has_a_level_cap(self):
        conn = data.connect()
        self.addCleanup(conn.close)
        growing = set()
        for item, action, params in conn.execute(
                "SELECT e.container, e.action, e.params FROM effects e JOIN items i"
                " ON i.id = e.container WHERE e.container_type = 'ITEM_EQUIP'"
                " AND e.display != 0 AND i.removed = 0 AND i.id NOT IN"
                " (SELECT item FROM item_level_caps)"):
            values = json.loads(params)
            first = 2 if action == STATE_ACTION else 0
            if len(values) > first + 1 and values[first + 1]:
                growing.add(item)
        self.assertEqual(set(), growing)
        caps = dict(conn.execute('SELECT item, cap FROM item_level_caps'))
        self.assertEqual(OFFICIAL_LEVEL_CAPS,
                         {item: caps.get(item) for item in OFFICIAL_LEVEL_CAPS})

    def test_their_lines_are_the_ones_of_the_official_pages_at_level_100_without_the_zeros(self):
        official = {
            12178: ['105 HP', '22 Wisdom'],
            12183: ['1 AP', '75 HP', '10 Elemental Mastery', '2% Critical Hit'],
            12186: ['1 AP', '78 HP', '5 Elemental Resistance'],
            12195: ['105 HP', 'Reflects 10% of damage'],
            12196: ['105 HP', '20 Prospecting'],
            12197: ['Makabraktion Ring (Lvl 100)'],
        }
        for item, lines in official.items():
            detail = data.item_detail(item, 'en')
            self.assertEqual(100, detail.display_level)
            self.assertEqual(lines, [line.text for line in detail.lines], item)

    def test_a_build_counts_them_at_the_level_their_page_shows(self):
        structure = get_structure('wakfu')
        sword = structure.get_item_by_id(12183)
        self.assertEqual(100, wakfu_companions.level_of(wakfu_companions.Levels(), sword))
        self.assertEqual({'ap': 1, 'hp': 75, 'dmg_in_percent': 10, 'ferocity': 2},
                         {structure.get_stat_by_id(stat).key: value
                          for stat, value in sword.stats})
        worn = wakfu_solve.solve_build(
            structure, level=35, elements=('fire',), reach='melee', locked=[(12183, None)],
            seconds=20).worn
        self.assertEqual(12183, worn['FIRST_WEAPON'].id)
        self.assertEqual(100, worn.levels[12183])

    def test_a_text_of_its_own_stays_when_its_first_number_is_0(self):
        lines = [line.text for line in data.item_detail(33395, 'en').lines]
        self.assertTrue([one for one in lines if one.startswith('100% of level')], lines)
