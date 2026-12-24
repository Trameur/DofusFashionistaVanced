# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A share link of our own site pasted in the Wakfu import brings the build behind it."""

import json
from unittest import mock

from django.contrib.auth.models import User
from django.utils.html import escape

from chardata import user_preferences, wakfu_build_file, wakfu_outside_build, wakfu_solution
from chardata.models import Char, ImportAttempt
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import BROWSER
from chardata.util import shared_build_path
from chardata.wakfu_draft import Draft, Piece
from chardata.wakfu_solution_for_tests import ResultPageCase, pieces

SITE = 'https://dofusfashionista.gg'


class AWakfuShareLinkPastedInTheImportBringsItsBuild(ResultPageCase):

    def setUp(self):
        super().setUp()
        wakfu_build_file.write(self.char, wakfu_outside_build.assemble(Draft(
            class_id=8, level=self.char.level, elements=('fire',),
            pieces=[Piece((ident,)) for ident in pieces().values()])).reading)
        Char.objects.filter(pk=self.char.pk).update(link_shared=True)
        self.char.refresh_from_db()
        self.link = SITE + shared_build_path(self.char)
        self.client.force_login(User.objects.create_user('reader', password='x'))

    def post(self, text, **extra):
        return self.client.post('/wakfu/import/text/', {'text': text, **extra},
                                HTTP_USER_AGENT=BROWSER)

    def test_the_build_behind_the_link_is_shown_and_made_only_once_confirmed(self):
        before = Char.objects.count()
        worn = wakfu_solution.read(self.char).item_per_slot
        self.assertEqual(pieces(), worn)
        with mock.patch('requests.sessions.Session.request') as fetched:
            preview = self.post(self.link)
            self.assertEqual((200, before), (preview.status_code, Char.objects.count()))
            self.assertContains(preview, 'name="confirm"')
            made = self.post(self.link, confirm='1')
        fetched.assert_not_called()
        self.assertEqual((302, before + 1), (made.status_code, Char.objects.count()))
        copy = Char.objects.latest('pk')
        self.assertEqual(('reader', self.char.level), (copy.owner.username, copy.level))
        self.assertEqual(worn, wakfu_solution.read(copy).item_per_slot)

    def copy_of(self, text):
        """The build made by confirming a text, read again from the database."""
        self.assertEqual(302, self.post(text, confirm='1').status_code)
        return Char.objects.latest('pk')

    def test_the_owner_of_a_private_build_gets_a_private_copy_whatever_the_account_says(self):
        self.client.force_login(self.owner)
        link = SITE + '/wakfu/solution/%d/' % self.char.pk
        for shared, setting in ((False, True), (False, False), (True, True), (True, False)):
            with self.subTest(shared=shared, setting=setting):
                Char.objects.filter(pk=self.char.pk).update(link_shared=shared)
                user_preferences.set_flag(
                    self.owner, user_preferences.PUBLISH_NEW_BUILDS, setting)
                copy = self.copy_of(link)
                public = shared and setting
                self.assertEqual((public, public), (copy.link_shared, copy.auto_publish))
                self.assertTrue(wakfu_solution.read(copy).item_per_slot)

    def test_the_copy_of_someone_elses_build_and_a_file_follow_the_account(self):
        reader = User.objects.get(username='reader')
        file = json.dumps(wakfu_build_file.export_build(self.char))
        for setting in (True, False):
            user_preferences.set_flag(reader, user_preferences.PUBLISH_NEW_BUILDS, setting)
            for text in (self.link, file):
                with self.subTest(setting=setting, text=text[:8]):
                    self.assertEqual(setting, self.copy_of(text).link_shared)

    def test_the_link_is_read_without_its_scheme_between_brackets_and_in_another_language(self):
        path = shared_build_path(self.char)
        for link in ('dofusfashionista.gg' + path, '<%s>' % self.link, SITE + '/fr' + path,
                     SITE + '/wakfu/solution/%d/' % self.char.pk):
            with self.subTest(link=link):
                self.assertContains(self.post(link), 'name="confirm"')

    def test_a_build_its_owner_does_not_share_is_not_shown(self):
        Char.objects.filter(pk=self.char.pk).update(link_shared=False)
        before = Char.objects.count()
        for link, reason in ((self.link, 'No public build at that link.'),
                             (SITE + '/wakfu/solution/%d/' % self.char.pk,
                              'That build is private.')):
            with self.subTest(link=link):
                self.assertContains(self.post(link, confirm='1'), reason, status_code=400)
        self.assertEqual(before, Char.objects.count())

    def test_the_owner_reads_a_build_not_shared(self):
        Char.objects.filter(pk=self.char.pk).update(link_shared=False)
        self.client.force_login(self.char.owner)
        self.assertContains(self.post(self.link), 'name="confirm"')

    def test_a_deleted_build_is_not_shown(self):
        Char.objects.filter(pk=self.char.pk).update(deleted=True)
        self.assertContains(self.post(self.link), 'No public build at that link.', status_code=400)

    def test_a_dofus_build_is_sent_to_the_import_of_its_game(self):
        dofus = Char.objects.create(owner=self.char.owner, name='x', char_name='x',
                                    char_class='Cra', level=50, link_shared=True,
                                    game_version='touch')
        response = self.post(SITE + shared_build_path(dofus))
        self.assertContains(response, 'href="/touch/import/text/"', status_code=400)

    def test_a_page_of_the_site_that_is_no_build_says_what_to_paste(self):
        for page in ('/wakfu/', '/wakfu/encyclopedia/', '/wakfu/s/'):
            with self.subTest(page=page):
                self.assertContains(self.post(SITE + page), 'copy its share link here',
                                    status_code=400)

    def test_a_link_among_other_words_is_left_out_with_what_to_do(self):
        self.assertContains(self.post('look at this %s' % self.link),
                            escape('paste it alone, without other words'), status_code=400)

    def test_the_link_is_not_kept_with_the_attempt(self):
        self.post(self.link)
        for row in ImportAttempt.objects.all():
            self.assertNotIn('dofusfashionista.gg/wakfu/s', str([
                getattr(row, one.attname) for one in ImportAttempt._meta.concrete_fields]))
        self.assertEqual(1, ImportAttempt.objects.count())
