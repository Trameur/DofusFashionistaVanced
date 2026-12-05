# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Maximums live in the minimums blob: a build saved before them reads none, the forms save them, copies carry them and a maximum below its minimum is explained."""
import json
import pickle
import re

from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase

from chardata.char_blobs import read_char_blob
from chardata.coaching_view import create_build
from chardata.fashion_action import _model_input
from chardata.min_stats import (MAXIMUMS_KEY, counts_up_to_offered, get_max_stats,
                                get_min_stats_digested, maximums_below_their_minimum,
                                set_max_stats, solver_maximums)
from chardata.models import Char
from chardata.solution_view import _maximums_reached
from chardata.tests_a_build_with_no_set_is_shown_its_closest_set import (_BuildMixin, _Clock,
                                                                      _ElasticModel)
from chardata.version_copy import copy_build
from chardata.weights_minimums import page_state
from fashionistapulp.model import MAXIMUM_ABSOLUTE, MAXIMUM_TRUNCATE
from fashionistapulp.structure import set_current_game_version

SAVED_BEFORE_MAXIMUMS = {'Vitality': 500, 'AP': 10, 'adv_mins': {}}
MAXIMUMS = {'Range': {'value': 3, 'mode': MAXIMUM_ABSOLUTE},
            'Vitality': {'value': 4000, 'mode': MAXIMUM_TRUNCATE}}


class _ABuild(TestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('maxsave', 'mx@test.local', 'pw-max-save-1')
        self.client.force_login(self.owner)
        self.request = RequestFactory().post('/')
        self.request.user = self.owner
        self.request.game_version = 'dofus3'
        self.char = create_build(self.request, 'Iop', 200, {'str'}, 'dofus3')

    def store(self, blob):
        self.char.minimum_stats = pickle.dumps(blob)
        self.char.save()

    def stored(self, char=None):
        char = Char.objects.get(pk=(char or self.char).pk)
        return read_char_blob(char.minimum_stats, {}, 'minimum_stats', char)


class ABuildSavedBeforeMaximumsReadsNoneTests(_ABuild):

    def test_the_minimums_read_as_they_were_saved(self):
        self.store(SAVED_BEFORE_MAXIMUMS)
        char = Char.objects.get(pk=self.char.pk)
        self.assertEqual({}, get_max_stats(char))
        self.assertEqual({}, solver_maximums(char))
        self.assertEqual(SAVED_BEFORE_MAXIMUMS, get_min_stats_digested(char))
        self.assertEqual([], page_state(char)['maximums'])

    def test_its_solve_keeps_the_memory_key_it_had(self):
        self.store(SAVED_BEFORE_MAXIMUMS)
        char = Char.objects.get(pk=self.char.pk)
        model_input = _model_input(self.request, char, {'vit': 1})
        before = (model_input.cache_key(), hash(model_input), model_input.get_old_input())
        del model_input.maximum_stats
        self.assertEqual(before, (model_input.cache_key(), hash(model_input),
                                  model_input.get_old_input()))
        self.assertNotIn('maximum_stats', before[2])

    def test_a_maximum_changes_the_memory_key(self):
        self.store(SAVED_BEFORE_MAXIMUMS)
        plain = _model_input(self.request, Char.objects.get(pk=self.char.pk), {'vit': 1})
        set_max_stats(Char.objects.get(pk=self.char.pk), MAXIMUMS)
        capped = _model_input(self.request, Char.objects.get(pk=self.char.pk), {'vit': 1})
        self.assertNotEqual(plain.cache_key(), capped.cache_key())
        self.assertNotEqual(hash(plain), hash(capped))
        self.assertEqual({'Range': (3, MAXIMUM_ABSOLUTE), 'Vitality': (4000, MAXIMUM_TRUNCATE)},
                         capped.maximum_stats)

    def test_setting_maximums_leaves_the_minimums_alone(self):
        self.store(SAVED_BEFORE_MAXIMUMS)
        set_max_stats(Char.objects.get(pk=self.char.pk), MAXIMUMS)
        stored = self.stored()
        self.assertEqual(MAXIMUMS, stored[MAXIMUMS_KEY])
        self.assertEqual(SAVED_BEFORE_MAXIMUMS,
                         {key: value for key, value in stored.items() if key != MAXIMUMS_KEY})

    def test_a_malformed_maximum_is_left_out(self):
        self.store(dict(SAVED_BEFORE_MAXIMUMS, **{MAXIMUMS_KEY: {
            'Range': {'value': 3, 'mode': 'sideways'},
            'AP': {'value': True, 'mode': MAXIMUM_ABSOLUTE},
            'Not a stat': {'value': 3, 'mode': MAXIMUM_ABSOLUTE},
            'MP': {'value': 5},
            'Vitality': 4000}}))
        self.assertEqual({'MP': {'value': 5, 'mode': MAXIMUM_ABSOLUTE}},
                         get_max_stats(Char.objects.get(pk=self.char.pk)))


class TheFormsSaveTheMaximumsTests(_ABuild):

    ROWS = {'max_posted': '1', 'max_stat': ['vit', 'range', 'ap'],
            'max_value': ['4000', '3', ''], 'max_mode': ['truncate', 'absolute', 'absolute']}

    def test_the_weights_page_saves_its_rows_and_answers_them(self):
        response = self.client.post('/weightsminspost/%d/' % self.char.pk, self.ROWS)
        self.assertEqual(200, response.status_code)
        self.assertEqual(MAXIMUMS, self.stored()[MAXIMUMS_KEY])
        self.assertEqual([{'key': 'range', 'value': 3, 'mode': MAXIMUM_ABSOLUTE},
                          {'key': 'vit', 'value': 4000, 'mode': MAXIMUM_TRUNCATE}],
                         json.loads(response.content)['maximums'])

    def test_a_post_without_the_maximums_section_keeps_them(self):
        set_max_stats(self.char, MAXIMUMS)
        self.client.post('/weightsminspost/%d/' % self.char.pk, {'min_vit': '300'})
        stored = self.stored()
        self.assertEqual(MAXIMUMS, stored[MAXIMUMS_KEY])
        self.assertEqual(300, stored['Vitality'])

    def test_removing_every_row_removes_the_key(self):
        set_max_stats(self.char, MAXIMUMS)
        self.client.post('/weightsminspost/%d/' % self.char.pk, {'max_posted': '1'})
        self.assertNotIn(MAXIMUMS_KEY, self.stored())

    def test_an_unknown_mode_or_a_huge_value_is_not_saved_as_asked(self):
        self.client.post('/weightsminspost/%d/' % self.char.pk, {
            'max_posted': '1', 'max_stat': ['vit', 'ap', 'nope'],
            'max_value': ['900', '99999999', '3'], 'max_mode': ['sideways', 'absolute', 'absolute']})
        self.assertEqual({'Vitality': {'value': 900, 'mode': MAXIMUM_ABSOLUTE}},
                         self.stored()[MAXIMUMS_KEY])

    def test_of_two_rows_on_one_stat_the_last_one_is_saved(self):
        self.client.post('/weightsminspost/%d/' % self.char.pk, {
            'max_posted': '1', 'max_stat': ['vit', 'range', 'vit'],
            'max_value': ['900', '3', '4000'], 'max_mode': ['absolute', 'absolute', 'truncate']})
        self.assertEqual(MAXIMUMS, self.stored()[MAXIMUMS_KEY])

    def test_the_minimums_form_keeps_the_saved_maximums(self):
        set_max_stats(self.char, MAXIMUMS)
        response = self.client.post('/minstatspost/%d/' % self.char.pk, {'min_vit': '300'})
        self.assertEqual(200, response.status_code)
        stored = self.stored()
        self.assertEqual(MAXIMUMS, stored[MAXIMUMS_KEY])
        self.assertEqual(300, stored['Vitality'])

    def test_the_wizard_saves_its_rows(self):
        response = self.client.post('/wizardpost/%d/' % self.char.pk, self.ROWS)
        self.assertLess(response.status_code, 500)
        self.assertEqual(MAXIMUMS, self.stored()[MAXIMUMS_KEY])

    def test_the_weights_section_offers_the_saved_rows(self):
        set_max_stats(self.char, MAXIMUMS)
        page = self.client.get('/project/%d/' % self.char.pk).content.decode('utf-8')
        self.assertIn('id="section-maximums"', page)
        self.assertIn('id="wm-max-template"', page)
        self.assertIn('<option value="vit">', page)
        state = json.loads(page.split('id="wm-state" type="application/json">', 1)[1]
                           .split('</script>', 1)[0])
        self.assertEqual(2, len(state['maximums']))


class CountsUpToIsOfferedOnlyWhereNoOtherStatAddsTests(_ABuild):

    SAVED_ON_HP = {'HP': {'value': 5000, 'mode': MAXIMUM_TRUNCATE},
                   'Vitality': {'value': 4000, 'mode': MAXIMUM_TRUNCATE}}

    def option(self, page, key):
        return re.search(r'<option[^>]* value="%s"[^>]*>' % key, page).group(0)

    def test_the_page_marks_hp_and_initiative_never_above_only(self):
        set_max_stats(self.char, {'Initiative': {'value': 900, 'mode': MAXIMUM_ABSOLUTE}})
        page = self.client.get('/project/%d/' % self.char.pk).content.decode('utf-8')
        self.assertIn('data-absolute-only="1"', self.option(page, 'hp'))
        self.assertIn('data-absolute-only="1"', self.option(page, 'init'))
        self.assertNotIn('data-absolute-only', self.option(page, 'vit'))
        self.assertIn('Counts up to is not offered on a characteristic that others raise', page)

    def test_each_game_version_reads_its_own_dependencies(self):
        self.assertFalse(counts_up_to_offered('dofus3', 'Pods'))
        self.assertTrue(counts_up_to_offered('touch', 'Pods'))
        self.assertFalse(counts_up_to_offered('touch', 'Dodge'))
        self.assertTrue(counts_up_to_offered('retro', 'Vitality'))

    def test_a_saved_counts_up_to_on_hp_still_loads(self):
        set_max_stats(self.char, self.SAVED_ON_HP)
        char = Char.objects.get(pk=self.char.pk)
        self.assertEqual(self.SAVED_ON_HP, get_max_stats(char))
        self.assertIn({'key': 'hp', 'value': 5000, 'mode': MAXIMUM_TRUNCATE},
                      page_state(char)['maximums'])

    def test_the_solution_page_leaves_out_a_counts_up_to_on_hp(self):
        set_max_stats(self.char, self.SAVED_ON_HP)

        class Solution(object):
            def get_stats_total(self):
                return {'hp': 9000, 'vit': 5000}

        rows = _maximums_reached(Char.objects.get(pk=self.char.pk), Solution())
        self.assertEqual([('Vitality', 4000, 5000)],
                         [(row['name'], row['asked'], row['reached']) for row in rows])


class ACopyCarriesTheMaximumsTests(_ABuild):

    def setUp(self):
        super().setUp()
        set_max_stats(self.char, MAXIMUMS)

    def test_a_duplicated_project_carries_them(self):
        self.client.post('/duplicatemyproject/%d/' % self.char.pk)
        copy = Char.objects.exclude(pk=self.char.pk).get()
        self.assertEqual(MAXIMUMS, get_max_stats(copy))

    def test_a_copy_to_the_beta_carries_them(self):
        request = RequestFactory().post('/copy/')
        request.user = self.owner
        request.session = self.client.session
        copied, _missing = copy_build(request, Char.objects.get(pk=self.char.pk), 'beta')
        copied = Char.objects.get(pk=copied.pk)
        self.assertEqual('beta', copied.game_version)
        self.assertEqual(MAXIMUMS, get_max_stats(copied))


class AMaximumBelowItsMinimumIsExplainedTests(_ABuild):

    def setUp(self):
        super().setUp()
        self.store({'Vitality': 500, 'AP': 8, MAXIMUMS_KEY: {
            'Vitality': {'value': 100, 'mode': MAXIMUM_ABSOLUTE},
            'AP': {'value': 4, 'mode': MAXIMUM_TRUNCATE}}})

    def test_only_the_absolute_maximum_is_a_conflict(self):
        self.assertEqual([{'name': 'Vitality', 'min': 500, 'max': 100}],
                         maximums_below_their_minimum(Char.objects.get(pk=self.char.pk)))

    def test_the_failure_page_says_which_maximum_to_raise(self):
        page = self.client.get('/infeasible/%d/' % self.char.pk).content.decode('utf-8')
        self.assertIn('Raise these', page)
        self.assertIn('minimum 500, maximum 100', page)

    def test_the_french_failure_page_says_it_in_french(self):
        page = self.client.get('/fr/infeasible/%d/' % self.char.pk,
                               HTTP_ACCEPT_LANGUAGE='fr').content.decode('utf-8')
        self.assertIn('Augmente ces', page)
        self.assertIn('minimum 500, maximum 100', page)


class _ElasticModelWithMaximums(_ElasticModel):

    def add_elastic_maximums(self):
        self.calls.append('elastic maximums')
        return []


class TheClosestSetOfABuildWithMaximumsSpeaksOfItsLimitsTests(_BuildMixin, TestCase):

    def failed(self):
        char = self.build()
        set_max_stats(char, {'Range': {'value': 3, 'mode': MAXIMUM_ABSOLUTE}})
        elastic = _ElasticModelWithMaximums(_Clock(), [(4, 'Optimal'), (3, 'Optimal')],
                                            [self.hat.id])
        self.solve_to_failure(char, elastic)
        self.assertIn('elastic maximums', elastic.calls)
        return char

    def test_the_failure_page_says_your_limits(self):
        page = self.page(self.failed())
        self.assertIn('This is the set that comes closest to your limits', page)
        self.assertNotIn('closest to your minimums', page)

    def test_the_french_failure_page_says_tes_limites(self):
        page = self.page(self.failed(), 'fr')
        self.assertIn('le plus de tes limites, en respectant', page)

    def test_a_kept_closest_set_says_your_limits(self):
        char = self.failed()
        self.client.post('/keepclosest/%d/' % char.pk)
        page = self.client.get('/solution/%d/' % char.pk).content.decode('utf-8')
        self.assertIn('Closest set to your limits: it does not meet all of them.', page)
        self.assertNotIn('Closest set to your minimums', page)
