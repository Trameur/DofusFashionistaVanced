# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The defensive panel names, with the worn items it leaves out, the set or the item whose given spell is no hit: no turn of the page casts it."""
from types import SimpleNamespace
from unittest import mock

from django.core.cache import caches
from django.test import SimpleTestCase
from django.utils.translation import gettext, override

from chardata import defense_turn, spells_view
from chardata.tests_a_defensive_turn_counts_only_what_lands_on_the_caster import (CLASS, LEVEL, SHIELD, STATS,
                                                                                  _begun, _entry)
from fashionistapulp import given_spells as stored
from fashionistapulp.structure import get_structure, set_current_game_version

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
CURSED_VAMPIRE = 466
SENTENCE = 'Special effects of worn items are not counted here: %(items)s.'


class _Version(SimpleTestCase):
    version = 'dofus3'

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version(self.version)
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.structure = get_structure(self.version)
        self.table = stored.given_spell_table(self.version)
        self.set = next(item_set for item_set in self.structure.sets_dict.values()
                        if item_set.ankama_id == CURSED_VAMPIRE)

    def worn(self, pieces):
        items = [self.structure.get_item_by_id(item_id) for item_id in self.set.items[:pieces]]
        return SimpleNamespace(get_stats_total=lambda: dict(STATS, ap=12), items={}, input={}, sets=[], item_list=[
            SimpleNamespace(id=item.id, name=item.name, localized_name=item.name, item_added=True) for item in items])

    def panel(self, pieces):
        solution = self.worn(pieces)
        with mock.patch.object(defense_turn, 'defense_rows',
                               return_value={CLASS: _begun([_entry(1, [SHIELD], per_turn=1)])}):
            return spells_view._best_defense(SimpleNamespace(char_class=CLASS, level=LEVEL), solution, self.version)

    def not_cast(self):
        """The numbers of pieces whose spell is no hit the damage turn can cast."""
        bonuses = self.table['sets'][str(CURSED_VAMPIRE)]
        return {int(pieces) for pieces, keys in bonuses.items()
                if not all(stored.can_be_counted(self.table['spells'][key]) for key in keys)}


class TheDefensivePanelNamesThemTests(_Version):

    def test_the_set_gives_spells_of_both_kinds(self):
        self.assertTrue(self.not_cast())
        self.assertTrue(set(range(1, 7)) - self.not_cast())

    def test_the_set_is_named_exactly_when_the_spell_of_its_pieces_is_no_hit(self):
        for pieces in range(0, 7):
            with self.subTest(pieces=pieces), override('en'):
                note = self.panel(pieces)['item_effects_note']
                if pieces in self.not_cast():
                    self.assertEqual(gettext(SENTENCE) % {'items': self.set.localized_names['en']}, note)
                else:
                    self.assertEqual('', note)

    def test_the_sentence_and_the_set_read_in_five_languages(self):
        pieces = min(self.not_cast())
        seen = set()
        for language in LANGUAGES:
            with self.subTest(language=language), override(language):
                note = self.panel(pieces)['item_effects_note']
                self.assertEqual(gettext(SENTENCE) % {'items': self.set.localized_names[language]}, note)
                seen.add(note)
        self.assertEqual(len(LANGUAGES), len(seen))

    def test_the_compare_page_reads_the_same_sentence_for_its_sets_and_names_a_set_once(self):
        named = min(self.not_cast())
        cast = min(set(range(1, 7)) - self.not_cast())
        with override('en'):
            expected = gettext(SENTENCE) % {'items': self.set.localized_names['en']}
            self.assertEqual(expected, spells_view._protections_note([self.worn(named), self.worn(cast)], self.version))
            self.assertEqual(expected, spells_view._protections_note([self.worn(named), self.worn(named)], self.version))
            self.assertEqual('', spells_view._protections_note([self.worn(cast), self.worn(0)], self.version))

    def test_the_total_does_not_move(self):
        self.assertEqual(self.panel(0)['total'], self.panel(min(self.not_cast()))['total'])


class TheBetaDefensivePanelNamesThemTests(TheDefensivePanelNamesThemTests):
    version = 'beta'
