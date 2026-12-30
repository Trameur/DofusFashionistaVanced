# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On a tablet the result page keeps the last solutions, the links under the pieces and the set names readable."""
import re

from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import chain_of, declared, read_css, stylesheet, winning

SHEETS = [(name, stylesheet(name)) for name in ('common.css', 'solution.css', 'responsive.css', 'enhanced.css')]


class ResultPageOnATabletTests(SimpleTestCase):

    def test_the_enhanced_actions_of_a_past_solution_have_their_own_row_until_there_is_room(self):
        chain = chain_of((('html', {}), ('body', {}), ('div', {'class': 'solution-history-entry'})),
                         'div', {'class': 'solution-history-actions'}, ['fm-enhanced'])
        self.assertEqual({901: '3 / 1 / auto / span 2', 1024: '3 / 1 / auto / span 2', 1199: '3 / 1 / auto / span 2',
                          1200: '2 / 2'},
                         {width: winning(SHEETS, chain, 'grid-area', width)[0] for width in (901, 1024, 1199, 1200)})

    def test_the_links_under_the_pieces_wrap_as_whole_buttons(self):
        for html_classes in ([], ['fm-enhanced']):
            with self.subTest(html_classes=html_classes):
                chain = chain_of((('html', {}), ('body', {}), ('div', {'class': 'fm-sol-rerun-row'})),
                                 'a', {'class': 'button-thin'}, html_classes)
                self.assertEqual('inline-block', winning(SHEETS, chain, 'display', 768)[0])

    def test_a_stacked_piece_gives_its_name_and_set_the_whole_card(self):
        narrow = re.search(r'@container fm-items \(max-width:699px\)\{(.*?)\n  \}', read_css('modern-solution-parts.css'), re.S)
        self.assertIn('.fm-sol-doll .solution-item-expand-header .solution-item-info{ align-self:stretch; }', narrow.group(1))
