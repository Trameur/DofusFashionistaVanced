# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The paw of the Wakfu texts becomes words that fit the sentence around it, and an icon beside
its own name adds none."""

import os

from django.test import SimpleTestCase

from chardata import wakfu_game_text
from chardata import wakfu_encyclopedia_data as data

SUMMONS = {'fr': 'Invocation', 'en': 'Summons', 'es': 'Invocaci\xf3n', 'pt': 'Invoca\xe7\xe3o'}


class TheIconOfASummonsReadsAsASentenceTests(SimpleTestCase):

    def setUp(self):
        if not os.path.exists(data.database_path()):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')
        self.conn = data.connect()
        self.addCleanup(self.conn.close)

    def shown(self, language, text):
        source = wakfu_game_text.TextSource(self.conn, language)
        text = wakfu_game_text._FIGHTER_WORD.sub(
            lambda found: wakfu_game_text._fighter_word(source, found), text)
        return wakfu_game_text.summons_agreed(
            wakfu_game_text._SPACED_NO_WORD.sub('', text), language)

    def assert_shown(self, language, rows):
        for text, wanted in rows:
            with self.subTest(language=language, text=text):
                self.assertEqual(wanted, ' '.join(self.shown(language, text).split()))

    def test_the_paw_alone_takes_an_article_inside_a_sentence_only(self):
        self.assert_shown('fr', (
            ('(sauf sur [paw])', '(sauf sur une invocation)'),
            ('[paw] 4 PM', 'Invocation 4 PM'),
            ('avec son [paw]', 'avec son invocation')))
        self.assert_shown('en', (('(except on [paw])', '(except on a summons)'),
                                 ('[paw] 4 MP', 'Summons 4 MP')))
        self.assert_shown('es', (('(salvo en [paw])', '(salvo en una invocaci\xf3n)'),))
        self.assert_shown('pt', (('(exceto em [paw])', '(exceto em uma invoca\xe7\xe3o)'),))

    def test_the_paw_before_the_name_of_the_state_does_not_repeat_it(self):
        self.assert_shown('fr', (
            ('Quand [paw] Invocation meurt', 'Quand une Invocation meurt'),
            ('Les Dommages des [paw]  Invocation sont', 'Les Dommages des Invocations sont'),
            ('si pas de [paw] Invocation', "si pas d'Invocation")))
        self.assert_shown('es', (('Las [paw] Invocaci\xf3n tienen', 'Las Invocaciones tienen'),))
        self.assert_shown('pt', (('danos das [paw] Invoca\xe7\xe3o',
                                  'danos das Invoca\xe7\xf5es'),))

    def test_an_icon_beside_its_own_name_adds_no_word(self):
        self.assert_shown('fr', (('tue un ennemi [enemy], puis', 'tue un ennemi, puis'),
                                 ('fin\n[caster] Regagne', 'fin Lanceur Regagne')))

    def test_no_spell_line_holds_the_label_of_the_paw_or_names_a_summons_twice(self):
        spells = [row[0] for row in self.conn.execute(
            "SELECT DISTINCT container FROM effects WHERE container_type = 'SPELL'"
            ' AND container IN (SELECT spell FROM spell_text)')]
        for language, noun in SUMMONS.items():
            source = wakfu_game_text.TextSource(self.conn, language)
            label = source.label('paw')
            wrong = [line.text for spell in spells
                     for line in wakfu_game_text.effect_lines(
                         source, wakfu_game_text.effects_of_container(self.conn, 'SPELL', spell), 245)
                     if label in line.text or '%s %s' % (noun, noun) in line.text]
            with self.subTest(language=language):
                self.assertEqual([], wrong)
