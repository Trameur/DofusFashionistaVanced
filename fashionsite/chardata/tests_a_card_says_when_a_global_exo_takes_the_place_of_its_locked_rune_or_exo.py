# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A card says its locked rune or exo is not used when the set shown was solved with the global exo of that stat, and says nothing when the solver wore it or was never given it; a locked exo of a stat without a global exo is said to be left out by the Global choice."""

import pickle

from django.utils import translation

from chardata.char_blobs import read_char_blob
from chardata.dracorune_fixtures import BetaModelTestCase, SmallModel, build_input
from chardata.models import Char
from chardata.options import set_options
from chardata.piece_additions import card_controls, fitting_exos, fitting_runes
from chardata.tests_a_locked_piece_keeps_the_rune_and_exo_picked_for_it import _Additions
from fashionistapulp.modelresult import model_result_from_minimal

RUNE_TEXT = 'The locked rune is not used: the global AP exo is on.'
EXO_TEXT = 'The locked exo is not used: the global AP exo is on.'
GLOBAL_TEXT = 'The locked exo is not used: exos are set to Global.'
GLOBAL_AP = {'ap_exo': True, 'exo_placement': 'global'}


class ACardSaysWhenAGlobalExoTakesThePlaceOfItsLockTests(_Additions):

    solve = BetaModelTestCase.solve

    def setUp(self):
        super().setUp()
        self.ap_rune = next(rune['id'] for rune in fitting_runes('beta', self.hat)
                            if rune['stat_key'] == 'ap')
        self.assertIn('ap', fitting_exos('beta', self.hat))

    def build(self, options, **lock):
        char = self.solved()
        self.lock(char, 'hat', self.hat)
        if lock:
            self.assertEqual(200, self.post(char, slot='hat', item_id=self.hat.id, **lock).status_code)
        return self.choose(char, options)

    def choose(self, char, options):
        char = Char.objects.get(id=char.id)
        set_options(char, options)
        char.save()
        return char

    def search(self, char):
        """Solve the hat alone with the options the build sends, and keep the set found."""
        found = build_input({'vit': 1}, locked={'hat': self.hat.id})
        found.options = self.solver_options(char)
        minimal = self.solve(SmallModel([self.hat]), found)
        char = Char.objects.get(id=char.id)
        char.minimal_solution = pickle.dumps(minimal)
        char.save()
        return minimal

    def text(self, char):
        char = Char.objects.get(id=char.id)
        result = model_result_from_minimal(read_char_blob(char.minimal_solution, None, 'minimal_solution'))
        card_controls(char, result.item_list, result.input['options'])
        hat = next(item for item in result.item_list if item.slot == 'hat')
        return hat.addition_controls['unused_text']

    def test_a_locked_rune_beside_the_global_exo_of_its_stat(self):
        char = self.build(GLOBAL_AP, transcendence=self.ap_rune)
        self.assertIsNone(self.search(char).transcendences)
        self.assertEqual(RUNE_TEXT, self.text(char))

    def test_a_locked_exo_beside_the_global_exo_of_its_stat(self):
        char = self.build(GLOBAL_AP, exo='ap')
        self.assertIsNone(self.search(char).placed_exos)
        self.assertEqual(EXO_TEXT, self.text(char))

    def test_a_lock_the_solver_wore_says_nothing(self):
        for lock in ({'transcendence': self.ap_rune}, {'exo': 'ap'}):
            for options in ({'ap_exo': True, 'exo_placement': 'piece'},
                            {'ap_exo': False, 'exo_placement': 'piece'}):
                with self.subTest(lock=lock, options=options):
                    char = self.build(options, **lock)
                    minimal = self.search(char)
                    self.assertEqual({'hat'}, set(minimal.transcendences or minimal.placed_exos))
                    self.assertEqual('', self.text(char))

    def test_a_locked_rune_of_another_stat_is_worn_beside_the_global_exo(self):
        other = next(rune['id'] for rune in fitting_runes('beta', self.hat)
                     if rune['stat_key'] not in ('ap', 'mp', 'range'))
        char = self.build(GLOBAL_AP, transcendence=other)
        self.assertEqual({'hat': (self.hat.id, other)}, self.search(char).transcendences)
        self.assertEqual('', self.text(char))

    def test_a_global_exo_turned_on_or_off_after_the_search_says_nothing(self):
        for before, after in ((dict(GLOBAL_AP, exo_placement='piece'), GLOBAL_AP),
                              (GLOBAL_AP, dict(GLOBAL_AP, ap_exo=False)),
                              (GLOBAL_AP, dict(GLOBAL_AP, exo_placement='piece'))):
            for lock in ({'transcendence': self.ap_rune}, {'exo': 'ap'}):
                with self.subTest(before=before, after=after, lock=lock):
                    char = self.build(before, **lock)
                    self.search(char)
                    self.assertEqual('', self.text(self.choose(char, after)))

    def test_a_locked_exo_without_a_global_exo_of_its_stat_names_the_global_choice(self):
        for options in ({'ap_exo': False, 'exo_placement': 'global'},
                        {'ap_exo': False, 'mp_exo': True, 'exo_placement': 'global'}):
            with self.subTest(options=options):
                char = self.build(options, exo='ap')
                self.assertIsNone(self.search(char).placed_exos)
                self.assertEqual(GLOBAL_TEXT, self.text(char))
                page = self.client.get('/beta/solution/%d/' % char.id).content.decode()
                self.assertEqual(1, page.count(GLOBAL_TEXT))

    def test_the_global_choice_or_the_exo_changed_after_the_search_says_nothing(self):
        kept, placed = ({'ap_exo': False, 'exo_placement': where} for where in ('global', 'piece'))
        for before, after in ((placed, placed), (placed, kept), (kept, placed), (kept, GLOBAL_AP)):
            with self.subTest(before=before, after=after):
                char = self.build(before, exo='ap')
                self.search(char)
                self.assertEqual('', self.text(self.choose(char, after)))

    def test_an_exo_unlocked_after_the_search_says_nothing(self):
        char = self.build({'ap_exo': False, 'exo_placement': 'global'}, exo='ap')
        self.search(char)
        self.post(char, slot='hat', item_id=self.hat.id, exo='')
        self.assertEqual('', self.text(char))

    def test_a_rune_locked_after_the_search_says_nothing(self):
        char = self.build(GLOBAL_AP)
        self.search(char)
        self.post(char, slot='hat', item_id=self.hat.id, transcendence=self.ap_rune)
        self.assertEqual('', self.text(char))

    def test_the_build_page_shows_the_sentence_on_the_card_alone(self):
        for lock, text in (({'transcendence': self.ap_rune}, RUNE_TEXT), ({'exo': 'ap'}, EXO_TEXT)):
            with self.subTest(lock=lock):
                char = self.build(GLOBAL_AP, **lock)
                self.search(char)
                page = self.client.get('/beta/solution/%d/' % char.id).content.decode()
                self.assertEqual(1, page.count(text))
                self.assertIn(text, page.split('id="additions-hat"')[1].split('class="expand-container"')[0])

    def test_the_sentences_are_translated(self):
        for text in (RUNE_TEXT, EXO_TEXT):
            msgid = text.replace('AP', '%(stat)s')
            for language in ('de', 'es', 'fr', 'pt'):
                with self.subTest(language=language, text=text), translation.override(language):
                    self.assertNotEqual(msgid, translation.gettext(msgid))
                    self.assertIn('%(stat)s', translation.gettext(msgid))
        for language in ('de', 'es', 'fr', 'pt'):
            with self.subTest(language=language, text=GLOBAL_TEXT), translation.override(language):
                self.assertNotEqual(GLOBAL_TEXT, translation.gettext(GLOBAL_TEXT))
                label = translation.gettext('Global (+1 without a piece)').split(' (')[0]
                self.assertTrue(translation.gettext(GLOBAL_TEXT).endswith(' %s.' % label))
