# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A spell the game holds back at the start of a fight is kept in the best turn, whose first cast of it says from which turn it can be made."""
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.utils import translation

from chardata import spells_view
from chardata.spell_combo import _search_best_turn, castable_spells
from chardata.spell_reference import get_spell_reference
from chardata.tests import itemscraper_module
from chardata.tests_a_turn_spends_the_ap_its_casts_surely_give import STATS

PRECIPITATION = {'dofus3': 13114, 'beta': 13114, 'dofus2': 13114, 'touch': 8289, 'touchbeta': 8289}
LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')


class TheNoteOfACastTests(SimpleTestCase):

    def test_a_spell_held_back_one_turn_says_turn_two_in_each_language(self):
        notes = set()
        for language in LANGUAGES:
            with translation.override(language):
                notes.add(spells_view._with_first_turn_note('', SimpleNamespace(first_turn=2), 0))
        self.assertEqual(len(LANGUAGES), len(notes))
        for note in notes:
            self.assertRegex(note, r'\b2\b')

    def test_it_follows_the_note_the_cast_already_has(self):
        with translation.override('en'):
            self.assertEqual('gives AP; can only be cast from turn 3 of the fight on',
                             spells_view._with_first_turn_note('gives AP', SimpleNamespace(first_turn=3), 0))

    def test_a_second_cast_and_a_spell_open_at_once_say_nothing(self):
        self.assertEqual('kept', spells_view._with_first_turn_note('kept', SimpleNamespace(first_turn=2), 1))
        self.assertEqual('kept', spells_view._with_first_turn_note('kept', SimpleNamespace(), 0))


class TheWaitComesFromTheGameFilesTests(SimpleTestCase):

    def test_the_turn_of_each_castable_is_one_past_the_wait_of_its_rank(self):
        for version, spell_id in PRECIPITATION.items():
            entry = next(entry for entry in get_spell_reference(version)['Iop'] if entry['id'] == spell_id)
            castable = next(spell for spell in castable_spells('Iop', 200, version) if spell.spell_id == spell_id)
            with self.subTest(version=version):
                self.assertEqual({1}, set(entry['initial_cooldown']))
                self.assertEqual(2, castable.first_turn)

    def test_the_reader_keeps_the_wait_of_each_rank_and_drops_it_when_no_rank_has_one(self):
        reader = itemscraper_module('store_spell_reference')
        self.assertEqual([2, 1, 0], reader._rank_values(
            [{'initialCooldown': wait} for wait in (2, 1, 0)], 'initialCooldown'))
        self.assertIsNone(reader._rank_values([{'initialCooldown': 0}], 'initialCooldown'))
        self.assertIn('initial_cooldown', reader.CAST_NUMBERS)

    def test_the_turn_keeps_a_spell_held_back(self):
        spells = castable_spells('Iop', 200, 'dofus3')
        _total, order = _search_best_turn(dict(STATS), spells, 8, game_version='dofus3', caster_level=200)
        held = {spell.name for spell in spells if getattr(spell, 'first_turn', None)}
        self.assertTrue(held & {name for name, _damage in order})


class ThePanelTests(SimpleTestCase):

    def test_only_the_first_cast_of_a_spell_held_back_says_it(self):
        held, free = [spell for spell in castable_spells('Iop', 200, 'dofus3')
                      if spell.alternatives and not getattr(spell, 'ap_steps', None) and spell.limit == 2][:2]
        held.first_turn = 4
        char = mock.Mock(char_class='Iop', level=200)
        solution = mock.Mock(item_list=[])
        solution.get_stats_total.return_value = dict(STATS, ap=12, mp=6)
        with mock.patch('chardata.spell_combo.castable_spells', return_value=[held, free]), \
                mock.patch.object(spells_view, 'worn_spell_modifiers', return_value={}), \
                mock.patch.object(spells_view, '_weapon_castable', return_value=None), translation.override('fr'):
            casts = spells_view._best_combo(char, solution, 'dofus3', note_without_buffs=False)['casts']
        told = [cast['note'] for cast in casts if 'tour 4' in cast['note']]
        self.assertEqual(["ne peut être lancé qu'à partir du tour 4 du combat"], told)
        self.assertGreater(len({cast['name'] for cast in casts}), 1)
        self.assertGreater(len(casts), 2)
