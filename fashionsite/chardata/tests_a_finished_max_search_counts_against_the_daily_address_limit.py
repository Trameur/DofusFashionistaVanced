from unittest import mock

from django.test import TestCase

from chardata import long_search
from chardata.models import LongSearch
from chardata.tests_a_build_with_no_set_is_shown_its_closest_set import _Clock, _ElasticModel
from chardata.tests_a_long_search_runs_alone_in_order_and_lands_like_a_solve import _LimitModel
from chardata.tests_every_search_runs_in_the_background_and_standard_never_waits_behind_max import (
    _QueueMixin)


class DailyAddressLimitTests(_QueueMixin, TestCase):

    @mock.patch.object(long_search, 'DAILY_PER_ADDRESS', 1)
    def test_another_account_at_the_same_address_gets_standard_instead_of_max(self):
        first = self.queue(self.build(), 'max')
        self.assertEqual(('max', 4), (first.level, first.scale))
        self.assertEqual(first.pk, long_search.claim_next().pk)
        clock = _Clock()
        self.solve(first, _LimitModel(clock, 3, 'Optimal', [self.hat.id]),
                   _ElasticModel(clock, [], [self.hat.id]))
        self.assertEqual(LongSearch.FOUND, first.state)
        char, client = self.owned_by_another('second')
        second = self.queue(char, 'max', client)
        self.assertNotEqual(first.visitor, second.visitor)
        self.assertTrue(first.address)
        self.assertEqual(first.address, second.address)
        self.assertEqual(('standard', 1), (second.level, second.scale))
        self.assertIs(True, long_search.job_args(second).get('shorter'))
