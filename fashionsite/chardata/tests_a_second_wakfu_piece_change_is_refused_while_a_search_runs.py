# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.
"""A piece change asked while another search of the build runs is refused in words, never dropped."""
import json
from unittest import mock

from chardata import long_search, long_search_view
from chardata.models import LongSearch
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char, pieces

REFUSED = 'Nothing was changed: another search is running for this build.'


class ASecondWakfuPieceChangeTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        for lane in range(2):
            long_search.hold_lease(str(lane), lane)

    def swap(self, slot, start='', **values):
        name = 'exchange' if values else 'remove'
        return self.client.post(start + self.path(name), {'slot': slot, **values})

    def waits(self, response, start=''):
        change = LongSearch.objects.filter(kind=long_search.CHANGE).order_by('id').last()
        self.assertEqual('%s/wakfu/longsearch/%d/wait/%s' % (
            start, self.char.pk, '?search=%d' % change.pk if change else ''),
            response['Location'])

    def test_another_change_is_refused_in_its_slot(self):
        self.waits(self.swap('HEAD'))
        for start in ('', '/fr'):
            for slot, values in (('BELT', {}), ('HEAD', {'item_id': pieces()['HEAD']})):
                with self.subTest(slot=slot, start=start):
                    refused = self.swap(slot, start, **values)
                    self.assertIn('%s%s?done=' % (start, self.path('solution')),
                                  refused['Location'])
                    self.assertIn('slot-' + slot, refused['Location'])
        self.assertContains(self.client.get(self.swap('BELT')['Location']), REFUSED)
        self.assertEqual(1, LongSearch.objects.count())

    def test_a_change_during_a_full_search_is_refused(self):
        self.waits(self.client.get(self.path('fashion')))
        self.assertContains(self.client.get(self.swap('HEAD')['Location']), REFUSED)

    def test_the_same_change_asked_twice_opens_its_wait_page(self):
        for values in ({}, {'item_id': pieces()['HEAD']}):
            with self.subTest(values=values):
                for start in ('', '', '/fr'):
                    self.waits(self.swap('HEAD', start, **values), start)
                self.assertEqual(1, LongSearch.objects.count())
                LongSearch.objects.all().delete()

    def test_a_change_done_before_its_answer_is_not_refused_for_the_search_started_since(self):
        queue = long_search.queue

        def done_at_once(request, char, level, scale, kind, args):
            answer = queue(request, char, level, scale, kind, args)
            LongSearch.objects.update(state=LongSearch.FOUND)
            queue(request, char, level, scale)
            return answer

        with mock.patch.object(long_search_view, 'queue', done_at_once):
            self.waits(self.swap('HEAD'))
        self.assertEqual([(long_search.CHANGE, LongSearch.FOUND),
                          (long_search.SOLVE, LongSearch.QUEUED)],
                         list(LongSearch.objects.order_by('id').values_list('kind', 'state')))

    def test_the_page_of_a_change_follows_it_and_not_the_search_started_since(self):
        note = 'done=removed&slot=HEAD#slot-HEAD'
        wait = self.swap('HEAD')['Location']
        change = LongSearch.objects.get()
        page = self.client.get(wait).content.decode('utf-8')
        state = '/longsearch/%d/state/?search=%d' % (self.char.pk, change.pk)
        result = wait.replace('/wait/', '/result/')
        self.assertIn(state, page)
        self.assertIn(result, page)
        LongSearch.objects.update(state=LongSearch.FOUND, args=json.dumps({'note': note}))
        self.client.post(self.path('searchagain'))
        self.assertEqual('done', self.client.get('/wakfu' + state).json()['state'])
        self.assertEqual(result, self.client.get(wait)['Location'])
        self.assertEqual(self.path('solution') + '?' + note, self.client.get(result)['Location'])
        for number in ('', '?search=x', '?search=0', '?search=' + '9' * 40):
            with self.subTest(number=number):
                state = self.client.get('/wakfu/longsearch/%d/state/%s' % (self.char.pk, number))
                self.assertEqual('queued', state.json()['state'])
        LongSearch.objects.filter(pk=change.pk).update(
            char=make_char(self.char.owner))
        self.assertEqual(200, self.client.get(wait).status_code)

    def test_a_change_after_the_search_ended_is_queued(self):
        self.swap('HEAD')
        LongSearch.objects.update(state=LongSearch.FAILED)
        self.waits(self.swap('BELT'))
        self.assertEqual({'slot': 'BELT', 'item': None}, {
            name: long_search.job_args(long_search.latest(self.char))[name]
            for name in ('slot', 'item')})
