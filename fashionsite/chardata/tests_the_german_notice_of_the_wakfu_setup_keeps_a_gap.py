# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The notice about the English game texts does not touch the Wakfu setup form under it."""
from chardata.tests_the_setup_stylesheet_support import node, selector_matches, stylesheet
from chardata.wakfu_solution_for_tests import ResultPageCase


class SetupNoticeGapTests(ResultPageCase):

    def test_the_german_notice_has_a_margin_under_it(self):
        chain = [node('div', ('wakfu-setup',)), node('p', ('wk-help', 'wakfu-game-text-notice'))]
        found = [rule['declarations']['margin-bottom'][0]
                 for rule in stylesheet('wakfu-setup.css') if rule['media'] is None
                 and 'margin-bottom' in rule['declarations']
                 and any(selector_matches(one, chain) for one in rule['selectors'])]
        self.assertTrue(found and int(found[-1].removesuffix('px')) > 0, found)
        self.assertIn('wakfu-game-text-notice', self.text('/de/wakfu/setup/'))
        self.assertNotIn('wakfu-game-text-notice', self.text('/fr/wakfu/setup/'))
