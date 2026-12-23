# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The most used page answers in the five languages, and the shares it and the item page write are rounded, not cut."""
from django.test import TestCase
from django.utils import translation

from chardata.encyclopedia_view import _get_popularity
from chardata.models import ItemPopularity
from chardata.solution import gap_percent
from fashionistapulp.structure import get_structure

MARKS = {'en': '.', 'fr': ',', 'es': ',', 'pt': ',', 'de': ','}


class TheSharesAreRoundedInEveryLanguageTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        structure = get_structure('dofus3')
        hats = [item for item in structure.get_unique_items_by_type_and_level('Hat', 200)
                if not item.removed and item.ankama_id][:3]
        cls.ids = [item.ankama_id for item in hats]
        for ankama_id, share in zip(cls.ids, (9960, 12380, 60)):
            ItemPopularity.objects.create(ankama_id=ankama_id, game_version='dofus3', builds=share, eligible=100000)

    def test_the_item_page_rounds(self):
        for language, mark in MARKS.items():
            with self.subTest(language=language), translation.override(language):
                self.assertEqual(['10%s0 %%' % mark, '12%s4 %%' % mark, '0%s1 %%' % mark],
                                 [_get_popularity(ankama_id, 'dofus3')['share'] for ankama_id in self.ids])

    def test_the_most_used_page_sorts_its_shares_in_every_language(self):
        for language, mark in MARKS.items():
            with self.subTest(language=language):
                answer = self.client.get('%s/encyclopedia/most-used/' % ('' if language == 'en' else '/' + language))
                self.assertEqual(200, answer.status_code)
                items = [item for slot in answer.context['slots'] for item in slot['items']]
                self.assertEqual(['12%s4 %%' % mark, '10%s0 %%' % mark], [item['share'] for item in items][:2])
                self.assertEqual('12%s4 %%' % mark, answer.context['headline']['share'])

    def test_a_gap_is_rounded(self):
        with translation.override('fr'):
            self.assertEqual(['0,3', '2'], [gap_percent(gap) for gap in (0.0026, 0.02)])
