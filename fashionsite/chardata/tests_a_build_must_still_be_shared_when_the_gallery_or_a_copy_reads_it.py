# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from unittest.mock import patch

from django.contrib.auth.models import AnonymousUser, User
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory, TestCase

from chardata import gallery_filters, projects_view
from chardata.encoded_char_id import encode_char_id
from chardata.models import Char, CharBaseStats
from chardata.tests_the_touch_gallery_filters_on_temporix import _solution


class SharedSourceTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user('aster')
        self.reader = User.objects.create_user('basil')
        self.source = Char.objects.create(
            owner=self.owner, name='Blue hat', char_name='River', char_class='Iop', char_build='Str',
            level=120, link_shared=True, game_version='dofus3', minimum_stats=b'', minimum_crits=b'',
            stats_weight=b'', options=b'', inclusions=b'', exclusions=b'')
        self.link = encode_char_id(self.source.pk)
        self.request = RequestFactory().post('/', {'version': 'beta'})
        self.request.user = self.reader
        self.request.session = self.client.session
        self.request.game_version = 'dofus3'

    def hide(self, *args):
        Char.objects.filter(pk=self.source.pk).update(link_shared=False, char_name='Secret', minimal_solution=b'')

    def test_the_gallery_drops_rows_that_changed_after_the_filter_selected_them(self):
        def selected(rows, *args):
            ids = [row[0] for row in rows]
            self.assertIn(self.source.pk, ids)
            Char.objects.filter(pk=self.source.pk).update(char_name='Secret', **change)
            return ids, True

        for change in ({'link_shared': False}, {'deleted': True}, {'game_version': 'beta'},
                       {'minimal_solution': b''}):
            with self.subTest(change=change), patch.object(gallery_filters, 'kept_ids', selected):
                Char.objects.filter(pk=self.source.pk).update(
                    link_shared=True, deleted=False, game_version='dofus3',
                    char_name='River', minimal_solution=_solution(False))
                response = self.client.get('/sharedbuilds/', {'hide_invalid': '1'})
                self.assertNotContains(response, 'Secret')
                self.assertEqual([], response.context['builds'])

    def test_a_guest_cannot_duplicate_a_build_hidden_after_the_link_check(self):
        self.request.user = AnonymousUser()
        with patch.object(projects_view, '_guest_copy_limit_reached', return_value=False), \
                patch.object(projects_view, 'guest_replace_asked', self.hide), \
                self.assertRaises(PermissionDenied):
            projects_view.duplicate_someones_project(self.request, self.link)
        self.assertEqual(1, Char.objects.count())

    def test_a_sibling_copy_checks_the_source_again_after_the_target_check(self):
        with patch.object(projects_view, 'guest_holds_a_build_there', self.hide), \
                self.assertRaises(PermissionDenied):
            projects_view.copy_someones_build_to_version(self.request, self.link)
        self.assertEqual(1, Char.objects.count())

    def test_a_link_without_a_stored_set_and_private_owner_and_admin_copies_still_work(self):
        CharBaseStats.objects.create(char=self.source, stat='Strength', total_value=17)
        projects_view.duplicate_someones_project(self.request, self.link)
        self.hide()
        self.reader.is_superuser = True
        for user in (self.reader, self.owner):
            self.request.user = user
            projects_view.duplicate_my_project(self.request, self.source.pk)
        self.assertEqual(4, Char.objects.count())
        self.assertEqual(4, CharBaseStats.objects.filter(total_value=17).count())
