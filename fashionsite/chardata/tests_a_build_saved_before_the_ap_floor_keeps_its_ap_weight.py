# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Dofus 3 or Beta build with a priority, saved when its AP weight had no floor yet, keeps that weight when it is searched or edited again."""
import pickle
from itertools import product
from unittest import mock

from django.test import SimpleTestCase

from chardata import presets
from chardata.models import Char
from chardata.options import set_setup_choices
from chardata.stats_weights import get_stats_weights
from fashionistapulp.structure import set_current_game_version

VERSIONS = ('dofus3', 'beta')
LEVELS = (20, 100, 150, 199, 200)
BOXES = ({'str'}, {'int', 'agi'}, {'cha', 'crit'})


def _saved(version, level, boxes, priority, floored):
    set_current_game_version(version)
    char = Char(char_class='Iop', level=level, game_version=version,
                aspects=pickle.dumps(set(boxes)), minimum_stats=pickle.dumps({}),
                options=pickle.dumps({'priority': priority}))
    weights = presets.default_build_weights(char)
    if not floored:
        weights['ap'] = weights.pop('ap_before_floor', weights['ap'])
    char.stats_weight = pickle.dumps(weights)
    return char


def _weights(char):
    return get_stats_weights(char, persist=False)


class ABuildSavedBeforeTheApFloorTests(SimpleTestCase):

    def test_its_balanced_weights_keep_the_ap_weight_it_was_saved_with(self):
        for version, level, boxes in product(VERSIONS, LEVELS, BOXES):
            with self.subTest(version=version, level=level, boxes=sorted(boxes)):
                expected = _weights(_saved(version, level, boxes, 'balanced', False))
                char = _saved(version, level, boxes, 'damage', False)
                self.assertGreater(expected['ap'], 0)
                self.assertEqual(expected, presets.balanced_weights(char, _weights(char)))

    def test_a_change_of_the_player_stays_beside_it(self):
        for version, (key, value) in product(VERSIONS, (('vit', 77), ('ap', 3000))):
            with self.subTest(version=version, key=key):
                char = _saved(version, 150, {'str'}, 'damage', False)
                edited = dict(_weights(char), **{key: value})
                balanced = presets.balanced_weights(char, edited)
                self.assertEqual(3000 if key == 'ap' else _weights(char)['ap'], balanced['ap'])

    def test_a_priority_that_moves_leaves_it_alone(self):
        for version, (before, after) in product(VERSIONS, (('damage', 'heals'), ('defense', 'damage'))):
            with self.subTest(version=version, before=before, after=after):
                char = _saved(version, 150, {'str'}, before, False)
                ap = _weights(char)['ap']
                with mock.patch.object(Char, 'save'):
                    set_setup_choices(char, {'priority': after})
                presets.move_priority_push(char, before, {'str'})
                self.assertEqual(ap, _weights(char)['ap'])


class ABuildSavedWithTheApFloorTests(SimpleTestCase):

    def test_its_balanced_weights_are_those_of_the_floor(self):
        for version, level, boxes in product(VERSIONS, LEVELS, BOXES):
            with self.subTest(version=version, level=level, boxes=sorted(boxes)):
                expected = _weights(_saved(version, level, boxes, 'balanced', True))
                char = _saved(version, level, boxes, 'damage', True)
                self.assertEqual(expected, presets.balanced_weights(char, _weights(char)))
