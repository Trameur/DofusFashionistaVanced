# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An item name is read, and read as exact, under the bullets, markup, slot words, levels, prices and exo notes of a message."""

import time

from django.test import SimpleTestCase

from chardata.text_build_import import read_items


class _Read(SimpleTestCase):

    def _read(self, text, version='dofus3', language='fr'):
        read = read_items(text, version, language)
        return ([piece['name'] for piece in read['matched']],
                [piece['name'] for piece in read['matched'] if piece['approximate']],
                read['ignored'])

    def _assert_exact(self, names, text, **where):
        with self.subTest(text=text):
            self.assertEqual((names, [], []), self._read(text, **where))


class ANameUnderItsDressingTests(_Read):

    def test_bullets_numbers_markup_and_emoji(self):
        for line in ('\u2022 Kloume', '- Kloume', '4. Kloume', '4) Kloume', '> *Kloume*', '**Kloume**',
                     '[*][b]Kloume[/b]', ':crossed_swords: Kloume', '<:gear:123456789012345678> Kloume',
                     '\U0001f9e2 Kloume', '-> Kloume', 'Kloume :)', 'Kloume !!', '"Kloume"', 'Kloume ^^'):
            self._assert_exact(['Kloume'], line)

    def test_a_level_or_a_slot_beside_the_name(self):
        for line in ('Kloume [200]', 'Kloume (200)', '[200] Kloume', '(200) Kloume', 'niv. 200 - Kloume',
                     'Kloume (familier)', 'Kloume [pet]'):
            self._assert_exact(['Kloume'], line)

    def test_a_price_beside_the_name(self):
        for line in ('Kloume - 2,5M', 'Kloume : 350k', 'Kloume = 1.200.000 kamas', 'Kloume (900 000 k)',
                     'Kloume ~4M', 'Kloume 12 mk'):
            self._assert_exact(['Kloume'], line)

    def test_an_exo_note_is_not_a_roll_of_the_piece_above(self):
        for note in ('exo PA', '(exo PM)', '+1 PA', '12/6'):
            text = 'Coiffe du Bouftou\nKloume ' + note
            self._assert_exact(['Coiffe du Bouftou', 'Kloume'], text)
            read = read_items(text, 'dofus3', 'fr')
            self.assertEqual([], read['matched'][0]['rolls'])
            self.assertNotIn(read['item_ids'][0], read['overrides'])

    def test_a_roll_line_still_belongs_to_the_piece_above(self):
        read = read_items('Coiffe du Bouftou\n+1 PA', 'dofus3', 'fr')
        self.assertEqual([1], [roll['value'] for roll in read['matched'][0]['rolls']])

    def test_a_name_that_ends_with_its_own_brackets_keeps_them(self):
        self._assert_exact(['Scrit (+17 Danos)'], '\u2022 Scrit (+17 Danos)', version='touch', language='pt')


class ASlotWordBeforeTheNameTests(_Read):

    def test_the_slot_words_of_the_five_languages(self):
        for language, words in (('fr', ('Coiffe', 'chapeau', 'Coiffes')), ('en', ('Helm', 'helmet')),
                                ('es', ('Sombrero', 'casco')), ('pt', ('Chap\u00e9u', 'elmo')),
                                ('de', ('Hut', 'Helm'))):
            name = {'fr': 'Coiffe du Bouftou', 'en': 'Gobball Headgear'}.get(language, 'Coiffe du Bouftou')
            for word in words:
                for sign in (' : ', ': ', ' -> ', ' = ', ' - ', ' \u2192 '):
                    with self.subTest(language=language, word=word, sign=sign):
                        names, approximate, ignored = self._read(word + sign + name, language=language)
                        self.assertEqual((1, [], []), (len(names), approximate, ignored))

    def test_a_numbered_slot_and_a_slot_of_two_words(self):
        self._assert_exact(['Gelano'], 'Anneau 2 : Gelano')
        self._assert_exact(['Kloume'], 'Familier / monture : Kloume')

    def test_a_close_name_of_another_slot_is_not_read(self):
        self.assertEqual(['Coiffe du Bouftou'], self._read('Coiffe du Boufto')[0])
        self.assertEqual(['Coiffe du Bouftou'], self._read('Chapeau -> Coiffe du Boufto')[0])
        self.assertEqual([], self._read('Bottes -> Coiffe du Boufto')[0])


class SeveralNamesOnOneLineTests(_Read):

    def test_slashes_and_pluses_part_the_names(self):
        names = ['Coiffe du Bouftou', 'Cape Bouffante', 'Amulette du Bouftou']
        for sign in (' / ', ' + ', ' & ', ' \u2022 ', ' - '):
            self._assert_exact(names, sign.join(names))

    def test_a_group_after_its_slot_word(self):
        self._assert_exact(['Gelano', 'Kloume'], 'Anneaux : Gelano / Kloume')

    def test_a_name_with_a_dash_of_its_own_is_one_piece(self):
        self._assert_exact(['Piggy Pop - Amulett'], '\u2022 Piggy Pop - Amulett', language='de')


class AMessageWithoutAPieceTests(_Read):

    def test_talk_stats_and_prices_name_nothing(self):
        for language, text in (
                ('fr', 'Salut, voici mon stuff cra 200 air !\n12 PA / 6 PM / 5 PO, 4200 vita\n'
                       'Dofus : aucun pour le moment\nPrix : 2,5M / n\u00e9gociable\nMerci - \u00e0 bient\u00f4t !'),
                ('en', 'Hi all - level 200, active every day\nI need 12 AP / 6 MP / 6 range\n'
                       'Pet: up to you\nPrice: 2.5M / negotiable\nThanks - see you soon!'),
                ('de', 'Hallo - Stufe 200\nUmhang: keine Ahnung\nPreis: 2,5M / verhandelbar\nDanke - bis bald!')):
            for version in ('dofus3', 'dofus2', 'retro'):
                with self.subTest(language=language, version=version):
                    self.assertEqual([], self._read(text, version, language)[0])

    def test_a_hostile_paste_stays_quick(self):
        read_items('Gelano', 'dofus3', 'fr')
        for piece in ('- ', ': ', '( ', '1 ', ':a', '[b]', '**', 'a / ', 'coiffe : ', '2,', ' (1'):
            text = '\n'.join([(piece * 2000)[:2000]] * 19)
            with self.subTest(piece=piece):
                start = time.process_time()
                read_items(text, 'dofus3', 'fr')
                self.assertLess(time.process_time() - start, 8)
