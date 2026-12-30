# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Every page of a version gives the power stat the same name."""
from types import SimpleNamespace

from django.test import SimpleTestCase
from django.utils import translation

from chardata import forgemagie_view, inventory_view
from chardata.solution_result import (AttributeLine, CapLine, ExactConditionLine,
                                      MaxConditionLine, MinConditionLine)
from chardata.weights_minimums import _get_adv_stat_icon_urls
from fashionistapulp.structure import get_structure, set_current_game_version

NAMES = {
    'retro': {'fr': '% de dommages', 'en': '% Damage', 'de': '% Schaden',
              'es': '% de daños', 'pt': '% de dano'},
    'dofus3': {'fr': 'Puissance', 'en': 'Power', 'de': 'Schlagkraft', 'es': 'Potencia', 'pt': 'Potência'},
}


class PowerNameTests(SimpleTestCase):

    def each(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        for version, names in NAMES.items():
            set_current_game_version(version)
            for language, name in names.items():
                with translation.override(language), self.subTest(version=version, language=language):
                    yield get_structure(version), language, name

    def test_on_the_cards_of_a_build(self):
        for _structure, _language, name in self.each():
            joined = '10%s%s' % ('' if name.startswith('%') else ' ', name)
            self.assertEqual(AttributeLine('pow', 10, 'Power').text, joined)
            self.assertEqual(MinConditionLine('pow', 11, 'Power', None).text, name + ' > 10')
            self.assertEqual(MaxConditionLine('pow', 9, 'Power', None).text, name + ' < 10')
            self.assertEqual(ExactConditionLine('pow', 10, 'Power', None).text, name + ' = 10')
            self.assertIn(name, CapLine('pow', 'Power', 10).text)

    def test_in_the_inventory_and_the_smithmagic_page(self):
        for structure, language, name in self.each():
            item = SimpleNamespace(stats=[(structure.get_stat_by_key('pow').id, 10)],
                                   stat_ranges={}, id=0, type=1)
            row, = inventory_view._editor_rows(structure, item, {}, language)
            self.assertEqual(row['name'], name)
            payload = forgemagie_view._build_stat_payload(
                structure, structure.game_version, language)
            self.assertEqual(payload['pow']['name'], name)

    def test_in_the_combined_minimums_with_both_pictures(self):
        for structure, _language, name in self.each():
            rows = {row['key']: row for row in structure.get_adv_mins()}
            for key in ('powstr', 'powint', 'powcha', 'powagi'):
                self.assertTrue(rows[key]['local_name'].startswith(name + ' + '))
                self.assertEqual(len(_get_adv_stat_icon_urls(structure, rows[key])), 2)

    def test_a_screenshot_reads_the_word_of_the_game_and_the_word_of_the_site(self):
        words = inventory_view._ocr_stat_lexicon(get_structure('retro'))['fr']
        self.assertEqual(words['% de dommages'], 'pow')
        self.assertEqual(words['puissance'], 'pow')
        self.assertEqual(words['dommages'], 'dam')
