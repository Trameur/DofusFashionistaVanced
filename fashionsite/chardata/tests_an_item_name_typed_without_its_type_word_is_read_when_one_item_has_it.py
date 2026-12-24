# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A pasted name missing its type word reads as the one item that carries the rest, or stays unread."""

from django.test import SimpleTestCase

from chardata.text_build_import import read_items
from chardata.text_build_loose_names import MIN_NOMS_D_UN_TYPE, Noms

TYPE_WORDS = {'bouclier': {'Shield'}, 'anneau': {'Ring'}, 'cape': {'Cloak'},
              'ring': {'Ring'}, 'amulette': {'Amulet'}, 'dofus': {'Dofus'}}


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


class ADofusCalledByTheRestOfItsNameIsReadTests(SimpleTestCase):

    def _dofus(self, line, version, language, full_name):
        with self.subTest(line=line, version=version, language=language):
            expected = read_items(full_name, version, language)
            self.assertEqual(1, len(expected['item_ids']))
            self.assertEqual('Dofus', expected['matched'][0]['type_name'])
            read = read_items(line, version, language)
            self.assertEqual(expected['item_ids'], read['item_ids'])
            self.assertTrue(read['matched'][0]['approximate'])
            self.assertEqual([], read['ignored'])

    def test_a_colour_that_mounts_and_weapons_hold_too_names_the_dofus(self):
        for version in ('dofus3', 'beta', 'dofus2', 'touch', 'touchbeta', 'retro', 'retrobeta'):
            self._dofus('Pourpre', version, 'fr', 'Dofus Pourpre')
            self._dofus('Emerald', version, 'en', 'Emerald Dofus')
            self._dofus('Púrpura', version, 'es', 'Dofus Púrpura')
        self._dofus('Púrpura', 'dofus3', 'pt', 'Dofus Púrpura')
        self._dofus('Smaragd', 'dofus3', 'de', 'Smaragd-Dofus')

    def test_a_colour_a_spell_holds_too_names_the_dofus(self):
        for version in ('dofus3', 'dofus2'):
            self._dofus('Ivoire', version, 'fr', 'Dofus Ivoire')
            self._dofus('Ebony', version, 'en', 'Ebony Dofus')

    def test_a_name_of_four_letters_is_read_on_a_line_of_its_own(self):
        for version in ('dofus3', 'touch', 'retro'):
            self._dofus('Ocre', version, 'fr', 'Dofus Ocre')
            self._dofus('ocre (niv. 160)', version, 'fr', 'Dofus Ocre')

    def test_two_dofus_of_one_name_give_the_one_the_full_name_gives(self):
        for version in ('dofus3', 'dofus2'):
            self._dofus('Vulbis', version, 'fr', 'Dofus Vulbis')

    def test_it_is_read_among_the_pieces_of_a_line(self):
        full = read_items('Gelano, Dofus Turquoise, Dofus Ocre', 'dofus3', 'fr')['item_ids']
        self.assertEqual(3, len(full))
        self.assertEqual(full, read_items('Gelano, Turquoise, Ocre', 'dofus3', 'fr')['item_ids'])

    def test_a_mount_written_whole_stays_the_mount(self):
        read = read_items('Muldo Pourpre', 'dofus3', 'fr')
        self.assertEqual(['Pet'], [piece['type_name'] for piece in read['matched']])
        self.assertFalse(read['matched'][0]['approximate'])

    def test_two_colours_side_by_side_are_a_mount_and_not_two_dofus(self):
        for line, language in (('Purpur Smaragd', 'de'), ('Pourpre Turquoise', 'fr')):
            with self.subTest(line=line):
                self.assertEqual([], read_items(line, 'dofus3', language)['item_ids'])

    def test_a_slot_written_beside_the_name_keeps_the_dofus_out(self):
        for line in ('Amulette : Turquoise', 'Turquoise (amulette)', 'Amu -> Turquoise',
                     'Gelano, Amulette = Turquoise'):
            with self.subTest(line=line):
                read = read_items(line, 'dofus3', 'fr')
                self.assertNotIn('Dofus', [piece['type_name'] for piece in read['matched']])
        self._dofus('Dofus : Turquoise', 'dofus3', 'fr', 'Dofus Turquoise')

    def test_words_of_spells_sets_and_plain_sentences_stay_unread(self):
        for version, language, words in (
                ('dofus3', 'en', ('Ice', 'Sylvan', 'Source', 'Cawwot')),
                ('dofus3', 'de', ('Nebel', 'Wald', 'Quelle')),
                ('dofus2', 'fr', ('Sylvestre', 'Cawotte')),
                ('touch', 'en', ('Ice', 'Magmatic')),
                ('retro', 'en', ('Ice', 'Cloudy'))):
            for word in words:
                with self.subTest(version=version, word=word):
                    read = read_items(word, version, language)
                    self.assertEqual(([], [word]), (read['item_ids'], read['ignored']))

    def test_a_version_without_that_dofus_reads_nothing(self):
        self._dofus('Nightmare', 'dofus3', 'en', 'Nightmare Dofus')
        for version in ('touch', 'retro'):
            with self.subTest(version=version):
                self.assertEqual([], read_items('Nightmare', version, 'en')['item_ids'])


class AColourOfAMountIsNotADofusTests(SimpleTestCase):

    def _names(self, text, version, language):
        return [piece['name'] for piece in read_items(text, version, language)['matched']]

    def _check(self, *cases, versions=('dofus3', 'dofus2', 'retro')):
        for version in versions:
            for language, text, expected in cases:
                with self.subTest(version=version, text=text):
                    self.assertEqual(expected, self._names(text, version, language))

    def test_a_slot_written_before_the_pieces_holds_for_the_whole_line(self):
        self._check(('fr', 'Monture : Ivoire / Pourpre', []),
                    ('fr', 'DD : Ivoire / Pourpre', []),
                    ('fr', 'Amulette : Turquoise / Ivoire', []),
                    ('fr', 'Cape / Amulette : Turquoise', []),
                    ('fr', 'Gelano, Monture : Ivoire / Pourpre', ['Gelano']),
                    ('en', 'Mount: Ivory / Crimson', []),
                    ('es', 'Montura: marfil / púrpura', []),
                    ('pt', 'Montaria: Marfim / Púrpura', []),
                    ('de', 'Reittier: Elfenbein / Purpur', []),
                    ('de', 'Vertrauter : Purpur', []))

    def test_a_slot_alone_on_the_line_above_holds_for_the_next_one(self):
        self._check(('fr', 'Monture\nPourpre', []),
                    ('fr', 'Dragodinde\nIvoire', []),
                    ('fr', 'Monture :\nIvoire / Pourpre', []),
                    ('fr', 'Monture\nIvoire\nPourpre', []),
                    ('fr', 'Amulette\nTurquoise', []),
                    ('en', 'Dragoturkey\nIvory', []),
                    ('es', 'Montura\nmarfil', []),
                    ('pt', 'Montaria\nMarfim', []),
                    ('de', 'Reittier\nElfenbein', []))
        self._check(('fr', 'Muldo\nIvoire', []), ('pt', 'Dragoperu\nMarfim', []),
                    ('de', 'Dracotruter\nPurpur', []), versions=('dofus3', 'dofus2'))

    def test_a_slot_of_the_dofus_keeps_their_short_names(self):
        both = ['Dofus Ivoire', 'Dofus Pourpre']
        self._check(('fr', 'Dofus : Ivoire / Pourpre', both), ('fr', 'Dofus\nIvoire / Pourpre', both),
                    ('fr', 'Trophées :\nIvoire\nPourpre', both), ('fr', 'Mes Dofus :\nIvoire, Pourpre', both),
                    ('fr', 'Ivoire\nPourpre', both),
                    ('fr', 'Dofus Ocre / Pourpre / Ivoire', ['Dofus Ocre', 'Dofus Pourpre', 'Dofus Ivoire']),
                    ('fr', 'Ocre, Pourpre, Vulbis', ['Dofus Ocre', 'Dofus Pourpre', 'Dofus Vulbis']),
                    ('fr', 'Monture : Ivoire, Dofus : Pourpre', ['Dofus Pourpre']))

    def test_two_colours_of_one_mount_are_that_mount(self):
        mount = ['Dragodinde Ivoire et Pourpre']
        self._check(*[('fr', 'Dragodinde Ivoire%sPourpre' % mark, mount) for mark in (' / ', ' - ', ', ', ' + ', '/')])
        self._check(('en', 'Ivory Dragoturkey / Crimson', ['Ivory and Crimson Dragoturkey']),
                    ('en', 'Ivory / Crimson Dragoturkey', ['Ivory and Crimson Dragoturkey']),
                    ('es', 'Dragopavo marfil / púrpura', ['Dragopavo marfil y púrpura']))
        self._check(('fr', 'Muldo Ivoire + Pourpre', ['Muldo Pourpre et Ivoire']),
                    ('pt', 'Dragoperu Marfim / Púrpura', ['Dragoperu Marfim e Púrpura']),
                    ('de', 'Elfenbein / Purpur-Dracotruter', ['Elfenbein-Purpur-Dracotruter']),
                    ('de', 'Türkis / Purpur-Naskäfer', ['Türkis-Purpur-Naskäfer']), versions=('dofus3',))
        piece = read_items('Dragodinde Ivoire / Pourpre', 'dofus3', 'fr')
        self.assertEqual((True, []), (piece['matched'][0]['approximate'], piece['ignored']))

    def test_the_second_colour_of_an_unread_mount_stays_unread(self):
        self._check(('fr', 'DD Ivoire / Pourpre', []), ('en', 'Ivory / Crimson DT', []))
        self._check(('fr', 'Muldo Ivoire + Pourpre', []), ('de', 'Elfenbein-Dracotruter / Purpur', []),
                    versions=('retro',))

    def test_a_colour_no_mount_joins_to_the_first_is_the_dofus(self):
        self._check(('fr', 'Dragodinde Ivoire, Ocre', ['Dragodinde Ivoire', 'Dofus Ocre']),
                    ('fr', 'DD Ivoire, Ocre', ['Dofus Ocre']),
                    ('fr', 'Dragodinde Ivoire, Ivoire', ['Dragodinde Ivoire', 'Dofus Ivoire']),
                    ('fr', 'Dragodinde Ivoire et Pourpre, Ocre', ['Dragodinde Ivoire et Pourpre', 'Dofus Ocre']),
                    ('fr', 'Dragodinde Ivoire\nPourpre', ['Dragodinde Ivoire', 'Dofus Pourpre']),
                    ('fr', 'Ocre, Dragodinde Pourpre', ['Dofus Ocre', 'Dragodinde Pourpre']),
                    ('fr', 'Ivoire, Dragodinde Pourpre', ['Dofus Ivoire', 'Dragodinde Pourpre']))
        self._check(('fr', 'Dragodinde Ivoire et Pourpre, Emeraude',
                     ['Dragodinde Ivoire et Pourpre', 'Dofus Émeraude']), versions=('touch',))


class TheDofusOfSeveralItemsTests(SimpleTestCase):

    DOFUS = ('Dofus', 'Dofus Zorglub')

    def _read(self, line, *entrees, **autres):
        return _noms(*entrees, **autres).sans_type(line)[0]

    def test_it_wins_over_another_item_with_the_same_rest(self):
        self.assertEqual(2, self._read('Zorglub', ('Amulet', 'Amulette Zorglub'), self.DOFUS))

    def test_it_wins_only_where_a_dofus_may_stand(self):
        noms = _noms(('Amulet', 'Amulette Zorglub'), self.DOFUS)
        self.assertIsNone(noms.sans_type('Zorglub', dofus_d_abord=False)[0])
        self.assertEqual(2, noms.sans_type('Zorglub', dofus_d_abord=True)[0])

    def test_a_trophy_that_holds_the_word_is_not_the_dofus(self):
        self.assertIsNone(self._read('Zorglub', ('Dofus', 'Zorglub Majeur'), ('Ring', 'Anneau Zorglub')))

    def test_two_dofus_are_told_apart_only_when_they_share_a_full_name(self):
        self.assertEqual(1, self._read('Zorglub', self.DOFUS, ('Dofus', 'Dofus Zorglub', 'Dofus Zorglub 2')))
        self.assertIsNone(self._read('Zorglub', self.DOFUS, ('Dofus', 'Dofus Plik', 'Zorglub Dofus')))

    def test_a_set_of_that_very_name_with_pieces_keeps_the_word_unread(self):
        others = ['Panoplie Numero%d' % i for i in range(20)]
        for name, item_id in (('Panoplie du Zorglub', None), ('Panoplie du Zorglub Ancien', 1)):
            with self.subTest(name=name):
                sets = others + [name]
                self.assertEqual(item_id, self._read('Zorglub', self.DOFUS, panoplies=sets, portables=sets))
        self.assertEqual(1, self._read('Zorglub', self.DOFUS, panoplies=['Panoplie du Zorglub']))

    def test_an_ordinary_word_is_read_only_when_many_items_of_one_type_hold_it(self):
        for mounts, item_id in ((MIN_NOMS_D_UN_TYPE - 1, None), (MIN_NOMS_D_UN_TYPE, 1)):
            with self.subTest(mounts=mounts):
                pets = [('Pet', 'Zorglub Plik%d' % i, 'Plok%d Zorglub' % i) for i in range(mounts)]
                self.assertEqual(item_id, self._read('Zorglub', self.DOFUS, *pets, ordinaires={'zorglub'}))
