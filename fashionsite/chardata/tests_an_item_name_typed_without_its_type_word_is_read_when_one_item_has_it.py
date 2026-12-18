# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A pasted name missing its type word reads as the one item that carries the rest, or stays unread."""

from django.test import SimpleTestCase

from chardata.text_build_import import read_items
from chardata.text_build_loose_names import Noms

TYPE_WORDS = {'bouclier': {'Shield'}, 'anneau': {'Ring'}, 'cape': {'Cloak'},
              'ring': {'Ring'}, 'amulette': {'Amulet'}}


def _noms(*entrees, **autres):
    return Noms([(i, type_name, noms) for i, (type_name, *noms) in enumerate(entrees, 1)],
                TYPE_WORDS, **autres)


class ANameWithoutItsTypeWordIsReadTests(SimpleTestCase):

    def test_the_one_shield_of_that_name_is_read_as_approximate(self):
        for version in ('touch', 'touchbeta'):
            with self.subTest(version=version):
                shield = read_items('Bouclier Kokopepit', version, 'fr')
                self.assertFalse(shield['matched'][0]['approximate'])
                read = read_items('Kokopepit', version, 'fr')
                self.assertEqual(shield['item_ids'], read['item_ids'])
                self.assertTrue(read['matched'][0]['approximate'])
                self.assertEqual([], read['ignored'])

    def test_it_is_read_with_a_level_and_in_a_comma_list(self):
        shield = read_items('Bouclier Kokopepit', 'touch', 'fr')['item_ids']
        self.assertEqual(shield, read_items('Kokopepit (niv. 200)', 'touch', 'fr')['item_ids'])
        self.assertEqual(shield, read_items('Kokopepit, Qqqq Zzzz', 'touch', 'fr')['item_ids'])

    def test_the_linking_word_after_the_type_may_go_with_it(self):
        noms = _noms(('Ring', 'Anneau du Zorglub', 'Ring of the Zorglub'))
        for line in ('Zorglub', 'du Zorglub', 'of the Zorglub'):
            with self.subTest(line=line):
                self.assertEqual((1, True), noms.sans_type(line))


class ANameThatCouldBeSeveralItemsStaysUnreadTests(SimpleTestCase):

    def _read(self, noms, line):
        return noms.sans_type(line)[0]

    def test_two_types_sharing_the_rest_of_the_name_are_not_guessed(self):
        noms = _noms(('Ring', 'Anneau Zorglub'), ('Cloak', 'Cape Zorglub'))
        self.assertIsNone(self._read(noms, 'Zorglub'))

    def test_an_item_without_a_type_word_in_its_name_counts_as_another(self):
        noms = _noms(('Ring', 'Anneau Zorglub'), ('Hat', 'Casque du Zorglub'))
        self.assertIsNone(self._read(noms, 'Zorglub'))

    def test_another_language_sharing_the_word_counts_as_another(self):
        noms = _noms(('Ring', 'Anneau Zorglub', 'Glorb Ring'),
                     ('Shield', 'Bouclier Plik', 'Zorglub Plok'))
        self.assertIsNone(self._read(noms, 'Zorglub'))

    def test_a_word_that_is_only_part_of_the_rest_is_not_enough(self):
        noms = _noms(('Ring', 'Anneau Zorglub Ancien'))
        self.assertIsNone(self._read(noms, 'Zorglub'))
        self.assertIsNone(self._read(noms, 'Ancien'))
        self.assertEqual((1, True), noms.sans_type('Zorglub Ancien'))

    def test_a_type_word_alone_or_a_short_word_names_nothing(self):
        noms = _noms(('Ring', 'Anneau Cape'), ('Amulet', 'Amulette Pa'))
        for line in ('Cape', 'Anneau', 'Pa', '', '200'):
            with self.subTest(line=line):
                self.assertIsNone(self._read(noms, line))

    def test_a_word_of_another_type_is_not_dropped(self):
        noms = _noms(('Ring', 'Cape Zorglub'))
        self.assertIsNone(self._read(noms, 'Zorglub'))

    def test_the_bare_name_of_a_set_is_not_one_of_its_pieces(self):
        ring = ('Ring', 'Anneau Zorglub')
        self.assertEqual(1, self._read(_noms(ring), 'Zorglub'))
        self.assertIsNone(self._read(_noms(ring, panoplies=['Panoplie du Zorglub']), 'Zorglub'))

    def test_an_ordinary_word_alone_names_nothing_and_next_to_a_rare_one_does(self):
        noms = _noms(('Ring', 'Anneau de Valeur'), ('Cloak', 'Cape Zorglub Valeur'),
                     ordinaires={'valeur'})
        self.assertIsNone(self._read(noms, 'Valeur'))
        self.assertEqual(2, self._read(noms, 'Zorglub Valeur'))

    def test_a_name_several_items_share_is_not_settled_by_a_near_spelling(self):
        for line in ('Piou Bleu', 'Dark Miner', 'Bouftou Céleste'):
            with self.subTest(line=line):
                read = read_items(line, 'touch', 'fr')
                self.assertEqual([], read['item_ids'])
                self.assertEqual([line], read['ignored'])


class AWordOfTheGameOrOfTheSiteIsNotAnItemTests(SimpleTestCase):

    def test_a_spell_a_class_a_set_and_plain_words_stay_unread(self):
        for word, item in (('Poursuite', 'Bottes de Poursuite'),
                           ('Flèche Grappin', None),
                           ('Ouginak', 'Cape Ouginak'),
                           ('Huit Yeux', 'Amulette des Huit Yeux'),
                           ('Taille', 'Ceinture de taille'),
                           ('Valeur', "L'Anneau de Valeur"),
                           ('Sécurité', 'Ceinture de Sécurité')):
            with self.subTest(word=word):
                if item:
                    self.assertEqual(1, len(read_items(item, 'touch', 'fr')['item_ids']))
                self.assertEqual([], read_items(word, 'touch', 'fr')['item_ids'])

    def test_a_dofus_called_by_its_own_name_is_read(self):
        for version in ('touch', 'retro'):
            with self.subTest(version=version):
                dofus = read_items('Dofus Vulbis', version, 'fr')['item_ids']
                self.assertEqual(1, len(dofus))
                self.assertEqual(dofus, read_items('Vulbis', version, 'fr')['item_ids'])
