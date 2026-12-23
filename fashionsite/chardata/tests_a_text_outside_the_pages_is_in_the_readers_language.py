# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The compare error, the comment mail of an unnamed build, the installed app and the maintenance page
speak the reader's language."""
import json
import os
from unittest import mock

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase
from django.utils import translation

from chardata.models import Char, UserAlias

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')


class ATextOutsideThePagesIsTranslatedTests(TestCase):

    def test_the_compare_error(self):
        sent = {'links': json.dumps([])}
        for language, start in (('en', 'Error: '), ('fr', 'Erreur\u00a0: '), ('es', 'Error: ')):
            with self.subTest(language=language):
                self.client.cookies['django_language'] = language
                said = self.client.post('/choose_compare_sets_post/', sent, headers={'accept-language': language})
                self.assertTrue(said.content.decode('utf-8').startswith(start), said.content)

    def test_the_mail_about_a_build_without_a_name(self):
        from chardata import comment_view
        owner = User.objects.create_user('owner', 'owner@x.test', 'pw')
        UserAlias.objects.create(user=owner, alias='owner', notify_comments=True)
        writer = User.objects.create_user('writer', 'writer@x.test', 'pw')
        build = Char.objects.create(owner=owner, name='', char_name='', char_class='Iop', level=150, link_shared=True)
        comment = mock.Mock(user=writer, user_id=writer.id, content='a fine build', id=1)
        with mock.patch.object(comment_view, '_author_language', return_value='fr'),                 mock.patch.object(comment_view, '_build_share_url', return_value='https://x.test/'):
            comment_view._notify_build_owner(None, build, comment)
        self.assertEqual(1, len(mail.outbox))
        self.assertNotIn('your build', mail.outbox[0].subject + mail.outbox[0].body)
        self.assertIn('Iop', mail.outbox[0].subject)

    def test_the_installed_app(self):
        for language in ('en', 'fr', 'es'):
            with self.subTest(language=language):
                read = self.client.get('/manifest.webmanifest', headers={'accept-language': language}).json()
                with translation.override(language):
                    self.assertEqual(translation.gettext('Dofus Set Builder and Optimizer'), read['description'])
                self.assertEqual(language, read['lang'])

    def test_the_maintenance_page(self):
        with open(os.path.join(ROOT, 'docker', 'maintenance.html'), encoding='utf-8') as handle:
            page = handle.read()
        for language in ('en', 'fr', 'es', 'pt', 'de'):
            self.assertIn('<p lang="%s">' % language, page)
