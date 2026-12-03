# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The spell icon step reads DAMAGE_SPELLS from each version's constants, Dofus 3's relative imports included."""
from pathlib import Path

from django.test import SimpleTestCase

from chardata.tests_a_spell_icon_whose_picture_changed_is_replaced import SCRIPT, _load

ROOT = Path(SCRIPT).resolve().parents[1]


class TheSpellIconStepLoadsTheConstantsOfEveryVersionTests(SimpleTestCase):

    def test_each_version_names_its_damage_spells(self):
        module = _load()
        for version, path in module.CONSTANTS_BY_VERSION.items():
            with self.subTest(version=version):
                self.assertTrue(module.load_damage_spell_names(ROOT / path))
