# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Controls that stand side by side keep a gap, and framed encyclopedia links keep their text off the frame."""
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import chain_of, stylesheet, winning

SHEETS = [(name, stylesheet(name)) for name in ('encyclopedia.css', 'responsive.css', 'wakfu-encyclopedia.css', 'enhanced.css')]
ROOT = (('html', {}), ('body', {}))


class GapTests(SimpleTestCase):

    def test_the_ban_buttons_stand_off_their_field(self):
        sheets = [('exclusions.css', stylesheet('exclusions.css'))]
        for button in ('button-forbid', 'button-forbid-resource'):
            found = winning(sheets, chain_of(ROOT, 'button', {'id': button}, []), 'margin-left', 1280)
            self.assertEqual('8px', found and found[0])

    def test_the_gender_choices_have_a_gap(self):
        sheets = [('forms.css', stylesheet('forms.css'))]
        found = winning(sheets, chain_of(ROOT, 'div', {'class': 'setup-sex'}, []), 'gap', 390)
        self.assertEqual('4px 16px', found and found[0])

    def test_the_enhanced_links_keep_their_text_off_the_frame(self):
        for parent in ('encyclopedia-hub-links', 'encyclopedia-hub-links wakfu-families', 'encyclopedia-card'):
            for width in (390, 1280):
                with self.subTest(parent=parent, width=width):
                    chain = chain_of(ROOT + (('nav', {'class': parent}),), 'a',
                                     {'class': 'encyclopedia-page-link'}, ['fm-enhanced'])
                    self.assertEqual('5px 10px', winning(SHEETS, chain, 'padding', width)[0])
