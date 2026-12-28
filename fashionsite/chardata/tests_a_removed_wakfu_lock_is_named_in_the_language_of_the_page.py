# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A locked Wakfu item the game removed is named in the language of the page in the project settings."""

import contextlib

from bs4 import BeautifulSoup

from chardata import wakfu_build_options as options, wakfu_encyclopedia_data as data
from chardata.wakfu_solution_for_tests import ResultPageCase


class ARemovedLockIsNamedInTheLanguageOfThePageTests(ResultPageCase):

    def setUp(self):
        super().setUp()
        with contextlib.closing(data.connect()) as conn:
            self.item, *names = conn.execute(
                'SELECT i.id, e.name, f.name, s.name, p.name FROM items i'
                " JOIN item_names e ON e.item = i.id AND e.language = 'en'"
                " JOIN item_names f ON f.item = i.id AND f.language = 'fr'"
                " JOIN item_names s ON s.item = i.id AND s.language = 'es'"
                " JOIN item_names p ON p.item = i.id AND p.language = 'pt'"
                ' WHERE i.removed = 1 AND e.name NOT IN (f.name, s.name, p.name) ORDER BY i.id').fetchone()
        self.names = dict(zip(('en', 'fr', 'es', 'pt'), names))
        options.change(self.char, locked=((self.item, None),))

    def test_the_lock_takes_the_name_of_each_language(self):
        for language, name in self.names.items():
            with self.subTest(language=language):
                prefix = '' if language == 'en' else '/' + language
                form = BeautifulSoup(self.text(prefix + self.path('project')), 'html.parser')
                box = form.select_one('input[name=locked][value="%d"]' % self.item).parent
                box.small.extract()
                self.assertEqual(name, box.get_text(strip=True))
