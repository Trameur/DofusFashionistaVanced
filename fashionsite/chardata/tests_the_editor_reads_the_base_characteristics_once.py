# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import json
from unittest import mock

from chardata import fashion_action, util
from chardata.base_stats_view import section_state
from chardata.models import CharBaseStats
from chardata.tests_the_build_details_page_edits_the_base_characteristics import section_data
from chardata.tests_the_build_details_page_shows_live_checks_without_a_solve import INITIAL_STATE, _Checks


class TheEditorReadsTheBaseCharacteristicsOnceTests(_Checks):

    def read_page(self, char):
        with mock.patch.object(CharBaseStats.objects, 'filter', wraps=CharBaseStats.objects.filter) as reads, \
                mock.patch.object(fashion_action, 'get_char_or_raise', wraps=util.get_char_or_raise) as options, \
                mock.patch.object(util, 'get_char_or_raise', wraps=util.get_char_or_raise) as stats:
            html = self.edit_page(char)
        self.assertEqual(1, reads.call_count)
        options.assert_not_called()
        stats.assert_not_called()
        state = json.loads(INITIAL_STATE.search(html).group(1))
        self.assertEqual(section_data(html)['values'], state['base']['values'])
        return state

    def test_only_the_form_and_discard_lower_a_scroll_above_the_cap(self):
        for automatic in (True, False):
            with self.subTest(automatic=automatic):
                char = self.create('dofus3')
                char.allow_points_distribution = automatic
                char.save()
                vitality = CharBaseStats.objects.filter(char=char, stat='Vitality')
                vitality.update(scrolled_value=130, total_value=157)
                char = self.give_a_set(char)
                before = self.read_page(char)
                self.assertFalse(before['checks']['changed'])
                self.assertEqual(100, before['base']['values']['scrolled_vit'])
                self.assertEqual(27, before['base']['values']['points_vit'])
                vitality.update(scrolled_value=131, total_value=158)
                after = self.read_page(char)
                self.assertEqual(before['base'], after['base'])
                self.assertTrue(after['checks']['changed'])

    def test_a_partial_save_checks_the_new_scroll_and_keeps_the_points(self):
        char = self.create('dofus3')
        CharBaseStats.objects.filter(char=char, stat='Vitality').update(
            scrolled_value=25, total_value=42)
        char.allow_points_distribution = True
        char.save()
        char = self.give_a_set(char)
        self.assertFalse(self.read_page(char)['checks']['changed'])
        with mock.patch.object(CharBaseStats.objects, 'filter', wraps=CharBaseStats.objects.filter) as reads:
            state = self.save(char, [('setup_details', 'v1'), ('setup_base_field', 'scrolled_vit'),
                                     ('scrolled_vit', '30'), ('points_vit', '0')]).json()
        self.assertEqual(2, reads.call_count)
        self.assertEqual(30, state['base']['values']['scrolled_vit'])
        self.assertEqual(17, state['base']['values']['points_vit'])
        self.assertTrue(state['checks']['changed'])
        self.assertEqual(state['base'], self.read_page(char)['base'])

    def test_missing_rows_still_show_zero_without_a_set(self):
        char = self.create('dofus3')
        CharBaseStats.objects.filter(char=char, stat='Wisdom').delete()
        with self.assertNumQueries(1):
            expected = section_state(char)
        self.assertEqual(0, expected['values']['points_wis'])
        self.assertEqual(0, expected['values']['scrolled_wis'])
        self.assertEqual(expected, self.read_page(char)['base'])
