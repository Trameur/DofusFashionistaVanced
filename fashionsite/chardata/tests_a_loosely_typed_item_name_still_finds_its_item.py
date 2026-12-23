# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A pasted name with its words reordered, a letter off, a type word or a set name still reads."""

from django.test import SimpleTestCase

from chardata.text_build_import import read_items


def _structure(version):
    from fashionistapulp.structure import get_structure, set_current_game_version
    set_current_game_version(version)
    return get_structure(version)


class _Read:
    def __init__(self, item_id):
        self.id = item_id


def _item(version, english_name):
    """The piece the exact English name reads as."""
    read = read_items(english_name, version, 'en')
    assert not read['matched'][0]['approximate'], english_name
    return _Read(read['item_ids'][0])


class TheWordsOfANameReadInAnyOrderTests(SimpleTestCase):

    def test_a_french_name_in_english_word_order_is_read(self):
        boots = _item('dofus3', 'Tritun Boots')
        read = read_items('Trithon Bottes', 'dofus3', 'en')
        self.assertEqual([boots.id], read['item_ids'])
        self.assertTrue(read['matched'][0]['approximate'])

    def test_the_type_word_may_come_in_another_language(self):
        boots = _item('dofus3', 'Tritun Boots')
        self.assertEqual([boots.id],
                         read_items('Trithon Boots', 'dofus3', 'en')['item_ids'])

    def test_a_dropped_letter_and_a_possessive_are_read(self):
        cape = _item('dofus3', 'Bearendizer Cape')
        self.assertEqual([cape.id],
                         read_items("Glourdrak's Cape", 'dofus3', 'en')['item_ids'])

    def test_two_letters_swapped_in_several_words_are_read(self):
        for typed, name in (('Aumlette du Bouftuo', 'Amulette du Bouftou'),
                            ('Ceinutre Roylae du Bouftou', 'Ceinture Royale du Bouftou')):
            with self.subTest(typed=typed):
                piece, = read_items(typed, 'dofus3', 'fr')['matched']
                self.assertEqual((name, True), (piece['name'], piece['approximate']))

    def test_a_short_linking_word_may_be_added(self):
        dofus = _item('dofus3', 'Turquoise Dofus')
        self.assertEqual([dofus.id],
                         read_items('Dofus of Turquoise', 'dofus3', 'en')['item_ids'])

    def test_a_spanish_diminutive_of_the_type_word_is_read(self):
        wand = _item('touch', "Elya Wood's Wand")
        self.assertEqual([wand.id],
                         read_items('Vara Elya Wood', 'touch', 'es')['item_ids'])

    def test_a_one_word_name_next_to_short_words_is_read(self):
        gelano = _item('dofus3', 'Gelano')
        self.assertEqual([gelano.id],
                         read_items('gelano pa/pm', 'dofus3', 'fr')['item_ids'])


class ALineThatNamesNoItemStaysUnreadTests(SimpleTestCase):

    def test_a_character_name_is_not_read_as_an_item(self):
        for version in ('touch', 'dofus3', 'retro'):
            with self.subTest(version=version):
                read = read_items('Xaaro-Bliiing', version, 'fr')
                self.assertEqual([], read['item_ids'])

    def test_a_stat_label_of_a_build_page_is_not_read_as_an_item(self):
        for line in ('Pa Terre', 'Da Terre', 'Re Feu', '% Wind Resistance',
                     'Count of Gear', 'Shared gear', '3 hours ago - 2 views'):
            with self.subTest(line=line):
                self.assertEqual([], read_items(line, 'dofus3', 'en')['item_ids'])

    def test_a_short_word_cannot_stand_for_a_long_one(self):
        self.assertEqual([], read_items('gelano ankar', 'dofus3', 'fr')['item_ids'])


class ASetNamedExactlyBringsItsItemsTests(SimpleTestCase):

    def _set(self):
        structure = _structure('dofus3')
        board = structure.get_item_by_id(_item('dofus3', 'Khardboard Gelano').id)
        return structure, structure.get_set_by_id(board.set)

    def test_the_set_name_in_any_language_brings_every_item_of_the_set(self):
        structure, item_set = self._set()
        for language in ('en', 'fr', 'es', 'pt', 'de'):
            with self.subTest(language=language):
                read = read_items(item_set.localized_names[language], 'dofus3', language)
                self.assertEqual(sorted(item_set.items), sorted(read['item_ids']))
                self.assertFalse(any(m['approximate'] for m in read['matched']))

    def test_a_set_in_a_comma_list_comes_with_the_other_names(self):
        _structure_, item_set = self._set()
        gelano = _item('dofus3', 'Gelano')
        read = read_items('%s, gelano pa/pm' % item_set.localized_names['es'],
                          'dofus3', 'es')
        self.assertEqual(sorted(item_set.items + [gelano.id]), sorted(read['item_ids']))

    def test_a_set_name_with_a_letter_off_brings_nothing_in(self):
        _structure_, item_set = self._set()
        name = item_set.localized_names['fr'][:-1]
        self.assertEqual([], read_items(name, 'dofus3', 'fr')['item_ids'])


class TwoNamesWithoutACommaAreTwoItemsTests(SimpleTestCase):

    def test_two_names_on_one_line_are_both_read(self):
        gelano = _item('dofus3', 'Gelano')
        pet = _item('dofus3', 'Snailmate')
        read = read_items('Gelano Snailmate', 'dofus3', 'en')
        self.assertEqual([gelano.id, pet.id], read['item_ids'])
