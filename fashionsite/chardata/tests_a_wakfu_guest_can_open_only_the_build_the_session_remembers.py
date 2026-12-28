from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.test import TestCase

from chardata.anon_projects import remember_anon_char
from chardata.tests_a_wakfu_char_saves_without_a_schema_change import _request, _wakfu_char
from chardata.util import get_char_or_raise


class WakfuGuestTests(TestCase):

    def test_the_same_guest_needs_the_build_in_the_session_and_the_right_game(self):
        char = _wakfu_char()
        request = _request('wakfu')
        request.session = self.client.session
        with self.assertRaises(PermissionDenied):
            get_char_or_raise(request, char.pk)
        remember_anon_char(request, char)
        self.assertEqual(char.pk, get_char_or_raise(request, char.pk).pk)
        with self.assertRaises(PermissionDenied):
            get_char_or_raise(request, _wakfu_char().pk)
        request.game_version = 'dofus3'
        with self.assertRaises(Http404):
            get_char_or_raise(request, char.pk)
