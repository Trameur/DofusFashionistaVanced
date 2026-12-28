# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

import datetime
from unittest import mock

from django.db import DatabaseError, connection, transaction
from django.test import TransactionTestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from chardata import rate_limit
from chardata.models import RateCounter


class StaleCountersGoOnceTheTransactionEndedTests(TransactionTestCase):

    def setUp(self):
        self.age('old')

    def age(self, key):
        RateCounter.objects.create(key=key, count=1, window_start=timezone.now() - datetime.timedelta(days=2))

    def kept(self):
        return set(RateCounter.objects.values_list('key', flat=True))

    def test_a_new_key_outside_a_transaction_drops_them_at_once(self):
        for count in (lambda: rate_limit.note_hit('new', 60), lambda: rate_limit.take_hit('taken', 60, 5)):
            count()
            self.assertNotIn('old', self.kept())
            self.age('old')

    def test_a_new_key_inside_a_transaction_waits_for_its_end(self):
        for count in (lambda: rate_limit.note_hit('new', 60), lambda: rate_limit.take_hit('taken', 60, 5)):
            with transaction.atomic():
                count()
                self.assertIn('old', self.kept())
            self.assertNotIn('old', self.kept())
            self.age('old')

    def test_the_held_counter_outlives_the_cleaning_of_its_own_block(self):
        with rate_limit.one_at_a_time('held'):
            self.age('old too')
            rate_limit.note_hit('new', 60)
            self.assertIn('old too', self.kept())
        self.assertEqual({'held', 'new'}, self.kept())

    def test_nothing_is_deleted_without_a_stale_row(self):
        RateCounter.objects.all().delete()
        with CaptureQueriesContext(connection) as queries:
            rate_limit.note_hit('new', 60)
        self.assertFalse([query for query in queries if query['sql'].startswith('DELETE')])

    def test_a_long_backlog_goes_in_several_rounds(self):
        self.age('older')
        with mock.patch.object(rate_limit, 'PRUNED_AT_ONCE', 1):
            rate_limit.note_hit('first', 60)
            self.assertEqual(1, len(self.kept() & {'old', 'older'}))
            rate_limit.note_hit('second', 60)
        self.assertEqual({'first', 'second'}, self.kept())

    def test_a_failed_cleaning_still_counts_the_hit(self):
        with mock.patch.object(rate_limit, '_prune', side_effect=DatabaseError('locked')), \
                self.assertLogs('django.db.backends.base', 'ERROR'):
            self.assertEqual(1, rate_limit.note_hit('new', 60))
        self.assertEqual(1, rate_limit.hits('new', 60))
