# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The text our build page copies comes back without one of its own lines listed as unread."""

from django.test import RequestFactory
from django.utils import translation

from chardata.models import Char
from chardata.solution import get_solution
from chardata.solution_view import _build_share_text
from chardata.tests_a_share_text_carries_the_exos_both_ways import LANGUAGES, _RolledBuild
from chardata.text_build_import import read_items

SEARCHES = ({'facts': (True, 3)}, {'facts': (False, 60), 'time_limit': 12.5},
            {'facts': (False, 9), 'tolerance': 5}, {'facts': (None, None)})


class ACopiedBuildTextLeavesNoLineUnreadTests(_RolledBuild):

    def test_the_totals_the_proof_and_the_address_are_not_listed(self):
        char = Char.objects.get(id=self.char.id)
        for language in LANGUAGES:
            for search in SEARCHES:
                with self.subTest(language=language, search=search), translation.override(language):
                    text = _build_share_text(RequestFactory().get('/'), char, get_solution(char), **search)
                    read = read_items(text, self.version, language)
                    self.assertEqual((3, []), (len(read['item_ids']), read['ignored']))

    def test_a_line_added_by_the_player_still_is(self):
        text = self._share_text('en') + '\nQqqq Zzzz Wwww\nPA 11 / Zzzz 6'
        self.assertEqual(['Qqqq Zzzz Wwww', 'PA 11 / Zzzz 6'],
                         read_items(text, self.version, 'en')['ignored'])


class ARetroCopyLeavesNoLineUnreadTests(ACopiedBuildTextLeavesNoLineUnreadTests):

    version = 'retro'
    exos = {'ap_exo': 1, 'mp_exo': 0, 'range_exo': 2}


class ATouchCopyLeavesNoLineUnreadTests(ACopiedBuildTextLeavesNoLineUnreadTests):

    version = 'touch'
