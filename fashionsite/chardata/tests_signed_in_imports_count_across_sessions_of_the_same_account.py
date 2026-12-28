from unittest import mock, skipIf

from django.contrib.auth.models import User
from django.test import Client, TestCase

from chardata import text_build_view, wakfu_build_file_view
from chardata.tests_the_text_import_bounds_what_a_guest_can_start import BROWSER, THROTTLED
from chardata.wakfu_flag_for_tests import wakfu_flag
from fashionistapulp import wakfu_sublimations


class SignedInImportTests(TestCase):

    def setUp(self):
        reader = User.objects.create_user('reader')
        other = Client()
        self.client.force_login(reader)
        other.force_login(reader)
        neighbour = Client()
        neighbour.force_login(User.objects.create_user('neighbour'))
        self.browsers = [self.client, other, self.client, other, neighbour]

    def test_dofus_counts_the_fourth_post_across_browsers_but_not_across_accounts(self):
        with mock.patch.object(text_build_view, 'IMPORT_POSTS_PER_ACCOUNT', 3):
            pages = [browser.post('/import/text/', {'text': 'some words that are not an item'},
                                  HTTP_USER_AGENT=BROWSER).content.decode()
                     for browser in self.browsers]
        self.assertEqual([False, False, False, True, False], [THROTTLED in page for page in pages])

    def test_the_signed_in_address_limit_still_applies_across_accounts(self):
        browsers = [self.client, self.browsers[-1], Client(), Client()]
        browsers[2].force_login(User.objects.create_user('third'))
        browsers[3].force_login(User.objects.create_user('fourth'))
        with mock.patch.object(text_build_view, 'IMPORT_POSTS_PER_ACCOUNT', 1):
            pages = [browser.post('/import/text/', {'text': 'no item here'},
                                  HTTP_USER_AGENT=BROWSER).content.decode()
                     for browser in browsers]
        self.assertEqual([False, False, False, True], [THROTTLED in page for page in pages])

    @skipIf(wakfu_sublimations.load() is None, 'generate_wakfu_special_items.py has not been run')
    def test_wakfu_counts_the_fourth_post_across_browsers_but_not_across_accounts(self):
        with wakfu_flag(True), mock.patch.object(wakfu_build_file_view, 'IMPORT_POSTS_PER_ACCOUNT', 3):
            statuses = [browser.post('/wakfu/import/text/', {'text': 'no build here'}).status_code
                        for browser in self.browsers]
        self.assertEqual([400, 400, 400, 429, 400], statuses)
