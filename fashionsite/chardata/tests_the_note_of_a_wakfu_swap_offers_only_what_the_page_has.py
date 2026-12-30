# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The note after a swap sends the player to the previous piece, not to an undo button."""
from django.utils import translation

from chardata.wakfu_solution_for_tests import ResultPageCase
from chardata.wakfu_solution_view import NOTES

UNDO = {'en': 'undo', 'fr': 'annule', 'es': 'deshaz', 'pt': 'desfa', 'de': 'rückgängig'}


class SwapNoteTests(ResultPageCase):

    def test_the_page_tells_to_put_the_previous_piece_back(self):
        page = self.text(self.path('solution') + '?done=changed&slot=HEAD')
        self.assertIn('Put the previous piece back', page)
        self.assertNotIn('undo', page[page.index('wakfu-slot-note'):].split('</p>')[0].lower())

    def test_a_piece_put_in_an_empty_slot_is_said_added(self):
        page = self.text(self.path('solution') + '?done=added&slot=HEAD')
        self.assertIn('Take it off and the set you had comes back', page)
        self.assertNotIn('Put the previous piece back', page)

    def test_no_language_speaks_of_an_undo(self):
        said = set()
        for language, word in UNDO.items():
            with self.subTest(language=language), translation.override(language):
                note = str(NOTES['changed'])
                said.add(note)
                self.assertNotIn(word, note.lower())
        self.assertEqual(len(UNDO), len(said))
