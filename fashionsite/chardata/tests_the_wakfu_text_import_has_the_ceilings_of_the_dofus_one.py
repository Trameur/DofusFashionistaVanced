"""The Wakfu text import has the ceilings of the Dofus one, signed in or not."""
import unittest
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase

from chardata import wakfu_build_file_view
from chardata.wakfu_flag_for_tests import wakfu_flag
from fashionistapulp import wakfu_sublimations


@unittest.skipIf(wakfu_sublimations.load() is None,
                 'generate_wakfu_special_items.py has not been run')
class TheWakfuImportHasTheCeilingsOfTheDofusOne(TestCase):

    def statuses(self, count):
        with wakfu_flag(True):
            return [self.client.post('/wakfu/import/text/', {'text': 'no build here'}).status_code
                    for _ in range(count)]

    def test_a_signed_in_player_has_a_ceiling_of_their_own(self):
        self.client.force_login(User.objects.create_user('reader', 'r@x.test', 'pw'))
        with mock.patch.object(wakfu_build_file_view, 'IMPORT_POSTS_PER_ADDRESS', 1), \
                mock.patch.object(wakfu_build_file_view, 'IMPORT_POSTS_PER_ACCOUNT', 3):
            self.assertEqual([400, 400, 400, 429], self.statuses(4))

    def test_a_guest_keeps_the_address_ceiling(self):
        with mock.patch.object(wakfu_build_file_view, 'IMPORT_POSTS_PER_ADDRESS', 2):
            self.assertEqual([400, 400, 429], self.statuses(3))
