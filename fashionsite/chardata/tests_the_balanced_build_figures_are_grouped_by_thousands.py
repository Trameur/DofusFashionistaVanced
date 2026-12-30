# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The sentences that measure a priority set against the balanced build group their thousands."""
from django.test import SimpleTestCase
from django.utils import translation

from chardata import presets

FACTS = {'percent': 10, 'balanced': 12354.4, 'kept': 12353.6, 'other_balanced': 12354, 'other_kept': 11354}
GROUPED = {'en': ',', 'fr': '\u00a0', 'es': '\u00a0', 'pt': '.', 'de': '.'}


class TheBalancedBuildFiguresAreGroupedTests(SimpleTestCase):

    def sentences(self, facts):
        return [presets._measure_sentence(facts, 90), presets._single_quantity_guard_sentence(facts),
                presets._single_quantity_guard_sentence(dict(facts, fallback=True)),
                presets._trailing_sentence(dict(facts, kept=11353.6))]

    def test_in_every_language_for_both_quantities(self):
        for kind in ('effective_hp', 'turn'):
            for language, mark in GROUPED.items():
                for kept in (12353.6, 1353.6):
                    with self.subTest(kind=kind, language=language, kept=kept), translation.override(language):
                        for sentence in self.sentences(dict(FACTS, kind=kind, kept=kept)):
                            self.assertIn('12%s354' % mark, sentence)
                            self.assertNotRegex(sentence, r'\d{4}')
