# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Wakfu texts call one thing by one word, in the words and the grammar of the language."""
import os
import re

import polib
from django.test import SimpleTestCase

LOCALE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'locale')
EXPECTED = (
    ('fr', 'The Fashionista is coming to Wakfu', 'Dofus Fashionista', 'La Fashionista'),
    ('fr', 'It misses these minimums:', 'n\'atteint pas', 'Il manque'),
    ('fr', 'With your changes, the lines left out are not the same', 'importe le build', 'amène'),
    ('fr', 'your class has no spell for the elements, the range', 'une autre distance', 'portée'),
    ('es', 'The Fashionista is coming to Wakfu', 'Dofus Fashionista', 'El Fashionista'),
    ('es', 'With your changes, the lines left out are not the same', 'importa el build', 'trae'),
    ('es', 'your class has no spell for the elements, the range', 'otra distancia', 'alcance'),
    ('es', 'Set bonuses that only work on a battleground', 'Bonus de set', 'conjunto'),
    ('es', 'nothing to gain from the free slots', 'emplazamientos', 'huecos'),
    ('es', 'This item is not worn in a slot we know.', 'emplazamiento', 'espacio'),
    ('es', 'The slot already holds %(name)s.', 'emplazamiento', 'espacio'),
    ('es', 'No slot is left for this spell at this level.', 'emplazamiento', 'espacio'),
    ('fr', 'Critical hits count at the critical hit chance', 'les chances de', 'la chance de'),
    ('es', 'Turn damage', 'Daños', 'Daño '),
    ('es', 'Enough for most builds.', 'los builds', 'las builds'),
    ('pt', 'Turn damage', 'Danos', 'Dano '),
    ('pt', 'the JSON file WakForge gives you', 'dá a você', 'te dá'),
    ('pt', 'your class has no spell for the elements, the range', 'outra distância', 'alcance'),
    ('de', 'so this turn takes the passives of the set', 'passiven Zauber', 'Passiva'),
    ('de', 'that turn takes the passives of the set', 'passiven Zauber', 'Passiva'),
    ('de', 'sockets, for runes up to level', 'Sockel,', 'Sockeln'),
)
LEFT = '%(left)s left'
PLURAL_VERBS = {'es': 'quedan', 'pt': 'restam'}


def catalogue(lang):
    return polib.pofile(os.path.join(LOCALE, lang, 'LC_MESSAGES', 'django.po'))


class TheWakfuTextsUseOneWordPerThingTests(SimpleTestCase):

    def test_each_text_uses_the_word_of_the_other_pages(self):
        catalogues = {lang: catalogue(lang) for lang in ('fr', 'es', 'pt', 'de')}
        for lang, fragment, word, other in EXPECTED:
            with self.subTest(lang=lang, msgid=fragment):
                found = [item.msgstr.replace(chr(0x2019), "'") for item in catalogues[lang]
                         if fragment in item.msgid and not item.obsolete]
                self.assertEqual(1, len(found))
                self.assertIn(word, found[0])
                self.assertNotIn(other, found[0])

    def test_a_locked_piece_and_a_forbidden_piece_have_the_same_gender(self):
        for lang, ending in (('fr', 'e'), ('es', 'a'), ('pt', 'a')):
            entries = catalogue(lang)
            for msgid in ('Locked', 'Forbidden'):
                with self.subTest(lang=lang, msgid=msgid):
                    self.assertTrue(entries.find(msgid).msgstr.endswith(ending))

    def test_one_point_left_is_not_written_with_a_plural_verb(self):
        for lang, verb in PLURAL_VERBS.items():
            with self.subTest(lang=lang):
                text = catalogue(lang).find(LEFT).msgstr
                self.assertIn('%(left)s', text)
                self.assertNotIn(verb, text)

    def test_the_english_texts_keep_one_spelling_and_the_battlefield_of_the_game(self):
        for item in catalogue('en'):
            if item.obsolete or not any('wakfu' in name for name, _line in item.occurrences):
                continue
            text = re.sub(r'%\(\w+\)', '', item.msgstr or item.msgid)
            with self.subTest(msgid=item.msgid):
                self.assertNotIn('colour', text.lower())
                self.assertNotIn('battleground', text.lower())
