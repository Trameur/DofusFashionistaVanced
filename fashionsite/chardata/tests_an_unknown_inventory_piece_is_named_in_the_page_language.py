# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A piece missing from the catalogue is named in the language of the inventory page, with its number."""
from django.contrib.auth.models import User
from django.test import TestCase

from chardata.models import InventoryFolder, InventoryItem


class AnUnknownPieceTests(TestCase):

    def test_the_five_languages(self):
        user = User.objects.create_user('unknownpiece', 'unknownpiece@example.test', 'pw')
        folder = InventoryFolder.objects.create(user=user, name='Bank')
        InventoryItem.objects.create(folder=folder, item_id=999999999)
        self.client.force_login(user)
        for lang, name in (('en', 'Unknown item'), ('fr', 'Objet inconnu'), ('es', 'Objeto desconocido'),
                           ('pt', 'Item desconhecido'), ('de', 'Unbekannter Gegenstand')):
            with self.subTest(lang=lang):
                self.assertContains(self.client.get('%s/inventory/' % ('' if lang == 'en' else '/' + lang)), '%s #999999999' % name)
