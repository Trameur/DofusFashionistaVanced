# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)

from django.test import SimpleTestCase

from chardata.models import Char
from chardata.options import get_options
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import _ImportPage
from chardata.text_build_import import read_items

EXOS = 'My build - Cra lvl 200\nGelano\nExos: AP 0, MP 0, Range 1'


class EveryColumnIsReadTests(SimpleTestCase):

    def read(self, line):
        return read_items('Gelano\n' + line, 'dofus3', 'en')

    def test_each_spreadsheet_column_keeps_its_points_and_explicit_zero_scroll(self):
        read = self.read('Points: Vitality 200\tStrength 150\tAgility 50\n'
                         'Scrolls: Vitality 0\tStrength 0\tAgility 0')
        expected = {'Vitality': 200, 'Strength': 150, 'Agility': 50}
        self.assertEqual(expected, read['base_points'])
        self.assertEqual(dict.fromkeys(expected, 0), read['base_scrolled'])
        self.assertEqual([], read['ignored'])

    def test_a_narrow_space_is_part_of_the_points_value(self):
        read = self.read('Points: Vitality 1\u202f000')
        self.assertEqual(({'Vitality': 1000}, []), (read['base_points'], read['ignored']))

    def test_thousands_stay_together_on_either_side_of_a_name(self):
        for sep in (' ', '.', ',', '\u00a0', '\u202f'):
            for pattern in ('Vitality 1%s000', '1%s000 Vitality'):
                with self.subTest(sep=sep, pattern=pattern):
                    read = self.read('Points: ' + pattern % sep + ', Strength 50')
                    self.assertEqual({'Vitality': 1000, 'Strength': 50}, read['base_points'])
                    self.assertEqual([], read['ignored'])

    def test_a_part_we_do_not_read_is_reported_and_the_rest_is_kept(self):
        for part, kept in (('Vitality 1,5', {}), ('Vitality 1.5', {}), ('Unknown 20', {}),
                           ('Vitality 200 (201)', {'Vitality': 200})):
            line = 'Points: ' + part + ' / Strength 150'
            with self.subTest(line=line):
                read = self.read(line)
                self.assertEqual([line], read['ignored'])
                self.assertEqual({'Strength': 150, **kept}, read['base_points'])

    def test_a_label_with_nothing_after_it_is_not_reported(self):
        self.assertEqual([], self.read('Points:\nExos:')['ignored'])

    def test_exos_accept_the_same_separators_as_points(self):
        for separator in (', ', ',', ' / ', ';', ' | ', '\t', ' '):
            read = self.read('Exos: ' + separator.join(('AP 0', 'MP 0', 'Range 1')))
            self.assertEqual({'ap_exo': 0, 'mp_exo': 0, 'range_exo': 1}, read['exo_options'])
            self.assertEqual([], read['ignored'])

    def test_the_short_words_for_range_are_read(self):
        for word in ('PO', 'AL', 'RW', 'Port\u00e9e', 'Alcance', 'Reichweite'):
            with self.subTest(word=word):
                read = self.read('Exos: PA 0 / PM 0 / %s 1' % word)
                self.assertEqual({'ap_exo': 0, 'mp_exo': 0, 'range_exo': 1}, read['exo_options'])
                self.assertEqual([], read['ignored'])

    def test_a_count_that_only_retro_can_keep_is_reported_elsewhere(self):
        line = 'Exos: AP 2 / MP 0'
        self.assertEqual([line], self.read(line)['ignored'])
        retro = read_items('Gelano\n' + line, 'retro', 'en')
        self.assertEqual(({'ap_exo': 2, 'mp_exo': 0}, []), (retro['exo_options'], retro['ignored']))

    def test_an_unknown_exo_does_not_hide_the_others(self):
        line = 'Exos: AP 0, Mystery 1, MP 0, Range 1 extra'
        read = self.read(line)
        self.assertEqual({'ap_exo': 0, 'mp_exo': 0, 'range_exo': 1}, read['exo_options'])
        self.assertEqual([line], read['ignored'])


class ExplicitZerosReplaceCreationDefaultsTests(_ImportPage):

    def test_the_confirmed_build_has_only_range_enabled(self):
        self.assertEqual(302, self._post({'text': EXOS, 'confirm': '1'}).status_code)
        options = get_options(Char.objects.get())
        self.assertEqual((False, False, True),
                         (options['ap_exo'], options['mp_exo'], options['range_exo']))
