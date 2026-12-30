# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A comment may hold the names the game gives its items, sets and monsters, and everyday words."""
import contextlib
import os
import shutil
import sqlite3
import tempfile
from unittest import mock

from django.test import SimpleTestCase

from chardata import moderation
from chardata.shared_build_comments_for_tests import SharedBuildCase

NAMES = {'item_names': ('Botte du Cul Terreux', 'Cape B.Rouge'), 'set_names': ('Set Vagabundo Azul',),
         'monster_names': ('O.M.Gromit',), 'item_recipe_ingredient_names': ()}


class ACommentMayNameWhatTheGameNames(SharedBuildCase):

    def setUp(self):
        super().setUp()
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        path = os.path.join(folder, 'items.db')
        with contextlib.closing(sqlite3.connect(path)) as db:
            for table, names in NAMES.items():
                db.execute('CREATE TABLE %s (name text, language text)' % table)
                db.executemany('INSERT INTO %s VALUES (?, \'fr\')' % table, [(name,) for name in names])
            db.commit()
        patched = mock.patch.object(moderation, 'get_items_db_path', return_value=path, create=True)
        self.asked = patched.start()
        self.addCleanup(patched.stop)

    def test_the_names_of_the_game_of_the_build_are_taken(self):
        for text in ('Prends la botte du cul terreux !', 'cape B.Rouge et set vagabundo azul',
                     "contre l'O.M.Gromit"):
            with self.subTest(text):
                self.assertEqual(200, self.comment(text).status_code)
        self.assertEqual({self.build.game_version}, {call.args[0] for call in self.asked.call_args_list})

    def test_the_same_words_outside_a_name_are_refused(self):
        for text in ('Botte du Cul Terreux de cul', 'vagabundo', 'O.M.Gromit sur example.com',
                     'example.com/O.M.Gromit'):
            with self.subTest(text):
                self.assertEqual(400, self.comment(text).status_code)

    def test_a_game_whose_data_cannot_be_read_keeps_the_plain_filter(self):
        self.asked.return_value = os.path.join(tempfile.gettempdir(), 'no', 'such.db')
        self.assertEqual(400, self.comment('O.M.Gromit').status_code)
        self.assertEqual(200, self.comment('a fine build').status_code)


class EverydayWordsAreTaken(SimpleTestCase):

    def test_words_that_only_look_like_an_insult_or_an_address(self):
        for text in ('Tu joues en retard', 'Daño en cono de 3 casillas', 'Super build.Merci pour tout'):
            with self.subTest(text):
                self.assertTrue(moderation.validate_comment(text)[0])

    def test_insults_and_addresses_stay_refused(self):
        for text in ('coño', 'con\u0303o', 'retarded', 'Example.Com', 'example.com', 'www.Example.Fr',
                     'https://Example.Page', 'Example.Page/x'):
            with self.subTest(text):
                self.assertFalse(moderation.validate_comment(text)[0])
