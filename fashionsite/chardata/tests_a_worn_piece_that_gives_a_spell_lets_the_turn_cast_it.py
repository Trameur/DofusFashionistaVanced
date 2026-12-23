# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A spell an item or a number of pieces of a set gives is cast by the turn of the build wearing them, and named on their card with the client's own words."""
from types import SimpleNamespace
from unittest import mock

from django.core.cache import caches
from django.test import SimpleTestCase

from chardata import spells_view
from chardata.given_casts import given_spells, sources_left_out
from fashionistapulp import given_spells as stored
from fashionistapulp.passives import passives_in_lines
from fashionistapulp.structure import get_structure, set_current_game_version

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
# The Cursed Vampire set of the client, one spell for each number of pieces
CURSED_VAMPIRE = 466
STATS = dict.fromkeys(('str', 'int', 'cha', 'agi', 'pow', 'dam', 'cridam', 'heals', 'final', 'negfinal', 'perspedam',
                       'perweadam', 'permedam', 'perrandam', 'powweap', 'neutdam', 'earthdam', 'firedam', 'waterdam',
                       'airdam', 'pshdam', 'ch'), 0)
STATS.update({'hp': 500, 'ap': 6})


def _piece(item):
    return SimpleNamespace(id=item.id, name=item.name, localized_name=item.name, item_added=True)


class _Version(SimpleTestCase):
    version = 'dofus3'

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version(self.version)
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.structure = get_structure(self.version)
        self.table = stored.given_spell_table(self.version)
        self.sets = {item_set.ankama_id: item_set for item_set in self.structure.sets_dict.values()}
        self.items = {}
        for item in self.structure.items_dict.values():
            self.items.setdefault(item.ankama_id, item)

    def worn(self, set_id, pieces):
        """A solution wearing that many pieces of the set."""
        own = self.sets[set_id]
        items = [self.structure.get_item_by_id(item_id) for item_id in own.items[:pieces]]
        return SimpleNamespace(get_stats_total=lambda: dict(STATS), items={}, sets=[],
                               item_list=[_piece(item) for item in items])

    def turn(self, solution):
        char = SimpleNamespace(char_class='nobody', level=200, game_version=self.version)
        return spells_view._best_combo(char, solution, self.version, note_without_buffs=False)


class TheStoredTableTests(_Version):

    def test_every_source_is_an_item_or_a_set_of_the_site_and_every_spell_is_named_in_five_languages(self):
        self.assertIn(str(CURSED_VAMPIRE), self.table['sets'])
        self.assertTrue(self.table['items'])
        for item_id in self.table['items']:
            self.assertIn(int(item_id), self.items)
        for set_id, bonuses in self.table['sets'].items():
            self.assertIn(int(set_id), self.sets)
            self.assertLessEqual({int(pieces) for pieces in bonuses},
                                 set(range(1, len(self.sets[int(set_id)].items) + 1)))
        for key, entry in self.table['spells'].items():
            with self.subTest(spell=key):
                self.assertEqual(set(LANGUAGES), {language for language, name in entry['name'].items() if name})
        self.assertEqual(set(LANGUAGES), {language for language, label in self.table['label'].items() if label})

    def test_the_table_was_read_from_the_client_version_the_site_serves(self):
        from django.conf import settings
        self.assertEqual(settings.SITE_VERSIONS[self.version], self.table['client_version'])

    def test_the_cursed_vampire_set_gives_one_spell_for_each_number_of_its_pieces(self):
        bonuses = self.table['sets'][str(CURSED_VAMPIRE)]
        self.assertEqual({str(pieces) for pieces in range(1, 7)}, set(bonuses))
        self.assertEqual(6, len({key for keys in bonuses.values() for key in keys}))
        self.assertTrue(all(len(keys) == 1 for keys in bonuses.values()))


class TheCardTests(_Version):

    def test_each_set_bonus_names_its_spell_in_the_words_of_the_client(self):
        for set_id, bonuses in self.table['sets'].items():
            for pieces, keys in bonuses.items():
                lines = self.sets[int(set_id)].localized_extras[int(pieces)]
                for language in LANGUAGES:
                    with self.subTest(set=set_id, pieces=pieces, language=language):
                        found = [line for line in lines[language] if line.startswith(self.table['label'][language])]
                        self.assertEqual(1, len(found))
                        for key in keys:
                            self.assertIn(self.table['spells'][key]['name'][language], found[0])

    def test_each_item_that_gives_a_spell_names_it_once_in_the_words_of_the_client(self):
        for item_id, keys in self.table['items'].items():
            lines = self.items[int(item_id)].localized_extras
            for language in LANGUAGES:
                with self.subTest(item=item_id, language=language):
                    found = [line for line in lines[language] if line.startswith(self.table['label'][language])]
                    self.assertEqual(1, len(found))
                    for key in keys:
                        self.assertIn(self.table['spells'][key]['name'][language], found[0])

    def test_a_castable_spell_is_never_read_as_a_passive(self):
        given = {entry['spell_id'] for entry in self.table['spells'].values()}
        self.assertFalse(given & set(self.structure.passive_sources))
        for bonuses in list(self.table['sets'].values()) + [self.table['items']]:
            for keys in bonuses.values():
                lines = {language: [stored.card_line(self.table, keys, language)] for language in LANGUAGES}
                self.assertEqual({}, passives_in_lines(lines))


class TheTurnTests(_Version):

    def test_each_number_of_pieces_casts_its_own_spell_and_no_other(self):
        bonuses = self.table['sets'][str(CURSED_VAMPIRE)]
        counted = 0
        for pieces, keys in sorted(bonuses.items()):
            entry = self.table['spells'][keys[0]]
            spells = given_spells(self.worn(CURSED_VAMPIRE, int(pieces)), self.version)
            with self.subTest(pieces=pieces):
                if stored.can_be_counted(entry):
                    counted += 1
                    self.assertEqual([entry['spell_id']], [spell.spell_id for spell in spells])
                    self.assertEqual(entry['ap'], spells[0].casting['ap'][0])
                else:
                    self.assertEqual([], spells)
        self.assertGreaterEqual(counted, 4)

    def test_the_turn_of_one_piece_is_the_cast_of_its_spell_at_the_numbers_of_the_client(self):
        (key,) = self.table['sets'][str(CURSED_VAMPIRE)]['1']
        entry = self.table['spells'][key]
        (row,) = entry['rows']
        low, high = (int(part) for part in row['normal'].split('-'))
        critical_low, critical_high = (int(part) for part in row['critical'].split('-'))
        odds = entry['crit'] / 100.0
        expected = (low + high) / 2.0 * (1 - odds) + (critical_low + critical_high) / 2.0 * odds
        with mock.patch('chardata.spell_combo.combat_ap', return_value=entry['ap']):
            combo = self.turn(self.worn(CURSED_VAMPIRE, 1))
        self.assertEqual([entry['name']['en']], [cast['name'] for cast in combo['casts']])
        self.assertEqual(int(round(expected)), combo['total'])

    def test_a_build_wearing_nothing_of_it_casts_nothing(self):
        solution = SimpleNamespace(get_stats_total=lambda: dict(STATS), items={}, sets=[], item_list=[])
        self.assertEqual([], given_spells(solution, self.version))
        self.assertIsNone(self.turn(solution))

    def test_a_version_without_a_table_gives_no_spell(self):
        with mock.patch.dict(stored._CACHE, {self.version: None}):
            self.assertEqual([], given_spells(self.worn(CURSED_VAMPIRE, 1), self.version))
            self.assertEqual([], sources_left_out(self.worn(CURSED_VAMPIRE, 1), self.version, 'en'))

    def test_a_spell_with_rows_left_unread_is_not_cast_and_its_source_is_named(self):
        (key,) = self.table['sets'][str(CURSED_VAMPIRE)]['1']
        unread = dict(self.table, spells=dict(self.table['spells'],
                                              **{key: dict(self.table['spells'][key], unread=['792'])}))
        solution = self.worn(CURSED_VAMPIRE, 1)
        with mock.patch.dict(stored._CACHE, {self.version: unread}):
            self.assertEqual([], given_spells(solution, self.version))
            self.assertEqual([self.sets[CURSED_VAMPIRE].localized_names['fr']],
                             sources_left_out(solution, self.version, 'fr'))
            self.assertIn(self.sets[CURSED_VAMPIRE].localized_names['en'],
                          spells_view._item_effects_note([solution], self.version))
        self.assertEqual('', spells_view._item_effects_note([solution], self.version))


class TheBetaTableTests(TheStoredTableTests):
    version = 'beta'


class TheBetaCardTests(TheCardTests):
    version = 'beta'


class TheBetaTurnTests(TheTurnTests):
    version = 'beta'
