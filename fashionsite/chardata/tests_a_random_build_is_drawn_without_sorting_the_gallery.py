# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A random build is drawn among all the shared builds of its version, without sorting them in the database."""
import random
from collections import Counter
from unittest import mock

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from chardata import home_view
from chardata.encoded_char_id import encode_char_id
from chardata.models import Char
from chardata.shared_builds_view import _shared_chars


def _build(**changes):
    fields = dict(name='Iop', char_name='', char_class='Iop', char_build='', level=200, minimum_stats=b'',
                  minimum_crits=b'', stats_weight=b'', options=b'', inclusions=b'', exclusions=b'',
                  minimal_solution=b'set', link_shared=True, game_version='dofus3')
    fields.update(changes)
    return Char.objects.create(**fields)


class RandomBuildTests(TestCase):

    def setUp(self):
        state = random.getstate()
        self.addCleanup(random.setstate, state)
        random.seed(7)

    def _drawn(self):
        return list(home_view._drawn_ids(_shared_chars('dofus3')))

    def _answer(self, readable=lambda char: True):
        with mock.patch('chardata.shared_builds_view.readable_build', side_effect=readable):
            return self.client.get('/random/')['Location']

    def test_only_shared_builds_with_a_set_of_the_version_are_drawn_each_once(self):
        kept = [_build().pk for _ in range(5)]
        for changes in ({'link_shared': False}, {'deleted': True}, {'minimal_solution': b''},
                        {'game_version': 'retro'}):
            _build(**changes)
        for draws in (1, 3, 200):
            with self.subTest(draws=draws), mock.patch.object(home_view, 'RANDOM_DRAWS', draws):
                self.assertEqual(kept, sorted(self._drawn()))

    def test_a_build_after_a_long_gap_is_drawn_as_often_as_its_neighbours(self):
        kept = [_build(pk=pk).pk for pk in (1, 2, 3, 400)]
        first = Counter(self._drawn()[0] for _ in range(800))
        with mock.patch.object(home_view, 'RANDOM_DRAWS', 100):
            sparse = Counter(self._drawn()[0] for _ in range(800))
        self.assertEqual(set(kept), set(first))
        self.assertEqual(set(kept), set(sparse))
        for count in list(first.values()) + list(sparse.values()):
            self.assertAlmostEqual(200, count, delta=70)

    def test_no_query_sorts_the_builds(self):
        for _ in range(5):
            _build()
        with CaptureQueriesContext(connection) as queries:
            self._drawn()
        self.assertTrue(queries.captured_queries)
        for query in queries.captured_queries:
            self.assertNotIn('ORDER BY', query['sql'])
            self.assertNotIn('RAND', query['sql'])

    def test_a_full_gallery_is_not_listed_once_a_drawn_build_is_readable(self):
        for _ in range(12):
            _build()
        with mock.patch.object(home_view, 'RANDOM_DRAWS', 6), \
                CaptureQueriesContext(connection) as queries:
            next(home_view._drawn_ids(_shared_chars('dofus3')))
        self.assertEqual(2, len(queries.captured_queries))

    def test_a_build_gone_since_the_draw_and_an_unreadable_one_are_passed_over(self):
        gone, unreadable, kept = (_build(name=name) for name in ('Gone', 'Unreadable', 'Kept'))
        drawn = [gone.pk, unreadable.pk, kept.pk]
        gone.delete()
        with mock.patch.object(home_view, '_drawn_ids', return_value=iter(drawn)):
            self.assertIn('/%s/' % encode_char_id(kept.pk), self._answer(lambda char: char.pk != unreadable.pk))

    def test_no_shared_build_leads_to_the_gallery(self):
        self.assertTrue(self._answer().endswith('/sharedbuilds/'))
