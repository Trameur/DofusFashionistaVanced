# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from django.test import TestCase

from chardata.models import Char
from chardata.solution_view import _page_solution


class UnreadableSavedSetTests(TestCase):

    def test_an_unreadable_set_counts_as_no_set(self):
        for blob in (b'not a pickle', b''):
            with self.subTest(blob=blob):
                char = Char.objects.create(name='Spare set', char_class='Iop', level=60,
                                           minimal_solution=blob, link_shared=False)
                self.assertEqual((None, None), _page_solution(char))
