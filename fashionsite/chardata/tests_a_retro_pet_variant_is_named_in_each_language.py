# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The name of a Retro pet variant says its bonus in the reader's language."""
import json
import sys
from pathlib import Path

from django.test import SimpleTestCase

ITEMSCRAPER = Path(__file__).resolve().parents[2] / 'itemscraper'
sys.path.insert(0, str(ITEMSCRAPER))
import store_retro_pet_bonuses  # noqa: E402


class ARetroPetVariantIsNamedInEachLanguageTests(SimpleTestCase):

    def test_every_bonus_a_pet_carries_has_its_label(self):
        pets = json.loads((ITEMSCRAPER / 'retro_pet_bonuses.json').read_text(encoding='utf-8'))
        stats = sorted({stat for bonuses in pets.values() for stat, _cap in bonuses})
        self.assertIn('% Air Resist', stats)
        for stat in stats:
            for lang in store_retro_pet_bonuses.NON_EN_LANGUAGES:
                with self.subTest(stat=stat, lang=lang):
                    self.assertIn(lang, store_retro_pet_bonuses.STAT_LABELS.get(stat, {}))
