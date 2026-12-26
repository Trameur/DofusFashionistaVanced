from django.test import TestCase

from chardata.tests_a_saved_set_copies_its_own_points_and_scrolls import _SavedSetCopy


class HistoricalCopySettingsTests(_SavedSetCopy, TestCase):

    def test_the_saved_level_and_exo_options_survive_later_edits(self):
        lines = self.copied_text(spent=60, vitality=25, saved_options={'ap_exo': True})
        self.assertIn('lvl 60', lines[0])
        self.assertNotIn('lvl 120', lines[0])
        self.assertIn('Exos: AP 1 / MP 0 / Range 0', lines)
        self.assertIn('Points: Vitality 60', lines)
        self.assertTrue(any(line.startswith('Scrolls: Vitality 25') for line in lines))

    def test_a_generation_without_exo_options_leaves_the_line_out(self):
        lines = self.copied_text(spent=60, vitality=25)
        self.assertFalse(any(line.startswith('Exos: ') for line in lines))
