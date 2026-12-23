# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The German and Portuguese loading lines name mounts, monsters and pets as the item database does."""

import pathlib
import re
import sqlite3

from django.test import SimpleTestCase


def _lines(language):
    source = (pathlib.Path(__file__).parent / 'static' / 'chardata' / 'loading.js').read_text(encoding='utf-8')
    block = re.search(r'var cars%s = \[(.*?)\n\];' % language, source, re.S).group(1)
    return [line.strip() for line in block.strip().splitlines()]


def _name(query, *values):
    from fashionistapulp.fashionista_config import get_items_db_path
    uri = pathlib.Path(get_items_db_path('dofus3')).as_uri() + '?mode=ro'
    connection = sqlite3.connect(uri, uri=True)
    try:
        return connection.execute(query, values).fetchone()[0]
    finally:
        connection.close()


class TheLoadingLinesTests(SimpleTestCase):

    def test_the_mount_and_the_monster_have_their_name_of_the_language(self):
        for language in ('de', 'pt'):
            text = '\n'.join(_lines(language))
            mount = _name("SELECT n.name FROM item_names n JOIN items i ON i.id = n.item"
                          " WHERE i.name = 'Karmeleon' AND n.language = ?", language)
            monster = _name("SELECT name FROM monster_names WHERE monster_ankama_id = 423 AND language = ?",
                            language)
            for name in (mount, monster):
                with self.subTest(language=language, name=name):
                    self.assertIn(name, text)

    def test_no_name_of_another_language_is_left(self):
        for language, pattern in (
                ('pt', r'Gobball|Karmeleon|Kralove|kitsous|Ra Vits|dofuses|Mensageando|se se '),
                ('de', r'Zehentreter|Leopardo|Haustier|[Aa]ttribut|Das passende Schild')):
            for line in _lines(language):
                with self.subTest(language=language, line=line):
                    self.assertNotRegex(line, pattern)

    def test_both_lists_keep_every_line(self):
        self.assertEqual({len(_lines(language)) for language in ('en', 'de', 'pt')}, {117})
