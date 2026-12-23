# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A cast whose counted figure needs something true in the fight, a target in the Bellaura, a portal or a consumed Telefrag, says so in the best turn."""
from unittest import mock

from django.test import SimpleTestCase
from django.utils import translation

from chardata import spells_view
from chardata.spell_combo import castable_spells
from chardata.spell_reference import get_spell_reference
from chardata.tests_a_turn_spends_the_ap_its_casts_surely_give import STATS

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')

IN_THE_BELLAURA = 'compté avec la cible dans la Bellaura'
THROUGH_A_PORTAL = 'compté comme projeté dans un portail'
NEXT_THROUGH_A_PORTAL = 'compté avec les lancers qui suivent projetés dans un portail'
TELEFRAG_CONSUMED = "ne peut être lancé qu'une fois un Téléfrag consommé"

# (class, spell, versions whose turn counts it, the game's own words, the note in French)
COUNTED = (
    ('Xelor', 13300, ('dofus3', 'beta', 'dofus2'), 'Nécessite de consommer au moins un Téléfrag', TELEFRAG_CONSUMED),
    ('Bellaphone', 33211, ('dofus3', 'beta'), "à la fois dans la zone d'effet et dans la Bellaura", IN_THE_BELLAURA),
    ('Bellaphone', 33215, ('dofus3', 'beta'), 'si la cible est dans la Bellaura', IN_THE_BELLAURA),
    ('Bellaphone', 33218, ('dofus3', 'beta'), 'pour chaque entité dans la Bellaura', IN_THE_BELLAURA),
    ('Eliotrope', 14574, ('dofus3', 'beta'), "lorsqu'il projette un sort dans un portail", NEXT_THROUGH_A_PORTAL),
    ('Eliotrope', 14604, ('dofus3', 'beta'), "lorsqu'il projette un sort dans un portail", NEXT_THROUGH_A_PORTAL),
    ('Eliotrope', 14617, ('dofus3', 'beta'), 'plus important si le sort est projeté dans un portail', THROUGH_A_PORTAL),
    ('Eliotrope', 14591, ('dofus2',), 'plus importante si le sort est projeté dans un portail', THROUGH_A_PORTAL),
)


def castable_of(char_class, spell_id, version):
    return next(spell for spell in castable_spells(char_class, 200, version) if spell.spell_id == spell_id)


class TheConditionIsTheGamesTests(SimpleTestCase):

    def test_the_game_states_the_condition_of_each_spell_in_each_version_that_counts_it(self):
        for char_class, spell_id, versions, words, _note in COUNTED:
            for version in versions:
                entry = next(entry for entry in get_spell_reference(version)[char_class] if entry['id'] == spell_id)
                with self.subTest(version=version, spell=spell_id):
                    self.assertIn(words, entry['description']['fr'])


class TheTurnTests(SimpleTestCase):

    def _casts(self, char_class, order, version, language='fr'):
        spells = castable_spells(char_class, 200, version)
        char = mock.Mock(char_class=char_class, level=200)
        solution = mock.Mock(item_list=[])
        solution.get_stats_total.return_value = dict(STATS, ap=12, mp=6)
        with mock.patch('chardata.spell_combo.castable_spells', return_value=spells), \
                mock.patch('chardata.spell_combo.best_turn',
                           return_value=(100.0, [(name, 50.0) for name in order])), \
                mock.patch.object(spells_view, 'worn_spell_modifiers', return_value={}), \
                mock.patch.object(spells_view, '_weapon_castable', return_value=None), \
                translation.override(language):
            return spells_view._best_combo(char, solution, version, note_without_buffs=False)['casts']

    def _plain(self, char_class, version):
        listed = {spell_id for _class, spell_id, _versions, _words, _note in COUNTED}
        return next(spell for spell in castable_spells(char_class, 200, version)
                    if spell.alternatives and not spell.buffs and spell.spell_id not in listed)

    def test_each_cast_says_what_its_figure_needs(self):
        for char_class, spell_id, versions, _words, note in COUNTED:
            for version in versions:
                spell = castable_of(char_class, spell_id, version)
                plain = self._plain(char_class, version)
                first, last = self._casts(char_class, [spell.name, plain.name], version)
                with self.subTest(version=version, spell=spell.name):
                    self.assertIn(note, first['note'])
                    self.assertNotIn(note, last['note'])

    def test_a_boost_on_the_last_cast_says_nothing_and_a_hit_does(self):
        for spell_id, told in ((33211, True), (33215, False), (33218, False)):
            spell = castable_of('Bellaphone', spell_id, 'dofus3')
            plain = self._plain('Bellaphone', 'dofus3')
            _first, last = self._casts('Bellaphone', [plain.name, spell.name], 'dofus3')
            with self.subTest(spell=spell.name):
                self.assertEqual(told, IN_THE_BELLAURA in last['note'])

    def test_every_language_has_its_own_words(self):
        for char_class, spell_id in (('Xelor', 13300), ('Bellaphone', 33211), ('Eliotrope', 14574), ('Eliotrope', 14617)):
            spell = castable_of(char_class, spell_id, 'dofus3')
            plain = self._plain(char_class, 'dofus3')
            notes = {self._casts(char_class, [spell.name, plain.name], 'dofus3', language)[0]['note']
                     for language in LANGUAGES}
            with self.subTest(spell=spell.name):
                self.assertEqual(len(LANGUAGES), len(notes))
