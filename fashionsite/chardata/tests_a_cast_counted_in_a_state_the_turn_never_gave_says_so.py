# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Touch cast counted under the Psychopath mask names the mask and no other cast does."""
from types import SimpleNamespace

from django.test import SimpleTestCase
from django.utils import translation

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import castable_spells

VERSIONS = ('touch', 'touchbeta')
PSYCHOPATH, MASK = 99, 6117
CARNAVALO, FURIA, CAPER, PICADA, BOLICHE = 6095, 6115, 6105, 6127, 6097
NAMES = {'fr': 'Masque du Psychopathe', 'en': 'Psychopath Mask', 'es': 'Máscara Sáikopat',
         'pt': 'Máscara do Psicopata'}
STATS = {'str': 600, 'int': 80, 'cha': 80, 'agi': 80, 'pow': 100, 'dam': 40, 'cridam': 20, 'heals': 0,
         'perspedam': 0, 'perweadam': 0, 'neutdam': 0, 'earthdam': 40, 'firedam': 0, 'waterdam': 0,
         'airdam': 0, 'ch': 20, 'pshdam': 0, 'hp': 3000, 'ap': 12}


class TheReaderTests(SimpleTestCase):

    def test_only_the_rows_that_read_otherwise_out_of_the_state_are_listed(self):
        from chardata.tests import itemscraper_module
        reader = itemscraper_module('get_spells_touch')

        def row(effect, mask, low, **over):
            return dict({'effectId': effect, 'diceNum': low, 'diceSide': 0, 'targetMask': mask,
                         'triggers': 'I', 'rawZone': 'P', 'duration': 2}, **over)

        books = {1: [row(950, 'C', 0, value=5, duration=-1)],
                 2: [row(97, 'A', 10), row(112, 'C,*E5', 40)],
                 3: [row(97, 'A,*e5', 10), row(97, 'A,*E5', 20)],
                 4: [row(97, 'A', 10)]}
        levels = {str(sid): {'effects': rows, 'criticalEffect': []} for sid, rows in books.items()}
        spells = {str(sid): {'id': sid, 'nameId': 'S%d' % sid, 'spellLevels': [sid]} for sid in books}
        breed = next(iter(reader.CLASS_ID_TO_NAME))
        built = reader.build({str(breed): {'breedSpellsId': list(books)}}, spells, levels)
        self.assertEqual(
            {2: {5: {'spell_id': 1, 'rows': [1], 'from_level': 1}},
             3: {5: {'spell_id': 1, 'rows': [0], 'from_level': 1}}, 4: None},
            {entry['id']: entry.get('assumed_states')
             for entry in built[reader.CLASS_ID_TO_NAME[breed]]})


class TheTouchTablesTests(SimpleTestCase):

    def test_the_tables_name_the_spells_counted_under_the_mask(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertEqual(
                    {CARNAVALO: {PSYCHOPATH: {'spell_id': MASK, 'rows': [0, 1, 2, 3], 'from_level': 85}},
                     FURIA: {PSYCHOPATH: {'spell_id': MASK, 'rows': [1], 'from_level': 85}},
                     CAPER: {PSYCHOPATH: {'spell_id': MASK, 'rows': [1], 'from_level': 85}},
                     BOLICHE: {PSYCHOPATH: {'spell_id': MASK, 'rows': [1], 'from_level': 85}}},
                    {spell.spell_id: spell.assumed_states
                     for spells in get_damage_spells_for_version(version).values()
                     for spell in spells if spell.assumed_states})


class ThePanelTests(SimpleTestCase):

    def setUp(self):
        from fashionistapulp.structure import set_current_game_version
        self.addCleanup(set_current_game_version, 'dofus3')

    def _notes(self, version, *order, language='en'):
        """The note of each cast of the turn made of these spells, in order."""
        from unittest import mock
        from chardata import spells_view
        from fashionistapulp.structure import set_current_game_version
        set_current_game_version(version)
        spells = castable_spells('Masqueraider', 200, version)
        by_id = {spell.spell_id: spell for spell in spells}
        turn = [(by_id[spell_id].name, 100.0) for spell_id in order]
        char = SimpleNamespace(char_class='Masqueraider', level=200, game_version=version)
        solution = SimpleNamespace(get_stats_total=lambda: dict(STATS), items={}, item_list=[])
        with translation.override(language), \
                mock.patch('chardata.spell_combo.best_turn', return_value=(100.0 * len(turn), turn)):
            shown = spells_view._best_combo(char, solution, version, note_without_buffs=False)
        return [cast['note'] for cast in shown['casts']]

    def test_the_cast_names_the_mask_in_the_players_language(self):
        for version in VERSIONS:
            for language, name in NAMES.items():
                with self.subTest(version=version, language=language):
                    plain, masked = self._notes(version, PICADA, CARNAVALO, language=language)
                    self.assertEqual('', plain)
                    self.assertIn(name, masked)

    def test_the_turn_never_casts_the_mask_itself(self):
        for version in VERSIONS:
            for level in (85, 135, 200):
                with self.subTest(version=version, level=level):
                    self.assertNotIn(MASK, {spell.spell_id for spell in castable_spells(
                        'Masqueraider', level, version)})

    def test_a_buff_under_the_mask_is_relied_on_only_by_a_later_cast(self):
        for version in VERSIONS:
            for spell_id in (FURIA, CAPER):
                with self.subTest(version=version, spell=spell_id):
                    first, last = self._notes(version, spell_id, spell_id)
                    self.assertIn('counted with Psychopath Mask already cast', first)
                    self.assertEqual('', last)
