# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Wakfu sentences in German and Portuguese name a stat, a role and a search round like the rest of their pages."""
import os

import polib
from django.test import SimpleTestCase

LOCALE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'locale')


def said(lang, start):
    catalog = polib.pofile(os.path.join(LOCALE, lang, 'LC_MESSAGES', 'django.po'))
    found = [entry.msgstr for entry in catalog if entry.msgid.startswith(start) and not entry.obsolete]
    assert len(found) == 1, (lang, start, len(found))
    return found[0]


class TheWakfuSentencesKeepTheWordsOfTheirPagesTests(SimpleTestCase):

    def test_movement_points_are_mp_in_german_wakfu(self):
        for start, wanted in (('Set your role, budget, rarities and minimum AP or MP', 'AP oder MP'),
                              ('Choose a class, a level, a role and your elements. Everything else', 'AP und MP')):
            with self.subTest(start=start[:30]):
                self.assertIn(wanted, said('de', start))
                self.assertNotIn('BP', said('de', start))

    def test_a_round_of_the_search_is_not_a_turn_in_german(self):
        text = said('de', 'The solver proved the last round of its search')
        self.assertIn('Durchgang', text)
        self.assertNotIn('Runde', text)

    def test_the_text_import_names_the_button_it_asks_for_in_german(self):
        self.assertIn('übernimm dann den Build',
                      said('de', 'With your changes, the lines left out are not the same'))

    def test_a_role_is_a_funcao_in_portuguese(self):
        text = said('pt', 'The minimums the site had written are gone: it writes none for this level or role')
        self.assertIn('esta função', text)
        self.assertNotIn('papel', text)

    def test_the_by_hand_choice_is_quoted_like_the_other_choices(self):
        self.assertIn('„Von Hand“', said('de', 'The points below only count when you pick By hand'))
        self.assertIn('“À mão”', said('pt', 'The points below only count when you pick By hand'))

    def test_the_mule_role_has_one_german_name(self):
        from chardata.wakfu_guide_tables import __file__ as tables
        from chardata.wakfu_guides_content import __file__ as guides
        for path in (os.path.join(LOCALE, 'de', 'LC_MESSAGES', 'django.po'), tables, guides):
            with self.subTest(path=os.path.basename(path)):
                with open(path, encoding='utf-8') as handle:
                    self.assertNotIn('Maultier', handle.read())

    def test_the_hand_made_changes_and_the_refused_level_agree_with_their_nouns(self):
        self.assertIn('Eigenschaftspunkten.', said('de', 'With the runes, sublimations and aptitudes changed by hand.'))
        self.assertIn('que o do build.', said('pt', 'Nothing was changed: this piece needs a higher level than the one of the build.'))
