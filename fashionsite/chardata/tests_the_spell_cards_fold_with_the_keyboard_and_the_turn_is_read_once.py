# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import io
import os
import re

from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import declared, stylesheet

HERE = os.path.dirname(os.path.abspath(__file__))
DESIGNS = {'classic': (), 'enhanced': ('fm-enhanced',), 'atelier': ('fm-modern',)}


def template():
    with io.open(os.path.join(HERE, 'templates', 'chardata', 'spells.html'), encoding='utf-8') as handle:
        return handle.read()


class TheSpellCardsFoldWithTheKeyboardTests(SimpleTestCase):

    def test_the_spell_name_is_a_focusable_button_that_says_whether_the_card_is_open(self):
        tag = re.search(r'<b class="spell-fold"[^>]*>', template())
        self.assertIsNotNone(tag)
        for attribute in ('role="button"', 'tabindex="0"', 'aria-expanded="true"'):
            self.assertIn(attribute, tag.group(0))

    def test_enter_and_space_fold_the_card_and_the_fold_updates_the_state(self):
        source = template()
        handler = re.search(r"header\.on\('keydown', '\.spell-fold', function\(e\) \{(.*?)\n        \}\);", source, re.S)
        self.assertIsNotNone(handler)
        for part in ("e.key == 'Enter'", "e.key == ' '", 'e.preventDefault()', "header.trigger('click')"):
            self.assertIn(part, handler.group(1))
        self.assertIn("header.find('.spell-fold').attr('aria-expanded', open ? 'false' : 'true')", source)

    def test_the_focused_spell_name_shows_a_ring(self):
        self.assertEqual('2px solid currentColor',
                         declared(stylesheet('spells.css'), '.spell-fold:focus-visible', 'outline')[0])


class TheBestTurnIsReadOnceTests(SimpleTestCase):

    def test_only_the_line_with_the_total_is_announced_and_as_a_whole(self):
        source = template()
        panel = re.search(r'<div id="best-combo".*?>\s*<span class="best-combo-busy"', source, re.S).group(0)
        self.assertNotIn('aria-live', panel)
        self.assertIn('<div class="best-combo-head" aria-live="polite" aria-atomic="true">', source)


class TheHeaderTargetsAreBigEnoughTests(SimpleTestCase):

    def test_the_account_links_and_the_flag_are_pressed_beyond_their_text_without_moving(self):
        sheets = [stylesheet('responsive.css')]
        for design, classes in DESIGNS.items():
            for tag, attrs, inset in (('a', {}, '-5px 0'), ('button', {'id': 'flag'}, '-2px')):
                with self.subTest(design=design, tag=tag):
                    found = [rule for rule in sheets[0] if inset in str(rule['declarations'].get('inset', ''))
                             and any('::after' in s for s in rule['selectors'])]
                    self.assertTrue(found)
                    for rule in found:
                        self.assertNotIn('padding', rule['declarations'])
                        self.assertNotIn('height', rule['declarations'])

    def test_the_account_name_gains_height_and_gives_it_back_in_its_margin(self):
        name = 'html:is(.fm-modern, .fm-enhanced) .login #logged_user_alias'
        rules = stylesheet('responsive.css')
        self.assertEqual('4px', declared(rules, name, 'padding-block')[0])
        self.assertEqual('-4px', declared(rules, name, 'margin-block')[0])
