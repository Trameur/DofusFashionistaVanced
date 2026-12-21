# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The quick start of touchbeta and retrobeta, which golden_presets/ leaves out, creates the builds of their main games."""
from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import translation

from chardata import tests_every_preset_keeps_its_weights_and_minimums as golden
from chardata.coaching_view import coaching
from fashionistapulp.game_versions import main_game
from fashionistapulp.structure import set_current_game_version

BETAS = ('touchbeta', 'retrobeta')


class HiddenBetaPresetTests(TestCase):

    _post = golden._GoldenDoorMixin._post

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('beta-presets', 'beta@test.local', 'pw-beta-17')

    def _create(self, version, char_class, level, style):
        element = golden._class_element(style, char_class, version, level)
        return golden._record(self._post(coaching, version, {
            'char_class': char_class, 'char_level': str(level), 'play_style': style,
            'element': element}))

    def test_the_golden_files_still_leave_them_out(self):
        self.assertFalse(set(BETAS) & set(golden.VERSIONS))

    def test_each_class_level_and_style_creates_the_same_build(self):
        with translation.override('en'):
            for beta in BETAS:
                live = main_game(beta)
                styles = golden._offered_styles(live)
                self.assertEqual(golden._classes(live), golden._classes(beta))
                for char_class in golden._classes(beta):
                    for level in golden.LEVELS:
                        for style, _label in styles:
                            with self.subTest(beta=beta, char_class=char_class, level=level,
                                              style=style):
                                self.assertEqual(self._create(live, char_class, level, style),
                                                 self._create(beta, char_class, level, style))
