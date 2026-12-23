# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The build page names the conditions of a drop with the words of the encyclopedia."""
from types import SimpleNamespace

from django.test import SimpleTestCase
from django.utils import translation

from chardata.encyclopedia_view import _monster_ui_text
from chardata.item_sources import (acquisition_summary, acquisition_text,
                                   attach_acquisition, get_acquisition_by_ankama_id)

DOLMANAX = 13344


class ADropUnderConditionsSaysSoOnTheBuildPageTests(SimpleTestCase):

    def test_each_language_uses_the_label_of_the_encyclopedia(self):
        for language in ('en', 'fr', 'es', 'pt', 'de'):
            with self.subTest(language=language), translation.override(language):
                label = _monster_ui_text()['drop_conditions_label']
                self.assertTrue(acquisition_text(False, 2.5, 'Sc=13000').endswith(label))
                self.assertNotIn(label, acquisition_text(False, 2.5))

    def test_the_rarest_drop_of_the_set_carries_its_condition(self):
        pieces = [SimpleNamespace(item_added=True, craftable=False, type='Hat',
                                  best_drop_rate=rate, drop_conditions=conditions)
                  for rate, conditions in ((0.6, ''), (0.15, 'Sc=13000'))]
        with translation.override('fr'):
            label = _monster_ui_text()['drop_conditions_label']
            self.assertTrue(acquisition_summary(pieces).endswith('0,15% ' + label))
            self.assertNotIn(label, acquisition_summary(pieces[:1]))

    def test_the_card_keeps_the_condition_of_its_best_rate(self):
        found = {ankama_id: sources for ankama_id, sources
                 in get_acquisition_by_ankama_id([DOLMANAX], 'touch').items()}
        self.assertTrue(found[DOLMANAX]['drop_conditions'])
        item = SimpleNamespace(ankama_id=DOLMANAX)
        with translation.override('fr'):
            attach_acquisition([item], 'touch')
            self.assertIn(_monster_ui_text()['drop_conditions_label'],
                          item.acquisition_text)

    def test_a_tiny_rate_uses_the_comma_of_the_language(self):
        with translation.override('fr'):
            self.assertTrue(acquisition_text(False, 0.004).endswith('< 0,01%'))
