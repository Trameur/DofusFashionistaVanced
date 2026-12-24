import contextlib
import os

from django.test import SimpleTestCase

from fashionistapulp import wakfu_companions, wakfu_legality, wakfu_sublimations
from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_game_text, wakfu_solution_page
from chardata.wakfu_invented_sublimation_model import (
    FERO_HELM, LEVEL, SublimationModelCase)

CRIMSON_DOFUS = 33395
RECOMPUTED = 999


class ALineWorthAShareOfTheLevelIsCountedTests(SublimationModelCase):
    def setUp(self):
        super().setUp()
        self.invent().ITEM_SHARES = {FERO_HELM: (('melee_dmg', 50),)}

    def test_the_set_and_the_rules_read_it_at_the_level_of_the_wearer(self):
        build, worn = self.sublimate({'melee_dmg': 1000, 'hp': 1}, sublimations=None)
        self.assertEqual(FERO_HELM, worn['HEAD'].id)
        self.assert_objective_is_read_back(build, worn)
        total = worn.sheet_totals['melee_dmg']
        self.assertLessEqual(LEVEL // 2, total)
        self.assertEqual([], self.rules_broken(worn, minimums={'melee_dmg': total}))
        self.assertIn(wakfu_legality.MINIMUM,
                      self.rules_broken(worn, minimums={'melee_dmg': total + 1}))

    def test_half_a_point_is_dropped(self):
        self.assertEqual([('melee_dmg', 22)], wakfu_sublimations.item_shares(FERO_HELM, 45))
        self.assertEqual([], wakfu_sublimations.item_shares(FERO_HELM + 1, 45))


class TheGamesOwnLinesTests(SimpleTestCase):
    def setUp(self):
        from fashionistapulp.structure import get_structure
        block_read = wakfu_sublimations.load()
        if not os.path.exists(data.database_path()) or block_read is None:
            self.skipTest('no Wakfu database or block built; run update_data_wakfu.py')
        self.structure = get_structure('wakfu')
        self.shares = block_read.ITEM_SHARES

    def test_every_such_line_of_a_piece_the_site_offers_is_read(self):
        with contextlib.closing(data.connect()) as conn:
            held = {item for item, in conn.execute(
                "SELECT container FROM effects WHERE action = ?"
                " AND container_type = 'ITEM_EQUIP'", (RECOMPUTED,))}
        offered = {item for item in held if self.structure.get_item_by_id(item)}
        self.assertEqual({CRIMSON_DOFUS}, offered)
        self.assertEqual(offered, set(self.shares))

    def test_the_crimson_dofus_gives_its_wearers_level_in_mastery(self):
        item = self.structure.get_item_by_id(CRIMSON_DOFUS)
        for level in (170, 245):
            lines = {self.structure.get_stat_by_id(ident).key: value for ident, value
                     in wakfu_companions.worn_lines(self.structure, item, None, level)}
            self.assertEqual({'ap': 1, 'ferocity': 3, 'dmg_in_percent': level}, lines)

    def test_a_build_shows_the_level_of_its_character_in_the_line(self):
        item = self.structure.get_item_by_id(CRIMSON_DOFUS)
        with contextlib.closing(data.connect()) as conn:
            for language in ('en', 'fr', 'es', 'pt'):
                lines = wakfu_solution_page.Lines(
                    wakfu_game_text.TextSource(conn, language),
                    [('ITEM_EQUIP', CRIMSON_DOFUS)], 230)
                texts = [one['text'] for one in wakfu_solution_page.shown_lines(lines, item, 170)]
                with self.subTest(language=language):
                    self.assertEqual(1, len([one for one in texts if '(230)' in one]), texts)
                    self.assertFalse([one for one in texts if '(63)' in one])
