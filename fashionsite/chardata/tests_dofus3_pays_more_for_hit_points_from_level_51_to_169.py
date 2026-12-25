# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Dofus 3 pays hit points 50 % more from level 60 to 80 and 25 % more from 100 to 150, on straight lines between, for a build with an element."""
from types import SimpleNamespace

from django.test import SimpleTestCase

from chardata.smart_build import _set_weights


def weights(version, level, aspects=('int',), char_class='Iop'):
    char = SimpleNamespace(char_class=char_class, level=level, game_version=version)
    return _set_weights(char, set(aspects), apply=False, table=False)


class Dofus3PaysMoreForHitPointsInTheMiddleLevelsTests(SimpleTestCase):

    def assert_share(self, share, level, **build):
        plain, weighed = weights('dofus3', 200, **build), weights('dofus3', level, **build)
        for key in ('hp', 'vit'):
            self.assertAlmostEqual(share * plain[key], weighed[key], delta=0.51 + share / 2, msg=key)

    def test_every_class_pays_the_share_of_its_level(self):
        for char_class in ('Iop', 'Cra', 'Sacrier', 'Feca', 'Eniripsa'):
            for level, share in ((60, 1.5), (80, 1.5), (90, 1.375), (100, 1.25), (150, 1.25), (160, 1.125)):
                with self.subTest(char_class=char_class, level=level):
                    self.assert_share(share, level, char_class=char_class)

    def test_the_low_and_the_high_levels_keep_the_plain_weight(self):
        plain = weights('dofus3', 200)
        for level in (1, 20, 50, 170, 199):
            with self.subTest(level=level):
                self.assertEqual((plain['hp'], plain['vit']), tuple(weights('dofus3', level)[key] for key in ('hp', 'vit')))

    def test_one_level_moves_the_weight_by_a_twentieth_at_most(self):
        most = 0.05 * weights('dofus3', 200)['hp'] + 1
        for level in range(1, 200):
            with self.subTest(level=level):
                self.assertLessEqual(abs(weights('dofus3', level + 1)['hp'] - weights('dofus3', level)['hp']), most)

    def test_the_vitality_box_and_the_glass_cannon_follow(self):
        for box in ('vit', 'glasscannon'):
            with self.subTest(box=box):
                self.assert_share(1.5, 70, aspects=('int', box))

    def test_a_build_without_an_element_keeps_its_weight(self):
        self.assertEqual(weights('dofus3', 200, aspects=('vit',))['hp'], weights('dofus3', 70, aspects=('vit',))['hp'])

    def test_the_other_versions_keep_their_weight(self):
        for version in ('beta', 'dofus2', 'touch', 'retro'):
            with self.subTest(version=version):
                self.assertEqual(weights(version, 200)['hp'], weights(version, 70)['hp'])
