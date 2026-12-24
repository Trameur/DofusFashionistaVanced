# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Bellaphone has no standing animation of its own, so it stands in the one every class shares."""

import json
import os
import tempfile
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase, override_settings

from chardata import character_assets
from chardata.character_look import CLASS_TO_BREED, player_bones
from chardata.tests import itemscraper_module

SHARED = {'AnimStatiqueExplo0_1': 'Torse_1', 'AnimMarche_to_AnimStatiqueExplo0_1': 'Bras_1'}


def _bone(animations):
    return SimpleNamespace(animations=animations, drawings=[], frame_rate=30,
                           frames=lambda name: [[(animations[name], 0, (1.0, 0.0, 0.0, 0.0, 1.0, 0.0))]])


class BellaphoneStandsLikeTheOthers(SimpleTestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = override_settings(CHARACTER_BUNDLE_DIR=folder.name,
                                     CHARACTER_CACHE_DIR=os.path.join(folder.name, 'cache'))
        settings.enable()
        self.addCleanup(settings.disable)
        self.folder = folder.name

    def _pose(self, bones, **bundles):
        found = {'bones_assets_bone_%s.bundle' % name.replace('_', '-'): _bone(animations)
                 for name, animations in bundles.items()}
        for name in found:
            open(os.path.join(self.folder, name), 'wb').close()
        with mock.patch.object(character_assets, 'Bone', lambda path: found[os.path.basename(path)]):
            path = character_assets.ensure_pose(bones)
        if path is None:
            return None
        with open(path, encoding='utf-8') as fh:
            return {direction: [node for node, _under in pose['nodes']]
                    for direction, pose in json.load(fh)['orientations'].items()}

    def test_a_class_without_a_standing_animation_takes_the_shared_one(self):
        own = {'AnimStatiqueCombat21a_1': 'Tete_1'}
        self.assertEqual({'1': ['Torse_1']}, self._pose(
            player_bones(CLASS_TO_BREED['Bellaphone']), **{'1_21_static': own, '1_static': SHARED}))

    def test_a_class_with_its_own_keeps_it(self):
        own = {'AnimStatiqueExploNewAge8_1': 'Tete_1'}
        self.assertEqual({'1': ['Tete_1']}, self._pose('1-8-static', **{'1_8_static': own, '1_static': SHARED}))

    def test_nothing_is_kept_when_no_file_has_a_standing_animation(self):
        self.assertIsNone(self._pose('1-21-static', **{'1_21_static': {'AnimTacle_1': 'Tete_1'}}))
        self.assertFalse(character_assets.has_pose('1-21-static'))

    def test_a_mount_never_takes_the_stance_of_a_class(self):
        self.assertIsNone(self._pose('639', **{'639': {'AnimMarche_1': 'Tete_1'}, '1_static': SHARED}))

    def test_the_download_brings_every_class_and_the_shared_file(self):
        script = itemscraper_module('download_character_bones')
        self.assertEqual({'1-%d-static' % breed for breed in CLASS_TO_BREED.values()} | {'1-static'},
                         set(script.player_stems('static')))
