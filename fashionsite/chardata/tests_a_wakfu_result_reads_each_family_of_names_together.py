# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)

import contextlib
import re
import sqlite3
from unittest import mock

from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_game_text as game_text
from chardata import wakfu_solution_page as page
from chardata.encoded_char_id import encode_char_id
from chardata.solution import set_minimal_solution
from chardata.wakfu_solution_for_tests import ResultPageCase, make_solution
from fashionistapulp import wakfu_sublimations
from fashionistapulp.structure import get_structure


def single_text(self, table, column, ident):
    rows = dict(self.conn.execute(
        'SELECT language, name FROM %s WHERE %s = ?' % (table, column), (ident,)))
    return rows.get(self.language) or rows.get(game_text.FALLBACK_LANGUAGE) or ''


def single_picture(self, family, ident, folder):
    row = self.conn.execute('SELECT picture FROM client_pictures WHERE family = ? AND id = ?',
                            (family, ident)).fetchone()
    return page.static('chardata/%s/wakfu/%s.webp' % (folder, row[0])) if row else None


class WakfuResultNamesTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        self.structure = get_structure('wakfu')
        abilities = sorted(self.structure.aptitude_abilities)[:10]
        passives = tuple(sorted(wakfu_sublimations.load().PASSIVES)[:3])
        self.stored = make_solution(
            self.char, aptitudes=dict.fromkeys(abilities, 2), passives=passives,
            left_out={'aptitudes': abilities[:2], 'spells': passives[:1]})
        set_minimal_solution(self.char, self.stored)

    def test_the_second_use_of_a_passive_reads_neither_name_nor_picture_again(self):
        with contextlib.closing(data.connect()) as conn:
            counted = mock.Mock(wraps=conn)
            result = page._Page(counted, self.structure, self.stored, 'fr')
            result.aptitudes()
            result.passives()
            result.lowered()
        calls = [call.args for call in counted.execute.call_args_list]
        for table in ('item_names', 'ability_names', 'ability_category_names',
                      'client_spell_texts'):
            self.assertEqual(1, sum(' FROM %s ' % table in sql for sql, *_ in calls), table)
        for family in ('ability', 'spell'):
            self.assertEqual(1, sum(' FROM client_pictures ' in sql and args[0][0] == family
                                    for sql, *args in calls), family)

    def test_an_empty_translation_and_a_missing_one_keep_their_distinct_meanings(self):
        with contextlib.closing(sqlite3.connect(':memory:')) as conn:
            conn.execute('CREATE TABLE item_names (item INTEGER, language TEXT, name TEXT)')
            conn.executemany('INSERT INTO item_names VALUES (?, ?, ?)', [
                (1, 'en', 'Boots'), (2, 'en', 'Helmet'), (2, 'fr', '')])
            single = game_text.TextSource(conn, 'fr')
            counted = mock.Mock(wraps=conn)
            grouped = game_text.TextSource(counted, 'fr')
            wanted = (1, 2, 3)
            grouped.prefetch_names('item', 'item_names', 'item', wanted)
            self.assertEqual([single.item_name(one) for one in wanted],
                             [grouped.item_name(one) for one in wanted])
            self.assertEqual(single.fallbacks, grouped.fallbacks)
            counted.execute.assert_called_once()

    def test_the_owner_and_shared_pages_show_the_same_text_and_pictures_as_single_reads(self):
        def shown(path):
            body = self.text(path).split('<div class="wakfu-stage">', 1)[1]
            body = body.split('class="brown-box wakfu-panel wakfu-tools"', 1)[0]
            body = body.split('class="brown-box wakfu-panel wakfu-comments"', 1)[0]
            return re.sub(r'<input\b(?=[^>]*name="csrfmiddlewaretoken")[^>]*>', '', body)

        self.char.link_shared = True
        self.char.save(update_fields=['link_shared'])
        for path in ('/fr' + self.path('solution'),
                     '/wakfu/s/Braise/%s/' % encode_char_id(self.char.id)):
            with self.subTest(path=path):
                with mock.patch.object(page._Page, 'text', single_text), \
                        mock.patch.object(page._Page, 'picture', single_picture), \
                        mock.patch.object(game_text.TextSource, 'prefetch_names'):
                    expected = shown(path)
                self.assertEqual(expected, shown(path))
            self.client.logout()
