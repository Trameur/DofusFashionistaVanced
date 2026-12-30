# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The result page refuses a lock and a forbid that cannot go together, and names both pieces."""
import html

from django.utils import translation

from chardata import wakfu_build_options as options
from chardata.solution import set_minimal_solution
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char, make_solution
from fashionistapulp.structure import get_structure

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')


class LockedPieceKeepsItsPairAllowedTests(ResultPageCase):

    def setUp(self):
        super().setUp()
        structure = get_structure('wakfu')
        self.piece = next(item for item in structure.get_available_items_list()
                          if getattr(item, 'worn_with', ()))
        self.pair = structure.get_item_by_id(self.piece.worn_with[0])
        self.char = make_char(self.owner, max(self.piece.level, self.pair.level))
        self.worn = {'FIRST_WEAPON': self.piece.id, 'LEFT_HAND': self.pair.id}
        set_minimal_solution(self.char, make_solution(self.char, item_per_slot=self.worn))
        self.said = str(options.WORN_WITH_TEXT) % {
            'piece': self.piece.name, 'other': self.pair.name}

    def forbid(self, item):
        return self.client.post(self.path('setitemforbidden'), {
            'forbidden': 'true', 'item_id': item.id}).url

    def lock(self, item, slot):
        return self.client.post(self.path('setitemlocked'), {
            'locked': 'true', 'item_id': item.id, 'slot': slot}).url

    def card(self, url, slot):
        page = html.unescape(self.text(url.split('#')[0]))
        return page[page.index('slot-%s' % slot):].split('</article>')[0]

    def test_forbidding_the_pair_of_a_locked_piece_changes_nothing_and_names_both(self):
        locks = (((self.piece.id, 'FIRST_WEAPON'),),
                 ((self.piece.id, 'FIRST_WEAPON'), (self.pair.id, 'LEFT_HAND')))
        for locked in locks:
            with self.subTest(locked=len(locked)):
                options.change(self.char, locked=locked, forbidden=())
                url = self.forbid(self.pair)
                self.assertTrue(url.endswith('#slot-LEFT_HAND'))
                self.assertEqual((), tuple(self.choices().forbidden))
                self.assertEqual(set(locked), set(self.choices().locked))
                self.assertIn(self.said, self.card(url, 'LEFT_HAND'))

    def test_locking_a_piece_whose_pair_is_forbidden_changes_nothing_and_names_both(self):
        options.change(self.char, forbidden=(self.pair.id,))
        url = self.lock(self.piece, 'FIRST_WEAPON')
        self.assertEqual((), tuple(self.choices().locked))
        self.assertEqual((self.pair.id,), tuple(self.choices().forbidden))
        self.assertIn(self.said, self.card(url, 'FIRST_WEAPON'))

    def test_the_pair_of_a_piece_left_unlocked_can_be_forbidden(self):
        self.assertIn('done=forbidden', self.forbid(self.pair))
        self.assertEqual((self.pair.id,), tuple(self.choices().forbidden))

    def test_another_piece_can_be_forbidden_beside_a_contradiction_already_held(self):
        options.change(self.char, locked=((self.piece.id, 'FIRST_WEAPON'),),
                       forbidden=(self.pair.id,))
        self.assertIn('done=forbidden', self.forbid(self.piece))
        self.assertIn(self.piece.id, self.choices().forbidden)

    def test_a_link_that_pairs_two_other_pieces_says_nothing(self):
        for piece, other in ((self.pair.id, self.piece.id), (self.piece.id, self.piece.id),
                             ('x', self.pair.id), (self.piece.id, '')):
            with self.subTest(piece=piece, other=other):
                url = '%s?done=worn_with&piece=%s&other=%s&slot=LEFT_HAND' % (
                    self.path('solution'), piece, other)
                self.assertNotIn('wakfu-slot-note', self.text(url))

    def test_the_sentence_is_written_in_every_language(self):
        said = set()
        for language in LANGUAGES:
            with translation.override(language):
                said.add(str(options.WORN_WITH_TEXT) % {'piece': 'A', 'other': 'B'})
        self.assertEqual(len(LANGUAGES), len(said))
