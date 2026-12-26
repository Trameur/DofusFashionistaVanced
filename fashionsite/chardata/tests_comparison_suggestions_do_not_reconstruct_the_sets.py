# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import json
import pickle
from unittest import mock

from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase

from chardata import compare_sets_view, wakfu_builds
from chardata.models import Char
from chardata.solution import set_minimal_solution
from chardata.tests_the_touch_gallery_filters_on_temporix import _solution
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char, make_solution


class ComparisonSuggestionsTests(TestCase):

    def test_all_matching_names_and_ids_stay_in_order_in_one_query(self):
        owner = User.objects.create(username='indigo-search')
        other = User.objects.create(username='ochre-search')
        saved = _solution(False)

        def build(name, **changes):
            fields = dict(owner=owner, name=name, char_name='Azure', char_class='Iop', char_build='',
                          level=200, minimum_stats=b'', minimum_crits=b'', stats_weight=b'', options=b'',
                          inclusions=b'', exclusions=b'', minimal_solution=saved, link_shared=False)
            return Char.objects.create(**dict(fields, **changes))

        for n in range(40):
            build('Étoile %02d' % n)
        build('étoile', owner=other)
        build('étoile', game_version='retro')
        build('étoile', deleted=True)
        build('étoile', minimal_solution=b'')
        build('étoile', minimal_solution=pickle.dumps({}))
        build('Etoile')
        request = RequestFactory().post('/compare_set_search_proj_name/', {'name[term]': 'ét'})
        request.user = owner
        request.game_version = 'dofus3'
        candidates = Char.objects.filter(owner=owner, game_version='dofus3').exclude(deleted=True)
        expected = [{'label': char.name, 'idx': char.pk} for char in candidates
                    if 'ét' in char.name.lower() and compare_sets_view.get_solution(char) is not None]
        self.assertEqual(40, len(expected))
        with mock.patch.object(compare_sets_view, 'get_solution',
                               wraps=compare_sets_view.get_solution) as opened, self.assertNumQueries(1):
            response = compare_sets_view.compare_set_search_proj_name(request)
        opened.assert_not_called()
        self.assertEqual(expected, json.loads(response.content))


class WakfuComparisonSuggestionsTests(ResultPageCase):

    def test_only_a_set_still_wearing_a_piece_is_suggested(self):
        empty = make_char(self.owner)
        set_minimal_solution(empty, make_solution(empty, item_per_slot={}))
        make_char(self.owner)
        with mock.patch.object(wakfu_builds, 'worn_ids', wraps=wakfu_builds.worn_ids) as worn:
            answer = self.client.post('/wakfu/compare_set_search_proj_name/', {'name[term]': 'bra'})
        self.assertEqual(2, worn.call_count)
        self.assertEqual([{'label': self.char.name, 'idx': self.char.pk}], answer.json())
