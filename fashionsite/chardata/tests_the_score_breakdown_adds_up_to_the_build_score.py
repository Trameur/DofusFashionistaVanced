# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The lines under the build score add up to it, item by item, set bonus, points, caps and weapon hits, on the page and on each past set."""
import copy
import pickle
import re
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import caches
from django.test import RequestFactory, TestCase

from chardata.coaching_view import create_build
from chardata.fashion_action import _store_set
from chardata.min_stats import set_max_stats
from chardata.models import SolutionGeneration
from chardata.options import get_options, set_setup_choices
from chardata.own_value import objective_of, weights_input
from chardata.presets import WEIGHTS_ONLY_OPTION
from chardata.solution import get_solution_from_minimal
from chardata.solution_scores import _objective_lines, project_build_score, score_breakdown
from chardata.stats_weights import get_stats_weights, set_stats_weights
from chardata.util import base_stats_by_attr_for
from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.model import MAXIMUM_TRUNCATE
from fashionistapulp.modelresult import ModelResultMinimal
from fashionistapulp.structure import get_structure, set_current_game_version

ABYSSAL_DOFUS = 18043
GALLOWS_OF_EPHEDRYA = 27545
OBSERVER = 16336
HITS = 'chardata.solution_scores.worn_weapon_hits'
PANEL = re.compile(r'<span class="spell-tip-panel score-tip-panel" role="tooltip">')


class _ABuild(TestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.owner = User.objects.create_user('summer', 'summer@test.local', 'pw-42-solid')
        self.client.force_login(self.owner)

    def build(self, version='dofus3', level=200, damage=False, **weights):
        set_current_game_version(version)
        request = RequestFactory().get('/')
        request.user, request.session, request.game_version = self.owner, {}, version
        char = create_build(request, 'Iop', level, {'str'}, version)
        if weights:
            set_stats_weights(char, dict({key: 0 for key in get_stats_weights(char)}, **weights))
        set_setup_choices(char, {'priority': 'damage'} if damage else {WEIGHTS_ONLY_OPTION: True})
        return char

    def minimal(self, char, *item_ids, **points):
        given = {'options': get_options(char), 'base_stats_by_attr': base_stats_by_attr_for(char),
                 'char_level': char.level, 'origin': 'generated', 'locked_equips': {}}
        return ModelResultMinimal.from_item_id_list(
            item_ids, given, {key: points.get(key, 0) for _name, key in STATS_NAMES})

    def solution(self, char, minimal):
        return get_solution_from_minimal(char, pickle.loads(pickle.dumps(minimal)), refresh_base_stats=False)

    def lines(self, char, minimal):
        """(the breakdown, the score) of the set."""
        solution = self.solution(char, minimal)
        score = project_build_score(char, solution)
        breakdown = score_breakdown(char, solution)
        self.assertEqual(score.total, sum(line['value'] for line in breakdown))
        set_current_game_version(char.game_version)
        exact = _objective_lines(solution, weights_input(char, solution))
        self.assertAlmostEqual(objective_of(solution, weights_input(char, solution)),
                               sum(value for _label, _kind, value in exact), places=6)
        return breakdown, score

    def kinds(self, breakdown):
        return {line['kind']: line['value'] for line in breakdown}

    def strongest(self, version, key, level, count=6):
        """The ids of the pieces giving the most of key, one per type, weapons and dofus apart."""
        structure = get_structure(version)
        stat_id = structure.get_stat_by_key(key).id
        best = {}
        for item in structure.get_available_items_list():
            value = dict(item.stats).get(stat_id, 0)
            kind = structure.get_type_name_by_id(item.type)
            if kind not in ('Dofus', 'Weapon', 'Shield') and item.level <= level and value > best.get(kind, (0, 0))[0]:
                best[kind] = (value, item.id)
        return [item_id for _value, item_id in sorted(best.values(), reverse=True)[:count]]


class EveryLineAddsUpToTheScoreTests(_ABuild):

    def test_items_points_and_scrolls_add_up_on_dofus_3(self):
        char = self.build(ap=2000, mp=1000, pow=10, str=10, vit=1)
        strong = self.strongest('dofus3', 'str', 200, 1)[0]
        minimal = self.minimal(char, ABYSSAL_DOFUS, strong, str=300)
        breakdown, score = self.lines(char, minimal)
        kinds = self.kinds(breakdown)
        self.assertEqual(3000, kinds['points'])
        self.assertEqual(0, score.weapon_hits)
        self.assertNotIn('hits', kinds)
        names = [line['label'] for line in breakdown if line['kind'] == 'item']
        worn, = [piece for piece in self.solution(char, minimal).item_list if piece.id == strong]
        self.assertIn(worn.localized_name, names)

    def test_a_set_with_a_weapon_shows_its_hits(self):
        char = self.build(damage=True, str=10, ch=20, cridam=5, range=50, vit=1)
        with mock.patch(HITS, return_value=3238.4):
            breakdown, score = self.lines(char, self.minimal(char, GALLOWS_OF_EPHEDRYA, str=300))
        self.assertEqual(3238, score.weapon_hits)
        self.assertEqual(3238, self.kinds(breakdown)['hits'])

    def test_range_above_the_cap_of_the_game_shows_what_it_loses(self):
        char = self.build(range=500, pow=10)
        breakdown, _score = self.lines(char, self.minimal(char, *self.strongest('dofus3', 'range', 200)))
        self.assertLess(self.kinds(breakdown)['caps'], 0)
        self.assertNotIn('maximums', self.kinds(breakdown))

    def test_a_stat_above_its_maximum_shows_what_it_loses(self):
        char = self.build(range=1000, pow=10)
        set_max_stats(char, {'Range': {'value': 2, 'mode': MAXIMUM_TRUNCATE}})
        breakdown, _score = self.lines(char, self.minimal(char, *self.strongest('dofus3', 'range', 200, 3)))
        self.assertLess(self.kinds(breakdown)['maximums'], 0)

    def test_every_version_with_weights_adds_up(self):
        for version in ('dofus3', 'beta', 'dofus2', 'touch', 'retro'):
            with self.subTest(version=version):
                char = self.build(version, 60, vit=1, str=3, ap=300)
                breakdown, _score = self.lines(char, self.minimal(char, *self.strongest(version, 'str', 60), str=100))
                self.assertIn('item', self.kinds(breakdown))

    def test_no_breakdown_without_a_score_or_with_the_hits_unread(self):
        char = self.build(damage=True, str=10)
        solution = self.solution(char, self.minimal(char, GALLOWS_OF_EPHEDRYA))
        with mock.patch(HITS, side_effect=AssertionError('read')):
            self.assertIsNone(score_breakdown(char, solution, cached_only=True))
        char.stats_weight = pickle.dumps({key: 0 for key in get_stats_weights(char)})
        self.assertIsNone(score_breakdown(char, solution))

    def test_the_whole_points_keep_the_total_whatever_the_fractions(self):
        from chardata.solution_scores import _rounded
        for values, target in (([0.5, 0.5, 0.5, 0.5], 2), ([10.4, -3.6, 0.2], 7), ([1.7, 2.6], 4), ([-0.5, -0.5], -1)):
            with self.subTest(values=values):
                self.assertEqual(target, sum(_rounded(values, target)))


class ThePageShowsTheLinesTests(_ABuild):

    def setUp(self):
        super().setUp()
        self.char = self.build(ap=2000, mp=1000, pow=10, str=10, vit=1)

    def store(self, *minimals):
        for minimal in minimals:
            _store_set(self.char, minimal.stats, copy.deepcopy(minimal))

    def test_the_current_set_and_each_past_one_carry_their_lines(self):
        old = self.minimal(self.char, OBSERVER, vit=300)
        self.store(old, self.minimal(self.char, ABYSSAL_DOFUS, OBSERVER, str=300))
        response = self.client.get('/solution/%d/' % self.char.pk)
        context = response.context
        self.assertEqual(context['build_score'], sum(line['value'] for line in context['build_score_lines']))
        past = [entry for entry in context['generation_history'] if entry['has_score']]
        self.assertEqual(2, len(past))
        for entry in past:
            self.assertEqual(entry['score'], sum(line['value'] for line in entry['score_lines']))
        html = response.content.decode('utf-8')
        self.assertEqual(4, len(PANEL.findall(html)))

    def test_a_pending_past_score_gets_its_lines_when_it_is_read(self):
        set_setup_choices(self.char, {'priority': 'damage', WEIGHTS_ONLY_OPTION: None})
        with mock.patch(HITS, return_value=500):
            self.store(self.minimal(self.char, GALLOWS_OF_EPHEDRYA, str=300))
            caches['best_turn'].clear()
            SolutionGeneration.objects.filter(char=self.char).update(minimal_solution=pickle.dumps(
                self.minimal(self.char, GALLOWS_OF_EPHEDRYA, OBSERVER, str=300)))
            entry, = self.client.get('/solution/%d/' % self.char.pk).context['generation_history']
            self.assertTrue(entry['score_pending'])
            self.assertIsNone(entry['score_lines'])
            html = self.client.get(entry['score_url']).json()['html']
        rows = re.findall(r'<span class="stat-tip-row"><span>([^<]*)</span><span>\+?<span class="fm-classic-only">(-?\d+)</span>',
                          html)
        self.assertEqual(1, len(PANEL.findall(html)))
        shown = re.search(r'<strong class="fm-classic-only">(\d+)</strong>', html).group(1)
        self.assertEqual(int(shown), sum(int(value) for _label, value in rows))
        self.assertIn(('Weapon hits', '500'), rows)
