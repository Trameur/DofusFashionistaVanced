# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A save, or a reset, on the weights page keeps the default Damage and AP weights the player did not change."""
import pickle
import re

from chardata.models import Char
from chardata.presets import default_build_weights, weights_follow_a_preset, weights_untouched
from chardata.smart_build import get_standard_weights
from chardata.stats_weights import MAX_STAT_WEIGHT, get_stats_weights
from chardata.tests_every_preset_keeps_its_weights_and_minimums import _version_path
from chardata.tests_the_build_details_page_edits_the_weights_and_minimums import _EditWeights, opening_tag
from chardata.tests_the_setup_creation_doors_support import door_fields
from chardata.tests_the_setup_preview_matches_the_build_the_door_creates import classes_of
from chardata.weight_table import TABLE_STATS, cell_table, engine_weights, override_weight_table, unit_of
from fashionistapulp.dofus_constants import DAMAGE_TYPES, NON_STAT_WEIGHT_KEYS
from fashionistapulp.structure import set_current_game_version

VERSION = 'dofus3'
CLASS = 'Cra'
PLAYED = ('int',)


def table_with_a_lower_damage_weight():
    """A cell whose Damage weight is half the sum of its elemental damage weights."""
    engine = engine_weights(CLASS, PLAYED, 'glasscannon', VERSION)
    unit = unit_of(PLAYED, 'glasscannon')
    ratios = {stat: engine[stat] / unit for stat in TABLE_STATS}
    ratios['dam'] /= 2
    return cell_table(CLASS, PLAYED, 'glasscannon', ratios)


class _SavedDefaults(_EditWeights):

    def optimized(self, boxes, char_class=CLASS, version=VERSION, level=200):
        fields = door_fields('optimize', char_class, level, set(boxes) | {'glasscannon'})
        self.assertEqual(302, self.post(version, '/createproject/', fields).status_code)
        return self.reload(Char.objects.filter(owner=self.owner).order_by('-id').first())

    def weights(self, char):
        return get_stats_weights(self.reload(char), persist=False)

    def reset(self, char):
        self.save(char, [('setup_details', 'v1'), ('setup_weights', 'weights'), ('weights_reset', '1')])


class ADamageWeightThatIsNotTheSumTests(_SavedDefaults):

    def setUp(self):
        super().setUp()
        override = override_weight_table(VERSION, table_with_a_lower_damage_weight())
        override.__enter__()
        self.addCleanup(override.__exit__, None, None, None)
        self.char = self.optimized(PLAYED)
        self.before = self.weights(self.char)

    def elemental_sum(self, weights):
        return sum(weights['%sdam' % element] for element in DAMAGE_TYPES)

    def test_the_build_starts_below_the_sum(self):
        self.assertLess(self.before['dam'], self.elemental_sum(self.before))

    def test_a_reset_stores_the_default_and_the_build_still_follows_its_preset(self):
        self.reset(self.char)
        char = self.reload(self.char)
        self.assertEqual(default_build_weights(char)['dam'], self.weights(char)['dam'])
        self.assertTrue(weights_untouched(char))
        self.assertTrue(weights_follow_a_preset(char))

    def test_a_vitality_weight_typed_alone_leaves_the_damage_weight(self):
        typed = str(self.before['vit'] + 7)
        self.save(self.char, [('setup_details', 'v1'), ('setup_weights', 'weights'), ('weight_vit', typed)])
        after = self.weights(self.char)
        self.assertEqual(int(typed), after['vit'])
        self.assertEqual(self.before['dam'], after['dam'])

    def test_an_elemental_damage_weight_typed_makes_the_damage_weight_the_sum(self):
        typed = str(self.before['firedam'] + 40)
        self.save(self.char, [('setup_details', 'v1'), ('setup_weights', 'weights'), ('weight_firedam', typed)])
        after = self.weights(self.char)
        self.assertEqual(self.elemental_sum(after), after['dam'])


class TheDefaultApWeightFitsTheLimitTests(_SavedDefaults):

    def test_a_reset_of_a_two_element_build_stores_the_default_ap_weight(self):
        char = self.optimized(('str', 'int'))
        default = self.weights(char)['ap']
        self.reset(char)
        self.assertEqual(default, self.weights(char)['ap'])
        self.assertTrue(weights_untouched(self.reload(char)))

    def test_the_page_accepts_every_weight_the_site_stores(self):
        char = self.optimized(('str', 'int'))
        html = self.client.get(_version_path(VERSION, '/project/%d/' % char.pk)).content.decode('utf-8')
        shown = opening_tag(html, 'weight_ap')
        self.assertEqual(str(MAX_STAT_WEIGHT), re.search(r'\bmax="?(\d+)', shown).group(1))
        self.assertEqual(str(-MAX_STAT_WEIGHT), re.search(r'\bmin="?(-\d+)', shown).group(1))

    def test_no_default_weight_is_over_the_limit(self):
        for version in ('dofus3', 'beta', 'dofus2', 'touch', 'retro'):
            set_current_game_version(version)
            for char_class in sorted(classes_of(version)):
                for played in (('str',), ('str', 'int'), ('cha', 'agi'), ('str', 'int', 'agi'), ('omni',)):
                    for level in (150, 180, 199, 200):
                        weights = get_standard_weights(Char(
                            char_class=char_class, level=level, game_version=version,
                            aspects=pickle.dumps(set(played) | {'glasscannon'})))
                        with self.subTest(version=version, char_class=char_class, played=played, level=level):
                            self.assertLessEqual(
                                max(abs(value) for key, value in weights.items()
                                    if key not in NON_STAT_WEIGHT_KEYS), MAX_STAT_WEIGHT)
