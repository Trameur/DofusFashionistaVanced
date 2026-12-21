# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The cap on builds per version is one COUNT, on this owner's live builds of this version."""
from unittest import mock

from django.contrib.auth.models import AnonymousUser, User
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from chardata import create_project_view
from chardata.create_project_view import project_cap_reached
from chardata.models import Char
from chardata.tests_a_supporter_badge_shows_only_for_an_active_flagged_account import _build


class TheBuildCapCountsWithoutLoadingTheBuildsTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user('capfern', 'capfern@example.test', 'pw')
        limit = mock.patch.object(create_project_view, 'MAXIMUM_NUMBER_OF_PROJECTS', 2)
        limit.start()
        self.addCleanup(limit.stop)

    def test_the_cap_is_reached_at_the_limit_not_before(self):
        _build(self.user, 'One')
        self.assertFalse(project_cap_reached(self.user, 'dofus3'))
        _build(self.user, 'Two')
        self.assertTrue(project_cap_reached(self.user, 'dofus3'))
        self.assertFalse(project_cap_reached(self.user, 'retro'))

    def test_deleted_builds_and_other_owners_do_not_count(self):
        _build(self.user, 'One')
        Char.objects.filter(pk=_build(self.user, 'Gone').pk).update(deleted=True)
        _build(User.objects.create_user('other', 'other@example.test', 'pw'), 'Theirs')
        self.assertFalse(project_cap_reached(self.user, 'dofus3'))

    def test_a_guest_and_a_tester_have_no_cap(self):
        self.assertFalse(project_cap_reached(AnonymousUser(), 'dofus3'))
        _build(self.user, 'One')
        _build(self.user, 'Two')
        with mock.patch.object(create_project_view, 'TESTER_USERS', [self.user.email]):
            self.assertFalse(project_cap_reached(self.user, 'dofus3'))

    def test_the_check_reads_no_build(self):
        _build(self.user, 'One')
        with CaptureQueriesContext(connection) as captured:
            project_cap_reached(self.user, 'dofus3')
        self.assertEqual(1, len(captured))
        self.assertIn('COUNT(', captured[0]['sql'].upper())
        self.assertNotIn('minimal_solution', captured[0]['sql'])
