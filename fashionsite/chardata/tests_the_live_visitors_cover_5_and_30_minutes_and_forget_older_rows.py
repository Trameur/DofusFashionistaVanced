# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Live visitors are counted per browser over the last 5 and 30 minutes, kept as a daily salted hash, and forgotten after 35 minutes."""
import datetime
from unittest import mock

from django.conf import settings
from django.test import TestCase
from django.utils import timezone

from chardata import active_visitors
from chardata.models import ActiveVisitor


class TheWindowsCountEachBrowserOnceTests(TestCase):

    def setUp(self):
        self.now = timezone.now()

    def seen(self, minutes_ago, human, name):
        ActiveVisitor.objects.create(key=name, human=human,
                                     seen=self.now - datetime.timedelta(minutes=minutes_ago))

    def test_each_window_holds_what_reported_within_it(self):
        self.seen(1, True, 'a')
        self.seen(4, False, 'b')
        self.seen(10, True, 'c')
        self.seen(29, False, 'd')
        self.seen(31, True, 'e')
        self.assertEqual({'humans_5': 1, 'robots_5': 1, 'humans_30': 2, 'robots_30': 2},
                         active_visitors.counts(self.now))

    def test_reports_from_one_browser_are_one_visitor(self):
        for _ in range(3):
            active_visitors.record('203.0.113.7', 'Firefox', True, now=self.now)
        active_visitors.record('203.0.113.8', 'Firefox', True, now=self.now)
        self.assertEqual(2, active_visitors.counts(self.now)['humans_5'])

    def test_a_browser_seen_as_a_reader_stays_one(self):
        active_visitors.record('203.0.113.7', 'Firefox', True, now=self.now)
        active_visitors.record('203.0.113.7', 'Firefox', False, now=self.now)
        self.assertEqual({'humans_5': 1, 'robots_5': 0},
                         {k: v for k, v in active_visitors.counts(self.now).items() if k.endswith('_5')})

    def test_a_robot_that_makes_a_gesture_becomes_a_reader(self):
        active_visitors.record('203.0.113.7', 'Firefox', False, now=self.now)
        active_visitors.record('203.0.113.7', 'Firefox', True, now=self.now)
        self.assertEqual([True], list(ActiveVisitor.objects.values_list('human', flat=True)))


class NothingAboutTheVisitorIsKeptTests(TestCase):

    def test_the_key_is_a_short_hash_without_the_address_or_the_secret(self):
        active_visitors.record('203.0.113.7', 'Firefox', True)
        key = ActiveVisitor.objects.get().key
        self.assertRegex(key, r'^[0-9a-f]{32}$')
        self.assertNotIn('203', key)
        self.assertNotIn(settings.SECRET_KEY, key)

    def test_the_key_changes_with_the_day(self):
        day = datetime.date(2026, 12, 10)
        self.assertNotEqual(active_visitors.visitor_key('203.0.113.7', 'Firefox', day),
                            active_visitors.visitor_key('203.0.113.7', 'Firefox',
                                                        day + datetime.timedelta(days=1)))
        self.assertEqual(active_visitors.visitor_key('203.0.113.7', 'Firefox', day),
                         active_visitors.visitor_key('203.0.113.7', 'Firefox', day))


class OlderRowsAreForgottenTests(TestCase):

    def setUp(self):
        self.now = timezone.now()
        ActiveVisitor.objects.create(key='old', human=True,
                                     seen=self.now - datetime.timedelta(minutes=36))
        ActiveVisitor.objects.create(key='recent', human=True,
                                     seen=self.now - datetime.timedelta(minutes=34))

    def test_a_write_drops_rows_past_35_minutes(self):
        with mock.patch.object(active_visitors, '_pruned_at', None):
            active_visitors.record('203.0.113.7', 'Firefox', True, now=self.now)
        self.assertEqual({'recent', ActiveVisitor.objects.exclude(key='recent').get().key},
                         set(ActiveVisitor.objects.values_list('key', flat=True)))

    def test_a_worker_prunes_at_most_once_a_minute(self):
        with mock.patch.object(active_visitors, '_pruned_at', None), \
                mock.patch.object(active_visitors.time, 'monotonic', return_value=1000.0):
            active_visitors.prune(self.now)
            ActiveVisitor.objects.create(key='older', human=False,
                                         seen=self.now - datetime.timedelta(minutes=50))
            active_visitors.prune(self.now)
            self.assertTrue(ActiveVisitor.objects.filter(key='older').exists())
        with mock.patch.object(active_visitors, '_pruned_at', 1000.0), \
                mock.patch.object(active_visitors.time, 'monotonic', return_value=1061.0):
            active_visitors.prune(self.now)
        self.assertEqual(['recent'], list(ActiveVisitor.objects.values_list('key', flat=True)))
