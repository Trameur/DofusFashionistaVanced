# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Each Retro class has a special spell that a scroll teaches it alone: its page lists it after the spells learned with levels."""
import json
import os

from django.test import SimpleTestCase

from chardata.defense_turn import defense_rows
from chardata.spell_buffs import get_damage_spells_for_version
from chardata.tests import itemscraper_module

VERSIONS = ('retro', 'retrobeta')
SPECIAL = {'Iop': 410, 'Ecaflip': 412, 'Sram': 416, 'Cra': 418, 'Osamodas': 420, 'Sacrier': 421, 'Feca': 422,
           'Pandawa': 423, 'Xelor': 424, 'Enutrof': 425, 'Sadida': 426, 'Eniripsa': 427}
FELINTION = 412
HERE = os.path.dirname(os.path.abspath(__file__))


def _listed(version):
    with open(os.path.join(HERE, 'spell_reference', version + '.json'), encoding='utf-8') as reference:
        return json.load(reference)


class TheClassPageTests(SimpleTestCase):

    def test_each_class_lists_its_own_special_spell_last(self):
        for version in VERSIONS:
            listed = _listed(version)
            for char_class, spell_id in SPECIAL.items():
                with self.subTest(version=version, char_class=char_class):
                    self.assertEqual(spell_id, listed[char_class][-1]['id'])
                    self.assertEqual({char_class}, {name for name, spells in listed.items()
                                                    if spell_id in {spell['id'] for spell in spells}})

    def test_every_special_spell_has_its_five_names_and_its_icon(self):
        icons = os.path.join(HERE, 'static', 'chardata', 'spells', 'retro')
        for char_class in SPECIAL:
            spell = _listed('retro')[char_class][-1]
            with self.subTest(spell=spell['id']):
                self.assertTrue(all(spell['name'].get(lang) for lang in ('en', 'fr', 'es', 'pt', 'de')))
                self.assertTrue(os.path.exists(os.path.join(icons, spell['name']['fr'] + '.png')))

    def test_felintion_steals_19_to_28_in_earth_and_heals_an_ally_36_to_75_at_its_last_rank(self):
        for version in VERSIONS:
            spell = next(spell for spell in get_damage_spells_for_version(version)['Ecaflip']
                         if spell.spell_id == FELINTION)
            with self.subTest(version=version):
                self.assertEqual([1, 1, 1, 1, 1, 100], spell.level_req)
                self.assertEqual(([True, False], [False, True]), (spell.effects.steals, spell.effects.heals))
                hit, heal = (row[5] for row in spell.effects.non_crit_ranges)
                self.assertEqual((19, 28, 'earth'), (hit.min_dam, hit.max_dam, spell.effects.elements[0]))
                self.assertEqual((36, 75), (heal.min_dam, heal.max_dam))

    def test_the_defence_rows_hold_what_the_special_spells_give(self):
        for version in VERSIONS:
            rows = {entry['spell_id']: entry['rows'][-1] for entries in defense_rows(version).values() for entry in entries}
            with self.subTest(version=version):
                self.assertEqual(set(SPECIAL.values()), set(SPECIAL.values()) & set(rows))
                given, = rows[422]['self']['normal']
                self.assertEqual(('resist_elements', 25, 1), (given['kind'], given['min'], given['duration']))


class TheReaderTests(SimpleTestCase):

    def test_a_scroll_for_one_class_adds_its_spell_to_that_class_alone(self):
        reader = itemscraper_module('get_spells_retro')
        classes = {'6': {'s': [102]}, '8': {'s': [158, 410]}, 'x': 1}
        found = reader.with_special_spells(classes, {412: 'PG=6', 410: 'PG=8', 350: ''})
        self.assertEqual({'6': {'s': [102, 412]}, '8': {'s': [158, 410]}, 'x': 1}, found)
        self.assertEqual([102], classes['6']['s'])
