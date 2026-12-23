# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A duplicated build says it is a copy in the language of the page it was duplicated from."""
from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from chardata.admin_stats import untouched_copy_q
from chardata.models import Char
from chardata.projects_view import COPY_SUFFIXES


class ADuplicateIsNamedInThePlayersLanguageTests(TestCase):

    def _build(self, name, owner=None):
        return Char.objects.create(name=name, owner=owner, level=200, char_class='Iop',
                                   link_shared=False,
                                   created_time=timezone.now())

    def test_the_suffix_follows_the_page(self):
        player = User.objects.create_user('player', 'player@test.local', 'pw-42-solid')
        self.client.force_login(player)
        build = self._build('Mule', player)
        for prefix, name in (('', 'Mule copy'), ('/fr', 'Mule copie'), ('/es', 'Mule copia'),
                             ('/pt', 'Mule cópia'), ('/de', 'Mule Kopie')):
            with self.subTest(prefix=prefix):
                answer = self.client.post(prefix + '/duplicateproject/', {'project_id': build.id})
                self.assertEqual('ok', answer.content.decode('utf-8'))
                self.assertEqual(name, Char.objects.latest('id').name)

    def test_an_untouched_copy_is_known_in_each_language(self):
        copies = {self._build('Mule' + suffix).id for suffix in COPY_SUFFIXES.values()}
        self._build('Mule')
        self.assertEqual(copies, set(Char.objects.filter(untouched_copy_q()).values_list('id', flat=True)))
