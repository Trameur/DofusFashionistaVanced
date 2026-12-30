# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On a phone the smithmagic reference table writes each rune on one line in the classic and enhanced designs, and the rune column of the atelier transcendence table is the wider one."""
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import read_css

PHONE = '@media (max-width: 600px)'


def _blocks(source, media):
    found, start = [], source.find(media)
    while start != -1:
        index = source.index('{', start) + 1
        opening, depth = index, 1
        while depth:
            depth += {'{': 1, '}': -1}.get(source[index], 0)
            index += 1
        found.append(source[opening:index - 1])
        start = source.find(media, index)
    return ' '.join(' '.join(found).split())


class RuneLineTests(SimpleTestCase):

    def test_a_rune_of_the_reference_table_stays_on_one_line(self):
        phone = _blocks(read_css('responsive.css'), PHONE)
        rule = '.fm-table:has(.fm-ref-tier):has(th:nth-child(4)) .fm-ref-tier'
        self.assertIn('html:not(.fm-modern, .fm-enhanced) %s, html.fm-enhanced %s { white-space: nowrap; }'
                      % (rule, rule), phone)

    def test_the_table_scrolls_in_its_own_frame_when_it_is_wider_than_the_phone(self):
        self.assertIn('.fm-table-wrapper { overflow-x: auto;', ' '.join(read_css('responsive.css').split()))

    def test_the_transcendence_runes_take_most_of_the_atelier_table(self):
        for sheet in ('modern.css', 'modern-rest.css'):
            with self.subTest(sheet=sheet):
                phone = _blocks(read_css(sheet), '@media (max-width:700px)')
                self.assertIn('.fm-table:has(.fm-ref-tier):not(:has(th:nth-child(4))) th.fm-cell-runes{ width:62%; }',
                              phone)
