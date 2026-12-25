# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A solve run in the request stores its set only while the build still asks what was solved, as a queued one does."""

import pickle

from django.test import TestCase

from chardata.char_blobs import read_char_blob
from chardata.models import Char
from chardata.tests_a_build_with_no_set_is_shown_its_closest_set import (
    ASKED_VITALITY, _Clock, _ElasticModel)
from chardata.tests_a_long_search_runs_alone_in_order_and_lands_like_a_solve import (
    _HookModel, _LongMixin)


class ASolveInTheRequestDropsItsSetWhenTheBuildChangedTests(_LongMixin, TestCase):

    def solved(self, during):
        """(answer, build) of a solve during which the build's row gets these fields."""
        self.no_worker()
        char = self.build()
        clock = _Clock()
        pooled = _HookModel(clock, 3, 'Optimal', [self.hat.id],
                            lambda: Char.objects.filter(pk=char.pk).update(**during))
        with self.solving(pooled, _ElasticModel(clock, [], [self.hat.id])):
            response = self.client.get('/fashion/%d/' % char.pk)
        char.refresh_from_db()
        return response, char

    def dropped(self, during):
        response, char = self.solved(during)
        self.assertEqual(200, response.status_code)
        page = response.content.decode('utf-8')
        self.assertIn('Your build changed during this search, so its result was dropped.', page)
        self.assertIn('action="/longsearch/%d/start/"' % char.pk, page)
        self.assertFalse(char.minimal_solution)
        return char

    def test_a_level_changed_meanwhile_stays_and_the_set_is_dropped(self):
        self.assertEqual(60, self.dropped({'level': 60}).level)

    def test_new_minimums_stay_and_the_set_is_dropped(self):
        minimums = pickle.dumps({'Vitality': ASKED_VITALITY + 1})
        char = self.dropped({'minimum_stats': minimums})
        self.assertEqual(ASKED_VITALITY + 1, read_char_blob(char.minimum_stats, {}, 'minimum_stats',
                                                            char)['Vitality'])

    def test_a_new_name_drops_nothing(self):
        response, char = self.solved({'name': 'Meanwhile'})
        self.assertTrue(response.url.startswith('/solution/%d/' % char.pk))
        self.assertEqual('Meanwhile', char.name)
        self.assertTrue(char.minimal_solution)
