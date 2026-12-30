# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A value touches the name of its stat only when the name shown starts with a percent sign."""
import re
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.utils import translation

from chardata import encyclopedia_view, inventory_view
from chardata.solution_result import AttributeLine
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta', 'dofus2', 'touch', 'retro')
LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
WELL_WRITTEN = re.compile(r'25(?: [^%\s]|%)')


class AValueKeepsItsSpaceTests(SimpleTestCase):

    def each(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        for version in VERSIONS:
            set_current_game_version(version)
            structure = get_structure(version)
            for language in LANGUAGES:
                with translation.override(language):
                    for stat in structure.get_stats_list():
                        with self.subTest(version=version, language=language, stat=stat.name):
                            yield structure, language, stat

    def test_on_the_item_cards_of_a_build(self):
        for _structure, _language, stat in self.each():
            self.assertRegex(AttributeLine(stat.key, 25, stat.name).text, WELL_WRITTEN)

    def test_in_the_encyclopedia(self):
        for structure, language, stat in self.each():
            item = SimpleNamespace(stats=[(stat.id, 25)], stat_ranges={})
            with mock.patch.object(encyclopedia_view, 'get_stat_range', return_value=None):
                line, = encyclopedia_view._get_stat_lines(structure, item, language)
            self.assertRegex(line['text'], WELL_WRITTEN)

    def test_for_a_pet_fed_toward_a_stat(self):
        for structure, language, stat in self.each():
            variant = SimpleNamespace(id=encyclopedia_view.PET_VARIANT_ID_BASE, stats=[(stat.id, 25)])
            line, = encyclopedia_view._get_pet_feedable_bonuses(
                structure, [variant], language)
            self.assertRegex(line['text'], WELL_WRITTEN)

    def test_in_the_inventory(self):
        for structure, language, stat in self.each():
            line, = inventory_view._custom_stat_lines(structure, None, {stat.key: 25}, language)
            self.assertRegex(line['text'], WELL_WRITTEN)

    def test_the_trap_power_of_dofus_3_is_a_plain_name_in_french(self):
        with translation.override('fr'):
            self.assertEqual('25 Puissance (Pi\u00e8ges)',
                             AttributeLine('trapdamper', 25, '% Trap Damage').text)
