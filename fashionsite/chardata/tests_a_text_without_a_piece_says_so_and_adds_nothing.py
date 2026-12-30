# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Reading an empty text asks for one, and the add button works only when a piece was recognised."""
from unittest import skipIf

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.inventory_script_for_tests import run_on_page
from chardata.inventory_view import LOCALIZED_UI
from chardata.models import InventoryFolder, InventoryItem
from chardata.node_for_tests import NODE

READ = """
    var add = document.getElementById('inv-ocr-add'), text = document.getElementById('inv-text-input');
    async function read(value, found) {
        answers.push({items: found ? [{id: 1, name: 'Mist Hat', level: 1, stats: []}] : []});
        text.value = value;
        document.getElementById('inv-text-read').click();
        await settled();
    }
"""


@skipIf(NODE is None, 'node is not installed')
class TextWithoutAPieceTests(TestCase):

    def setUp(self):
        user = User.objects.create_user('reader', password='pw')
        folder = InventoryFolder.objects.create(user=user, name='Bank')
        self.card = InventoryItem.objects.create(folder=folder, item_id=12623).id
        self.client.force_login(user)
        self.page = self.client.get('/inventory/?folder=%d' % folder.id, HTTP_ACCEPT_LANGUAGE='en').content.decode('utf-8')

    def run_page(self, body):
        return run_on_page(self.page, READ + body, [self.card])

    def test_an_empty_text_asks_for_one_and_takes_the_focus(self):
        self.assertEqual([LOCALIZED_UI['en']['text_empty'], True], self.run_page("""
            text.value = '  ';
            document.getElementById('inv-text-read').click();
            await settled();
            return [document.getElementById('inv-text-status').textContent, document.activeElement === text];
        """))

    def test_the_add_button_follows_what_was_recognised(self):
        self.assertEqual([True, False, True], self.run_page("""
            await read('Mist Hat', false);
            var unknown = !!add.disabled;
            await read('Mist Hat', true);
            var known = !!add.disabled;
            await read('Mist Hat', false);
            return [unknown, known, !!add.disabled];
        """))

    def test_the_add_button_stays_off_when_an_unknown_text_is_read_during_an_addition(self):
        self.assertEqual(True, self.run_page("""
            await read('Mist Hat', true);
            add.click();
            await read('Fog Hat', false);
            await settled();
            return !!add.disabled;
        """))

    def test_every_language_says_what_to_do(self):
        for language, words in LOCALIZED_UI.items():
            with self.subTest(language=language):
                self.assertTrue(words['text_empty'])
