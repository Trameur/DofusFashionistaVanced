import json
import os
import re

from django.test import SimpleTestCase

from chardata import wakfu_encyclopedia_data as data


class WakfuPinnedOfficialLinesTests(SimpleTestCase):
    """Lines the official site prints for a few items are what the renderer prints."""

    def setUp(self):
        if not os.path.exists(data.database_path()):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')

    def texts(self, item_id, language='fr'):
        return [line.text for line in data.item_detail(item_id, language).lines]

    def test_the_amulet_with_four_plain_stats_prints_them_in_the_games_order(self):
        self.assertEqual(self.texts(2021),
                         ['1 PA', '6 PV', '2 % Coup critique', '9 Maîtrise Élémentaire'])

    def test_a_mastery_line_on_two_random_elements_names_the_count(self):
        self.assertIn('263 Maîtrise sur 2 éléments', self.texts(32478))

    def test_a_mastery_line_on_the_most_random_elements_of_the_data_names_the_count(self):
        conn = data.connect()
        try:
            found = [(json.loads(params), item) for item, params in conn.execute(
                "SELECT e.container, e.params FROM effects e JOIN items i ON i.id = e.container"
                " WHERE e.container_type = 'ITEM_EQUIP' AND e.display != 0 AND i.removed = 0"
                ' AND e.action = 1068 ORDER BY e.container')]
        finally:
            conn.close()
        found = [(params, item) for params, item in found if params[1] == 0]
        count = max(int(params[2]) for params, _item in found)
        if count < 2:
            self.skipTest('no live mastery line on two random elements or more')
        params, item = next(one for one in found if int(one[0][2]) == count)
        self.assertIn('%d Maîtrise sur %d éléments' % (params[0], count), self.texts(item))

    def test_a_state_line_prints_the_state_name_then_its_level(self):
        self.assertEqual(self.texts(29420)[-1], "Pacte d'Anathar I (Niv. 1)")
        self.assertEqual(self.texts(32351)[0], 'Dofus Ébène (Niv. 1)')

    def test_resistances_of_one_value_stand_together_with_no_line_that_reads_as_a_bonus_more(self):
        lines = self.texts(29439)
        start = lines.index('17 Résistance Eau')
        self.assertEqual(lines[start:start + 3], [
            '17 Résistance Eau', '17 Résistance Terre', '17 Résistance Air'])
        self.assertNotIn('17 Résistance', lines)

    def test_masteries_of_one_value_stand_together_with_no_line_that_reads_as_a_bonus_more(self):
        lines = self.texts(self.item_with_a_merged_mastery_line())
        self.assertFalse([one for one in lines if re.fullmatch(r'\d+ Maîtrise', one)], lines)
        values = [one.split()[0] for one in lines if re.match(r'\d+ Maîtrise ', one)]
        self.assertLess(len(set(values)), len(values), lines)

    def test_a_single_element_line_beside_a_group_keeps_its_value(self):
        lines = self.texts(19892)
        self.assertIn('67 Résistance Feu', lines)
        self.assertNotIn('67 Résistance', lines)

    def test_a_value_above_999_groups_its_thousands_as_the_official_page_does(self):
        self.assertEqual(self.texts(31963)[0], '1\u202f051 PV')
        self.assertEqual(self.texts(32106)[1], '1\u202f427 PV')

    def test_each_language_groups_its_thousands_with_its_own_separator(self):
        expected = {'fr': '1\u202f051 PV', 'en': '1,051 HP', 'es': '1\xa0051 PdV',
                    'pt': '1.051 PV', 'de': '1,051 HP'}
        for language, text in expected.items():
            health = next(line for line in data.item_detail(31963, language).lines
                          if line.stat == 'hp')
            self.assertEqual(text, health.text, language)

    def test_a_value_under_1000_is_left_ungrouped_in_every_language(self):
        for language in ('fr', 'en', 'es', 'pt', 'de'):
            text = ' '.join(self.texts(2021, language))
            self.assertNotRegex(text, r'[\u202f,.]\d{3}', language)

    def item_with_a_merged_mastery_line(self):
        conn = data.connect()
        try:
            for (item,) in conn.execute(
                    "SELECT e.container FROM effects e JOIN items i ON i.id = e.container"
                    " WHERE e.container_type = 'ITEM_EQUIP' AND e.display != 0"
                    " AND i.removed = 0 AND e.action IN (122, 123, 124, 125)"
                    " GROUP BY e.container, e.params HAVING COUNT(*) > 1"):
                return item
        finally:
            conn.close()
        self.fail('no live item with two mastery lines of one value')

    def use_texts(self, item_id, language='fr'):
        return [line.text for line in data.item_detail(item_id, language).use_lines]

    def test_a_weapon_prints_its_damage_line(self):
        self.assertEqual(self.use_texts(32333), ['Dommage : 114'])

    def test_a_weapon_with_an_area_prints_its_damage_line_without_the_area(self):
        self.assertEqual(self.use_texts(32490), ['Dommage : 130'])
        self.assertEqual(self.use_texts(32491), ['Dommage : 130'])

    def test_the_normal_and_critical_rows_of_a_weapon_stay_in_their_own_lists(self):
        detail = data.item_detail(32490, 'fr')
        self.assertEqual(['Dommage : 130'], [line.text for line in detail.use_lines])
        self.assertEqual(['Dommage : 163'], [line.text for line in detail.critical_use_lines])

    def test_a_negative_mastery_keeps_its_sign(self):
        self.assertIn('-400 Maîtrise Berserk', self.texts(32490))

    def test_a_health_loss_effect_prints_a_negative_amount_with_the_plural_label(self):
        self.assertEqual(self.texts(6583)[-1], '-15 Points de Vie')
        self.assertEqual(self.texts(6583, 'en')[-1], '-15 Health Points')
        self.assertEqual(self.texts(6583, 'es')[-1], '-15 puntos de vida')
        self.assertEqual(self.texts(6583, 'pt')[-1], '-15 Pontos de Vida')

    def test_every_health_loss_line_follows_the_same_shape(self):
        conn = data.connect()
        try:
            rows = conn.execute(
                "SELECT DISTINCT e.container FROM effects e JOIN items i ON i.id = e.container"
                " WHERE e.action = 21 AND e.container_type = 'ITEM_EQUIP' AND e.display != 0"
                " AND i.removed = 0").fetchall()
        finally:
            conn.close()
        self.assertTrue(rows)
        shape = re.compile(r'^-\d+ Points de Vie$')
        for (item_id,) in rows:
            self.assertTrue(any(shape.match(text) for text in self.texts(item_id)), item_id)
