# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A spell a worn piece gives may bear the name of a spell of the wearer's class: the turn keeps the two apart and shows each under the client's name."""
from types import SimpleNamespace
from unittest import mock

from django.core.cache import caches
from django.test import SimpleTestCase

from chardata import spells_view
from chardata.given_casts import given_spells
from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import castable_spells
from fashionistapulp import given_spells as stored
from fashionistapulp.structure import get_structure, set_current_game_version

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
STATS = dict.fromkeys(('str', 'int', 'cha', 'agi', 'pow', 'dam', 'cridam', 'heals', 'final', 'negfinal', 'perspedam',
                       'perweadam', 'permedam', 'perrandam', 'powweap', 'neutdam', 'earthdam', 'firedam', 'waterdam',
                       'airdam', 'pshdam', 'ch', 'range'), 0)
STATS.update({'hp': 3000, 'ap': 6, 'int': 300})


class _Version(SimpleTestCase):
    version = 'dofus3'

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version(self.version)
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.structure = get_structure(self.version)
        self.table = stored.given_spell_table(self.version)

    def homonyms(self):
        """[(class, set id, pieces, stored entry)] of the given spells named like a spell of a class."""
        found = []
        for char_class, spells in sorted(get_damage_spells_for_version(self.version).items()):
            names = {spell.name for spell in spells}
            for set_id, bonuses in sorted(self.table['sets'].items()):
                for pieces, keys in sorted(bonuses.items()):
                    for key in keys:
                        entry = self.table['spells'][key]
                        if entry['name']['en'] in names and stored.can_be_counted(entry):
                            found.append((char_class, int(set_id), int(pieces), entry))
        return found

    def worn(self, set_id, pieces):
        own = next(item_set for item_set in self.structure.sets_dict.values() if item_set.ankama_id == set_id)
        items = [self.structure.get_item_by_id(item_id) for item_id in own.items[:pieces]]
        return SimpleNamespace(get_stats_total=lambda: dict(STATS), items={}, sets=[], item_list=[
            SimpleNamespace(id=item.id, name=item.name, localized_name=item.name, item_added=True) for item in items])


class AGivenSpellNamedLikeAClassSpellTests(_Version):

    def test_the_game_has_such_a_pair(self):
        self.assertIn('Feca', {char_class for char_class, _set, _pieces, _entry in self.homonyms()})

    def test_the_turn_knows_each_cast_under_a_name_of_its_own(self):
        for char_class, set_id, pieces, entry in self.homonyms():
            castables = castable_spells(char_class, 200, self.version,
                                        given=given_spells(self.worn(set_id, pieces), self.version))
            names = [castable.name for castable in castables]
            with self.subTest(char_class=char_class, spell=entry['name']['en']):
                self.assertEqual(len(names), len(set(names)))
                self.assertEqual(1, sum(castable.spell_id == entry['spell_id'] for castable in castables))
                self.assertIn(entry['name']['en'], names)

    def test_the_given_spell_is_shown_under_the_name_the_client_gives_it(self):
        for entry in self.table['spells'].values():
            for language in LANGUAGES:
                with self.subTest(spell=entry['spell_id'], language=language):
                    for name in (entry['name']['en'], '%s (%d)' % (entry['name']['en'], entry['spell_id'])):
                        self.assertEqual(entry['name'][language], spells_view._localized_spell_name(
                            name, language, self.version, entry['spell_id']))

    def test_the_class_keeps_its_own_turn_and_the_panel_its_names(self):
        for char_class, set_id, pieces, entry in self.homonyms():
            char = SimpleNamespace(char_class=char_class, level=200, game_version=self.version)
            with mock.patch('chardata.spell_combo.combat_ap', return_value=11):
                bare = spells_view._best_combo(char, self.worn(set_id, 0), self.version, note_without_buffs=False)
                worn = spells_view._best_combo(char, self.worn(set_id, pieces), self.version,
                                               note_without_buffs=False)
            with self.subTest(char_class=char_class):
                self.assertGreaterEqual(worn['total'], bare['total'])
                for cast in worn['casts']:
                    self.assertNotIn('(%d)' % entry['spell_id'], cast['name'])


class TheBetaGivenSpellNamedLikeAClassSpellTests(AGivenSpellNamedLikeAClassSpellTests):
    version = 'beta'
