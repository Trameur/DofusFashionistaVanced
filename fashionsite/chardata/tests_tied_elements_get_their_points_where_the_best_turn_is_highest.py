# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Points that weigh the same in either of two elements go where the best turn is highest, every rule of the build still met."""
import pickle
from types import SimpleNamespace
from unittest import mock

from django.contrib.auth.models import User
from django.test import RequestFactory, SimpleTestCase, TestCase

from chardata import point_split
from chardata.base_stats_view import store_point_caps
from chardata.coaching_view import create_build
from chardata.models import CharBaseStats
from chardata.min_stats import set_min_stats
from chardata.options import set_options
from chardata.own_value import _solution_of, objective_of, weights_input
from chardata.presets import WEIGHTS_ONLY_OPTION, _panel_turn, apply_setup_choices
from chardata.stats_weights import get_stats_weights, set_stats_weights
from chardata.tests_a_search_stopped_on_time_can_go_on import _FlowMixin, _outcome, _StoppedModel
from fashionistapulp.dofus_constants import CHARACTER_CLASSES, STATS_NAMES
from fashionistapulp.modelresult import ModelResultMinimal
from fashionistapulp.structure import set_current_game_version

ELEMENTS = ('str', 'int', 'cha', 'agi')


def _points(**given):
    return dict({key: 0 for _name, key in STATS_NAMES}, **given)


class ThePointsOfTiedElementsTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('splitter', 'splitter@test.local', 'pw-42-solid')

    def build(self, version='retro', char_class='Iop', elements=('int', 'agi'), level=200, scrolled=0, **weights):
        set_current_game_version(version)
        request = RequestFactory().post('/')
        request.user = self.owner
        char = create_build(request, char_class, level, set(elements), version)
        equal = dict(get_stats_weights(char, persist=False), **dict.fromkeys(elements, 100))
        set_stats_weights(char, dict(equal, **weights))
        set_min_stats(char, {})
        char.save()
        self.scrolled = scrolled
        return char

    def worn(self, char, **given):
        base = dict.fromkeys((name for name, _key in STATS_NAMES), self.scrolled)
        return ModelResultMinimal({'hat': None}, {
            'options': {}, 'origin': 'generated', 'base_stats_by_attr': base,
            'char_level': char.level, 'locked_equips': {}}, _points(**given))

    def split(self, char, result):
        return point_split.best_split(char, result.stats, result)

    def turn(self, char, result):
        return _panel_turn(char, _solution_of(char, result), count_reach=True)

    def tied_pair(self, char, one, other):
        """(the set with the lower turn, the one with the higher) of two splits."""
        low, high = sorted((self.worn(char, **one), self.worn(char, **other)),
                           key=lambda result: self.turn(char, result))
        self.assertLess(self.turn(char, low), self.turn(char, high))
        return low, high

    def test_the_points_go_to_the_split_with_the_best_turn_at_the_same_weights(self):
        for version, one, other in (('retro', dict(int=199), dict(agi=199)),
                                    ('dofus2', dict(vit=2, int=300, agi=231), dict(vit=2, int=231, agi=300)),
                                    ('dofus3', dict(vit=2, int=300, agi=231), dict(vit=2, int=231, agi=300)),
                                    ('beta', dict(vit=2, int=300, agi=231), dict(vit=2, int=231, agi=300)),
                                    ('touch', dict(vit=2, int=300, agi=231), dict(vit=2, int=231, agi=300))):
            with self.subTest(version=version):
                char = self.build(version)
                low, high = self.tied_pair(char, one, other)
                stats, found = self.split(char, low)
                self.assertEqual(high.stats, found.stats)
                self.assertIs(stats, found.stats)
                prices = weights_input(char, _solution_of(char, low))
                self.assertEqual(*(objective_of(_solution_of(char, result), prices) for result in (low, found)))
                self.assertIs(high, self.split(char, high)[1])

    def test_the_set_read_is_left_as_it_was_and_its_facts_are_carried(self):
        char = self.build()
        low, _high = self.tied_pair(char, dict(int=199), dict(agi=199))
        low.proven, low.search = True, {'objective': 5}
        before = pickle.dumps(low)
        found = self.split(char, low)[1]
        self.assertIsNot(low, found)
        self.assertEqual(before, pickle.dumps(low))
        self.assertEqual((True, {'objective': 5}), (found.proven, found.search))

    def test_elements_of_different_weights_keep_their_points(self):
        char = self.build(agi=99)
        for given in (dict(int=199), dict(agi=199)):
            result = self.worn(char, **given)
            self.assertIs(result, self.split(char, result)[1])

    def test_a_minimum_keeps_the_points_it_needs_and_the_rest_moves(self):
        char = self.build()
        low, high = self.tied_pair(char, dict(int=199), dict(agi=199))
        key = max(ELEMENTS, key=lambda one: low.stats[one])
        name = {short: full for full, short in STATS_NAMES}[key]
        set_min_stats(char, {name: 80})
        char.save()
        found = self.split(char, low)[1]
        self.assertEqual((80, 119), (found.stats[key], sum(found.stats.values()) - found.stats[key]))
        self.assertGreater(self.turn(char, found), self.turn(char, low))

    def test_the_most_points_the_player_allows_in_an_element_hold(self):
        char = self.build()
        low, high = self.tied_pair(char, dict(int=199), dict(agi=199))
        key = max(ELEMENTS, key=lambda one: high.stats[one])
        store_point_caps(char, {key: 120})
        char.save()
        self.assertEqual(120, self.split(char, low)[1].stats[key])

    def test_a_build_with_a_heal_box_never_loses_intelligence(self):
        char = self.build('dofus2', 'Eniripsa', ('int', 'cha'))
        most, least = (self.worn(char, vit=2, int=points, cha=531 - points) for points in (300, 231))
        with mock.patch.object(point_split, '_panel_turn', side_effect=range(100, 200)):
            self.assertEqual(231, self.split(char, most)[1].stats['int'])
            apply_setup_choices(char, {'int', 'cha'}, priority='heals', set_minimums=False)
            set_stats_weights(char, dict(get_stats_weights(char, persist=False), int=100, cha=100))
            char.save()
            self.assertIs(most, self.split(char, most)[1])
            self.assertEqual(300, self.split(char, least)[1].stats['int'])

    def test_a_build_that_asks_for_none_of_this_is_left_alone(self):
        char = self.build()
        low, _high = self.tied_pair(char, dict(int=199), dict(agi=199))
        self.assertIsNot(low, self.split(char, low)[1])
        with mock.patch.object(point_split, 'read_aim', return_value=('aim', '')):
            self.assertIs(low, self.split(char, low)[1])
        char.allow_points_distribution = False
        self.assertIs(low, self.split(char, low)[1])
        char.allow_points_distribution = True
        set_options(char, {WEIGHTS_ONLY_OPTION: True})
        self.assertIs(low, self.split(char, low)[1])

    def test_no_reading_is_paid_with_the_score_the_hp_the_ap_or_the_mp(self):
        char = self.build()
        low, _high = self.tied_pair(char, dict(int=199), dict(agi=199))
        with mock.patch.object(point_split, 'project_build_score',
                               side_effect=[SimpleNamespace(total=total) for total in (10, 9)]):
            self.assertIs(low, self.split(char, low)[1])
        before = point_split.Reading(None, 100.0, 50.0, 7, 3, {'pp'})
        self.assertTrue(point_split._holds(before, before))
        for worse in (None, before._replace(weights=99.0), before._replace(hp=49.0), before._replace(ap=6),
                      before._replace(mp=2), before._replace(short={'pp', 'lock'})):
            self.assertFalse(point_split._holds(before, worse))

    def test_a_set_that_cannot_be_read_is_kept(self):
        char = self.build()
        low, _high = self.tied_pair(char, dict(int=199), dict(agi=199))
        with mock.patch.object(point_split, '_panel_turn', return_value=None):
            self.assertIs(low, self.split(char, low)[1])
        with (mock.patch.object(point_split, '_read', side_effect=ValueError),
              self.assertLogs('chardata.point_split', 'ERROR')):
            self.assertIs(low, self.split(char, low)[1])

    def test_the_readings_end_with_their_time(self):
        char = self.build()
        low, _high = self.tied_pair(char, dict(int=199), dict(agi=199))
        with mock.patch.object(point_split, 'CPU_SECONDS', -1):
            self.assertIs(low, self.split(char, low)[1])


class TheSplitsOfOneCostTests(SimpleTestCase):

    def tiers(self, version, char_class, scrolled=0):
        char = SimpleNamespace(game_version=version, char_class=char_class)
        result = SimpleNamespace(input={'base_stats_by_attr': {name: scrolled for name, _key in STATS_NAMES}})
        with mock.patch.object(point_split, 'solver_point_caps', return_value={}):
            return point_split._tiers(char, result)

    def test_every_split_offered_spends_the_same_points_within_the_budget(self):
        for version in ('dofus3', 'dofus2', 'touch', 'retro'):
            for char_class in CHARACTER_CLASSES:
                for scrolled in (0, 101):
                    tiers = self.tiers(version, char_class, scrolled)
                    for keys in (('str', 'int'), ('int', 'cha', 'agi'), ELEMENTS):
                        tied = {key: tiers[key] for key in keys}
                        for total in (120, 260):
                            split = point_split._affordable(tied, {}, total, float('inf'))
                            budget = point_split._spent(tied, split)
                            corners = point_split._corners(tied, total, budget)
                            self.assertTrue(corners)
                            for corner in corners:
                                self.assertEqual(total, sum(corner.values()))
                                self.assertLessEqual(point_split._spent(tied, corner), budget)

    def test_two_elements_are_offered_the_two_ends_of_what_they_can_spend(self):
        tiers = self.tiers('retro', 'Iop')
        pair = {key: tiers[key] for key in ('int', 'agi')}
        for total, budget in ((199, 995), (150, 400), (90, 250)):
            within = [value for value in range(total + 1)
                      if point_split._spent(pair, {'int': value, 'agi': total - value}) <= budget]
            offered = sorted(corner['int'] for corner in point_split._corners(pair, total, budget))
            self.assertEqual(sorted({min(within), max(within)}) if within else [], offered)

    def test_a_split_part_of_the_way_keeps_the_total(self):
        start, end = dict(str=100, int=100, agi=197), dict(str=197, int=100, agi=100)
        for share in range(98):
            split = point_split._between(start, end, share, 97)
            self.assertEqual(397, sum(split.values()))
        self.assertEqual(end, split)


class _Split(_StoppedModel):
    """Stands in for a model that gives every point to Agility."""

    def get_stats(self):
        return _points(agi=199)


class ASearchStoresTheSplitTests(_FlowMixin, TestCase):
    version = 'retro'
    prefix = '/retro'

    def build(self, priority=None):
        char = super().build(priority)
        set_stats_weights(char, dict(get_stats_weights(char, persist=False), int=100, agi=100))
        set_min_stats(char, {})
        char.save()
        return char

    def searched(self, char, path, *outcomes):
        with self.solver(_Split(outcomes)):
            response = self.client.post('/retro/%s/%d/' % (path, char.pk))
        self.assertEqual(302, response.status_code)
        char.refresh_from_db()
        return self.minimal(char)

    def moved(self, char, found):
        self.assertEqual((199, 0), (found.stats['int'], found.stats['agi']))
        self.assertEqual({'Intelligence': 199, 'Agility': 0}, {
            row.stat: row.total_value - row.scrolled_value for row in CharBaseStats.objects.filter(
                char=char, stat__in=('Intelligence', 'Agility'))})

    def test_a_standard_search_stores_it_on_the_build_with_its_proof(self):
        char = self.build()
        found = self.searched(char, 'fashion', _outcome(self.hat, 1000.0, proven=True))
        self.moved(char, found)
        self.assertIs(True, found.proven)

    def test_a_continued_search_that_finds_a_better_set_stores_it_too(self):
        char = self.build()
        with mock.patch('chardata.fashion_action.best_split', side_effect=lambda char, stats, result: (stats, result)):
            self.searched(char, 'fashion', _outcome(self.hat, 1000.0, 1100.0))
        found = self.searched(char, 'continuesearch', _outcome(self.other_hat, 1050.0, 1100.0, start=1000.0))
        self.assertEqual(self.other_hat, found.item_per_slot['hat'])
        self.moved(char, found)

    def test_the_safeguard_is_read_again_on_the_set_it_changed(self):
        from chardata import fashion_action
        char = self.build()
        result = SimpleNamespace(stats=_points(agi=199), guard={'kept': 1})
        split = SimpleNamespace(stats=_points(int=199), guard={'kept': 1})
        with (mock.patch.object(fashion_action, 'best_split', return_value=(split.stats, split)),
              mock.patch.object(fashion_action, '_guard_after_search', return_value={'kept': 2}) as read):
            stats, found = fashion_action._split_points(char, result.stats, result)
        self.assertEqual((split.stats, {'kept': 2}), (stats, found.guard))
        self.assertIs(split, read.call_args.args[2])
        self.assertEqual({'kept': 1}, result.guard)
