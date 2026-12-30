# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Each label of the smithmagic page carries its colon, after a non-breaking space in French."""
import re

from django.test import TestCase

from chardata.forgemagie_view import DRACORUNE_UI, LOCALIZED_UI
from chardata.smithmagic_script_for_tests import run_on_smithmagic

LABELS = ('label', 'wb_add_exo', 'inv_save', 'inv_save_smithed', 'sim_mode_label', 'sim_rune_label', 'sim_chance',
          'sim_profit', 'sim_sink', 'sim_throws', 'sim_criticals', 'sim_suggested', 'sim_runes_cost',
          'sim_total_cost', 'total_sink', 'total_needed', 'total_balance')


class ALabelCarriesItsColonTests(TestCase):

    def test_the_colon_is_in_the_text_of_each_language(self):
        for language, texts in LOCALIZED_UI.items():
            ending = r'[^\s:]\u00a0:$' if language == 'fr' else r'[^\s:]:$'
            for text in [texts[key] for key in LABELS] + [DRACORUNE_UI[language]['pick']]:
                self.assertRegex(text, ending, language)

    def test_no_french_label_of_the_page_touches_its_colon(self):
        page = self.client.get('/forgemagie/', HTTP_ACCEPT_LANGUAGE='fr').content.decode('utf-8')
        self.assertIn(LOCALIZED_UI['fr']['sim_mode_label'], page)
        shown = re.findall(r'<(?:label|span)[^>]*>([^<{]*:)\s*</', re.sub(r'<script.*?</script>', '', page, flags=re.S))
        self.assertGreaterEqual(len(shown), 3)
        self.assertIn('Rune Vi\u00a0: +5 / 1', page)
        self.assertNotRegex(page, r'[^\u00a0\s]: \+\d')
        shown += run_on_smithmagic(page, """
            $('fm-sim-start').click();
            throwRune('str', 2, 'sc');
            throwRune('str', 2, 'ec');
            type($('fm-sim-sale-price'), 10);
            return ['fm-totals', 'fm-sim-meters', 'fm-sim-chance', 'fm-sim-profit-lines', 'fm-sim-history']
                .map(function (id) { return $(id).text; });""", lang='fr')
        for text in shown:
            self.assertIn('\u00a0:', text)
            self.assertNotRegex(text, r'[^\u00a0\s]:|::')
