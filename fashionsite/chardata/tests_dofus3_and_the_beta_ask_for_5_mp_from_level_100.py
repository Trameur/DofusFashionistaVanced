# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The default MP minimum of Dofus 3 and its Beta is 5 from level 100, one more than on the other versions until level 119."""
from types import SimpleNamespace

from django.test import SimpleTestCase

from chardata.smart_build import level_minimums


def minimum_mp(version, level, aspects=('int',)):
    char = SimpleNamespace(char_class='Iop', level=level, game_version=version, minimum_stats=b'')
    return level_minimums(char, set(aspects))['MP']


class Dofus3AndTheBetaAskForFiveMpFromLevel100Tests(SimpleTestCase):

    def test_dofus3_and_the_beta_ask_for_5_mp_from_level_100(self):
        for version in ('dofus3', 'beta'):
            for level, expected in ((59, 3), (60, 4), (99, 4), (100, 5), (119, 5), (120, 5)):
                with self.subTest(version=version, level=level):
                    self.assertEqual(expected, minimum_mp(version, level))

    def test_the_other_versions_ask_for_4_until_level_119(self):
        for version in ('dofus2', 'touch', 'retro'):
            for level in (100, 119):
                with self.subTest(version=version, level=level):
                    self.assertEqual(4, minimum_mp(version, level))

    def test_a_build_without_an_element_still_asks_for_none(self):
        self.assertEqual(0, minimum_mp('dofus3', 100, ('pp',)))
