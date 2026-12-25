# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A build whose weights date from before vitality followed the level keeps its reading: untouched, and with the priority it was given."""
import pickle

from django.test import TestCase

from chardata.char_blobs import read_char_blob
from chardata.models import Char
from chardata.options import set_setup_choices
from chardata.presets import balanced_weights, solved_aspects, weights_untouched
from chardata.setup_preview import weights_as_the_preset
from chardata.smart_build import get_standard_weights


class AnEarlierBuildTests(TestCase):

    def build(self, priority='balanced', level=70, version='dofus3', vit_by_level=False):
        boxes = {'int'}
        char = Char.objects.create(name='a', char_name='a', char_class='Iop', level=level,
                                   game_version=version, aspects=pickle.dumps(boxes),
                                   minimal_solution=b'', link_shared=False)
        set_setup_choices(char, {'priority': priority})
        char.save()
        pushed = Char(char_class='Iop', level=level, game_version=version,
                      aspects=pickle.dumps(solved_aspects(boxes, priority)))
        weights = get_standard_weights(pushed, vit_by_level=vit_by_level)
        char.stats_weight = pickle.dumps(weights)
        char.save()
        return char, weights

    def test_its_priority_gives_back_the_balance_it_was_added_to(self):
        char, _weights = self.build('defense')
        _balanced, plain = self.build()
        self.assertEqual(plain['vit'], balanced_weights(char, dict(read_char_blob(char.stats_weight, None, 'stats_weight')))['vit'])

    def test_a_vitality_edited_to_the_new_weight_keeps_the_old_balance(self):
        char, weights = self.build('defense')
        edited = dict(weights, vit=45)
        _balanced, plain = self.build()
        self.assertEqual((plain['hp'], plain['vit'] + 15),
                         tuple(balanced_weights(char, edited)[key] for key in ('hp', 'vit')))

    def test_it_counts_as_untouched_and_a_changed_one_does_not(self):
        for priority in ('balanced', 'defense'):
            for vit_by_level in (False, True):
                with self.subTest(priority=priority, vit_by_level=vit_by_level):
                    char, weights = self.build(priority, vit_by_level=vit_by_level)
                    self.assertTrue(weights_untouched(char))
                    self.assertTrue(weights_as_the_preset(char))
                    char.stats_weight = pickle.dumps(dict(weights, vit=weights['vit'] + 7))
                    self.assertFalse(weights_untouched(char))
                    self.assertFalse(weights_as_the_preset(char))

    def test_the_new_weight_is_not_the_old_one(self):
        old, new = (self.build(vit_by_level=flag)[1]['vit'] for flag in (False, True))
        self.assertEqual((20, 30), (old, new))
