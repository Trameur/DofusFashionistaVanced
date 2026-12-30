# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Wakfu setup form names the forbidden piece that makes a lock impossible."""
import html
import re

from chardata import wakfu_build_options as options
from chardata.wakfu_form_for_tests import wakfu_form
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char
from fashionistapulp.structure import get_structure


class SetupNamesTheForbiddenPieceTests(ResultPageCase):

    def setUp(self):
        super().setUp()
        structure = get_structure('wakfu')
        self.items = structure.get_available_items_list()
        self.piece = next(item for item in self.items if getattr(item, 'worn_with', ()))
        self.pair = structure.get_item_by_id(self.piece.worn_with[0])
        self.level = max(self.piece.level, self.pair.level)
        self.char = make_char(self.owner, self.level)
        self.said = str(options.WORN_WITH_TEXT) % {
            'piece': self.piece.name, 'other': self.pair.name}

    def refused(self, path, **changes):
        response = self.client.post(path, wakfu_form(level=str(self.level), **changes))
        self.assertEqual(400, response.status_code)
        return html.unescape(response.content.decode('utf-8'))

    def test_the_refusal_names_the_lock_and_the_forbidden_piece(self):
        asked = {'locked': [str(self.piece.id)], 'forbidden': [str(self.pair.id)]}
        for path in (self.path('saveproject'), '/wakfu/createproject/'):
            with self.subTest(path=path):
                self.assertIn(self.said, self.refused(path, **asked))

    def test_a_piece_forbidden_since_the_page_was_opened_can_be_allowed_there(self):
        asked = self.client.get(self.path('project')).content.decode('utf-8')
        options.change(self.char, forbidden=(self.pair.id,))
        page = self.refused(self.path('saveproject'), baseline=self.baseline(asked),
                            locked=[str(self.piece.id)])
        self.assertIn(self.said, page)
        self.assertRegex(page, r'<input[^>]*name="?forbidden"?[^>]*value="?%d\b' % self.pair.id)

        saved = self.client.post(self.path('saveproject'), wakfu_form(
            level=str(self.level), baseline=self.baseline(page), locked=[str(self.piece.id)]))
        self.assertEqual(302, saved.status_code)
        self.char.refresh_from_db()
        held = options.read(self.char)
        self.assertEqual((), tuple(held.forbidden))
        self.assertEqual([self.piece.id], [ident for ident, _position in held.locked])

    def baseline(self, page):
        return html.unescape(re.search(r'name="?baseline"?[^>]*?value="([^"]*)"', page).group(1))

    def test_locks_refused_for_another_reason_get_no_such_sentence(self):
        other = next(item for item in self.items
                     if 'epic' in (item.flags or ()) and item.level <= self.level
                     and item.type not in (self.piece.type, self.pair.type))
        page = self.refused(self.path('saveproject'),
                            locked=[str(self.piece.id), str(other.id)])
        self.assertNotIn(self.said, page)
