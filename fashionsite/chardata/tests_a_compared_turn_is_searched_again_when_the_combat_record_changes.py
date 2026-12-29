# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The compare page's kept answers are filed under the combat record they were computed with."""
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase

from chardata.compare_fight_search import FightSearches


class CombatRecordKeyTests(SimpleTestCase):

    def _keys(self, record, revision=1):
        char = SimpleNamespace(char_class='Iop', level=200, options=b'', minimal_solution=b'', weapon_forge='')
        build = SimpleNamespace(id=1, char=char, solution=SimpleNamespace(get_stats_total=lambda: {'str': 100}))
        rules = record and SimpleNamespace(key=lambda: (record, revision))
        with mock.patch('chardata.compare_fight_search.load_rules', return_value=rules, create=True), \
                mock.patch('chardata.compare_fight_search.read_shared', return_value={}):
            return FightSearches([build], 'dofus3')._keys

    def test_every_row_changes_key_with_the_record(self):
        first, same, changed, bare = (self._keys(*given) for given in (('r', 1), ('r', 1), ('r', 2), (None,)))
        self.assertEqual(first, same)
        self.assertLessEqual({('turn', 1), ('defense', 1)}, set(first))
        for step in first:
            with self.subTest(step=step):
                self.assertEqual(3, len({first[step], changed[step], bare[step]}))
