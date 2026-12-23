# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import chain_of, declared, stylesheet, winning

DESIGNS = {'classic': ('fm-dark',), 'enhanced': ('fm-enhanced', 'fm-dark')}


class TheDifferenceColumnOfTheSpellPreviewTest(SimpleTestCase):

    def test_the_word_and_its_figure_are_not_parted(self):
        self.assertEqual(('nowrap', False), declared(
            stylesheet('compare.css'), 'td[name^="spell_damage_"][name$="_diff"]', 'white-space'))

    def test_the_spell_names_give_it_the_room_on_a_phone(self):
        sheets = [('compare.css', stylesheet('compare.css'))]
        for design, classes in DESIGNS.items():
            cell = chain_of([('html', {}), ('tr', {})], 'td', {'class': 'compare-spell-name-cell'}, classes)
            with self.subTest(design=design):
                self.assertEqual({390: '84px', 1400: '140px'},
                                 {width: winning(sheets, cell, 'min-width', width)[0] for width in (390, 1400)})
