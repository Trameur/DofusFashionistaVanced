# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Builds made while Wakfu was open leave the API, the sitemap, the workshop and the search queue when it closes."""

import json
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from chardata import long_search
from chardata.encoded_char_id import encode_char_id
from chardata.models import Char, LongSearch
from chardata.wakfu_flag_for_tests import wakfu_flag


class AStoredWakfuBuildIsShownNowhereOnceWakfuIsClosedTests(TestCase):
    def setUp(self):
        cache.clear()
        self.owner = get_user_model().objects.create_user('closed_owner', password='x')
        self.char = Char.objects.create(
            owner=self.owner, name='Marker', char_name='Marker', char_class='Iop', char_build='',
            level=110, minimum_stats=b'', minimum_crits=b'', stats_weight=b'', options=b'',
            inclusions=b'', exclusions=b'', minimal_solution=b'kept', link_shared=True,
            game_version='wakfu')

    def _closed(self):
        switched = wakfu_flag(False)
        switched.__enter__()
        self.addCleanup(switched.__exit__, None, None, None)

    def test_the_api_lists_no_wakfu_build(self):
        self._closed()
        for path in ('/api/v1/shared-builds/?game_version=wakfu',
                     '/api/v1/tier-list/?game_version=wakfu'):
            answer = self.client.get(path).content.decode('utf-8')
            self.assertNotIn('Marker', answer, path)
            self.assertNotIn('Iop', answer, path)

    def test_the_api_answers_404_for_the_build(self):
        self._closed()
        path = '/api/v1/shared-builds/%s/' % encode_char_id(self.char.id)
        self.assertEqual(404, self.client.get(path).status_code)

    def test_the_sitemap_names_no_wakfu_address(self):
        self._closed()
        answer = self.client.get('/sitemap-pages.xml').content.decode('utf-8')
        self.assertIn('<loc>', answer)
        self.assertNotIn('wakfu', answer.lower())

    def test_the_owner_gets_no_wakfu_link_from_the_workshop(self):
        self._closed()
        self.client.force_login(self.owner)
        answer = self.client.get('/workshop/solutioningredients/%d/' % self.char.id)
        self.assertNotIn('wakfu', answer.content.decode('utf-8').lower())
        self.assertEqual(404, answer.status_code)

    def test_a_search_claimed_before_closure_ends_without_an_error_and_keeps_the_set(self):
        now = timezone.now()
        LongSearch.objects.create(
            char_id=self.char.id, level='standard', scale=1, visitor='user:%d' % self.owner.id,
            address='', created=now, seen=now, kind=long_search.SOLVE, args=json.dumps({}))
        long_search.hold_lease('any')
        with self.settings(EXPERIMENTS={'WAKFU': True}):
            job = long_search.claim_next()
        self._closed()
        with mock.patch.object(long_search.logger, 'exception') as mailed:
            long_search.run(job)
        self.assertFalse(mailed.called)
        job.refresh_from_db()
        self.assertEqual(LongSearch.CHANGED, job.state)
        self.char.refresh_from_db()
        self.assertEqual(b'kept', bytes(self.char.minimal_solution))

    def test_the_same_build_is_in_the_sitemap_while_wakfu_is_open(self):
        from chardata.solution import set_minimal_solution
        from chardata.wakfu_build_options import WakfuChoices, store
        from chardata.wakfu_solution_for_tests import IOP, make_solution
        with wakfu_flag(True):
            store(self.char, WakfuChoices(class_id=IOP, preset='damage_melee_single', elements=('fire',)))
            set_minimal_solution(self.char, make_solution(self.char))
            answer = self.client.get('/sitemap-pages.xml').content.decode('utf-8')
        self.assertIn('/wakfu/s/', answer)
