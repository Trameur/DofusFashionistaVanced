# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A test that asks for a turn gets it whatever CPU the search took: only a clock a test sets itself can cut one."""
import time
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase

from chardata import turn_limits
from chardata.tests_the_character_tab_of_the_target_picker import _make_build


class NoTurnIsCutTests(TestCase):

    def setUp(self):
        owner = User.objects.create_user('owner', 'o@x.test', 'pw-42-solid')
        self.client.force_login(owner)
        self.path = '/best_combo/%d/' % _make_build(owner, 'dofus3', 'Build', 'Iop', 200).pk

    def _turn(self):
        return self.client.post(self.path, {}).json()['best_combo']

    def test_the_cpu_a_search_takes_is_not_counted(self):
        before = turn_limits.cpu_clock()
        end = time.thread_time() + 0.1
        while time.thread_time() < end:
            pass
        self.assertEqual(before, turn_limits.cpu_clock())
        self.assertGreater(self._turn()['total'], 0)

    def test_the_clock_of_a_test_still_cuts_it(self):
        with mock.patch.object(turn_limits, 'cpu_clock', mock.Mock(side_effect=range(0, 10 ** 6, 5))):
            self.assertIsNone(self._turn())
