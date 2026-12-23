# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The best-turn panel names the worn set whose special effect its total leaves out, as it names the Dofus that gives the same effect."""
from types import SimpleNamespace

from django.test import SimpleTestCase
from django.utils.translation import gettext

from chardata.spells_view import _ITEM_EFFECTS_NOTE, _ITEM_FINAL_DAMAGE_NOTE, _item_effects_note
from fashionistapulp.structure import get_structure, set_current_game_version

VERSION = 'dofus3'
# Deep Crimson, the passive of the Crimson Dofus and of its set
CRIMSON = 8395


def _piece(item_id, name='Piece'):
    return SimpleNamespace(id=item_id, name=name, localized_name=name, item_added=True)


def _set(set_id, pieces, name='The set'):
    return SimpleNamespace(id=set_id, number_of_items=pieces, name=name, localized_name=name)


def _note(pieces, sets=()):
    return _item_effects_note([SimpleNamespace(item_list=pieces, sets=list(sets))], VERSION)


def _named(names, note):
    return any(str(sentence) % {'items': ', '.join(names)} == note
               for sentence in (gettext(_ITEM_FINAL_DAMAGE_NOTE), gettext(_ITEM_EFFECTS_NOTE)))


class TheSetIsNamedTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version(VERSION)
        self.structure = get_structure(VERSION)
        self.given_by_sets = {spell_id: passive for spell_id, passive
                              in self.structure.passive_sources.items() if passive.sets}

    def _worn(self, passive, set_id, count):
        """That many pieces of the set, none of them giving the passive by itself."""
        items = [item_id for item_id in self.structure.sets_dict[set_id].items
                 if item_id not in passive.items]
        self.assertGreaterEqual(len(items), count)
        return [_piece(item_id) for item_id in items[:count]]

    def test_the_game_gives_some_passives_through_sets(self):
        self.assertIn(CRIMSON, self.given_by_sets)
        self.assertGreater(len(self.given_by_sets), 3)

    def test_a_set_is_named_exactly_when_the_item_giving_the_same_effect_is(self):
        named = 0
        for spell_id, passive in sorted(self.given_by_sets.items()):
            alone = _note([_piece(passive.items[0], 'The item')]) if passive.items else ''
            for set_id, fewest in passive.sets:
                note = _note(self._worn(passive, set_id, fewest), [_set(set_id, fewest)])
                with self.subTest(passive=spell_id, set=set_id):
                    if alone:
                        self.assertTrue(_named(['The set'], note), note)
                        self.assertEqual(alone.replace('The item', 'The set'), note)
                        named += 1
                    else:
                        self.assertEqual('', note)
        self.assertGreater(named, 0)

    def test_the_crimson_set_is_named_with_the_final_damage_sentence(self):
        passive = self.given_by_sets[CRIMSON]
        set_id, fewest = passive.sets[0]
        note = _note(self._worn(passive, set_id, fewest), [_set(set_id, fewest, 'Ashes')])
        self.assertEqual(str(gettext(_ITEM_FINAL_DAMAGE_NOTE)) % {'items': 'Ashes'}, note)

    def test_too_few_pieces_name_nothing(self):
        passive = self.given_by_sets[CRIMSON]
        set_id, fewest = passive.sets[0]
        self.assertGreater(fewest, 1)
        self.assertEqual('', _note(self._worn(passive, set_id, fewest - 1), [_set(set_id, fewest - 1)]))

    def test_the_item_worn_with_its_set_is_named_once_and_not_the_set(self):
        passive = self.given_by_sets[CRIMSON]
        set_id, fewest = passive.sets[0]
        pieces = self._worn(passive, set_id, fewest) + [_piece(passive.items[0], 'The item')]
        self.assertEqual(_note([_piece(passive.items[0], 'The item')]), _note(pieces, [_set(set_id, fewest)]))

    def test_a_set_and_another_item_are_both_named(self):
        passive = self.given_by_sets[CRIMSON]
        set_id, fewest = passive.sets[0]
        other = next(found for spell_id, found in sorted(self.structure.passive_sources.items())
                     if spell_id != CRIMSON and found.items and _note([_piece(found.items[0])]))
        pieces = [_piece(other.items[0], 'Other')] + self._worn(passive, set_id, fewest)
        self.assertTrue(_named(['Other', 'The set'], _note(pieces, [_set(set_id, fewest)])))

    def test_a_solution_without_sets_reads_as_before(self):
        passive = self.given_by_sets[CRIMSON]
        self.assertEqual(_note([_piece(passive.items[0])]),
                         _item_effects_note([SimpleNamespace(item_list=[_piece(passive.items[0])])], VERSION))
