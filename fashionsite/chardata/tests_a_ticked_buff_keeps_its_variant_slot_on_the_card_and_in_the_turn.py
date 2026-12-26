import json
import shutil
import subprocess
from unittest import mock

from django.test import TestCase

from chardata import spell_combo, spells_view
from chardata.tests_a_turn_at_one_reach_counts_its_percent_melee_or_ranged import _stats
from chardata.tests_the_compare_page_and_the_spell_table_hit_alike import _between
from chardata.turn_reach import RANGED
from fashionistapulp.dofus_constants import EARTH, Effects, Spell
from fashionistapulp.structure import set_current_game_version


class TickedVariantTests(TestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        self.buff = Spell('Glow', [1], Effects([['5'], ['7']], None, [EARTH, 'buff_dam']),
                          casting={'ap': [3]}, spell_id=900001)
        self.hit = Spell('Flash', [1], Effects([['90']], None, [EARTH]),
                         casting={'ap': [3]}, spell_id=900002)
        self.other = Spell('Spark', [1], Effects([['20']], None, [EARTH]),
                           casting={'ap': [3]}, spell_id=900003)
        self.versions = ('dofus3', 'beta', 'dofus2')
        slots = {version: {'900001': 71, '900002': 71, '900004': 71} for version in self.versions}
        for patch in (mock.patch('chardata.spell_variants._load', return_value=slots),
                      mock.patch.object(spell_combo, 'get_damage_spells_for_version',
                                        return_value={'Test': [self.buff, self.hit, self.other]})):
            patch.start()
            self.addCleanup(patch.stop)

    def test_only_the_partner_is_lost_even_when_the_buff_cannot_be_cast(self):
        self.buff.casting = None
        for version in self.versions + ('touch', 'retro'):
            with self.subTest(version=version):
                set_current_game_version(version)
                for value in ('n1', 'n0'):
                    standing = spell_combo.stacks_in_force('Test', 200, version, {'Glow': value})
                    spells = spell_combo.castable_spells('Test', 200, version, standing=standing)
                    blocked = version in self.versions and value == 'n1'
                    self.assertEqual(['Spark'] if blocked else ['Flash', 'Spark'],
                                     [spell.name for spell in spells])

    def test_the_buff_keeps_its_own_cast_and_blocks_its_partner_before_range_filtering(self):
        spells = spell_combo.castable_spells('Test', 200, 'dofus3')
        spells[0].reach = 1
        spells[1].reach = spells[2].reach = 5
        standing = {'Glow': 1}
        kept = spell_combo.castable_spells('Test', 200, 'dofus3', standing=standing)
        self.assertEqual(['Glow', 'Spark'], [spell.name for spell in kept])
        total, order = spell_combo.best_turn(_stats('dofus3', {'dam': 7}), spells, 3,
                                            standing=standing, game_version='dofus3', reach=RANGED)
        self.assertEqual((27, ['Spark']), (total, [name for name, _ in order]))

    def test_two_posted_buffs_cannot_both_raise_the_turn_from_one_slot(self):
        self.hit.effects = Effects([['12']], None, ['buff_dam'])
        posted = {'Glow': 'n1', 'Flash': 'n1'}
        self.assertEqual({'Glow': 1}, spell_combo.stacks_in_force('Test', 200, 'dofus2', posted))
        self.assertEqual({'dam': 7}, spell_combo.buffs_in_force('Test', 200, 'dofus2', posted))

    def test_the_page_identifies_a_shared_slot_even_without_a_pair_label(self):
        for version in self.versions + ('touch', 'retro'):
            with self.subTest(version=version):
                set_current_game_version(version)
                slots = [spells_view._create_spell_web_digest(spell, version, 200).get('variant_slot')
                         for spell in (self.buff, self.hit, self.other)]
                self.assertEqual([71, 71, None] if version in self.versions else [None] * 3, slots)

    def test_a_buff_of_the_same_slot_switches_the_other_one_off(self):
        node = shutil.which('node')
        if not node:
            self.skipTest('node is not installed')
        source = ''.join(_between('spells.html', start, end) for start, end in (
            ('linkedPartner', 'createStack'), ('checkIfDoubleBuffSlot', 'fullyBuff')))
        script = """
var spell = {name: 'Flash', variant_slot: 71}, buffState = {Glow: 'c1'};
var glow = {name: 'Glow', variant_slot: 71}, third = {name: 'Mist', variant_slot: 71};
var spellDigests = [glow, third, spell], buffStackForSpell = {};
function canBeTicked() { return true; }
function isSpellBuff() { return true; }
function recalculateBuffsForSpell() {}
var doubleSlot = spellDigests.map(checkIfDoubleBuffSlot);
var before = linkedPartner(third) === glow;
turnOffLinkedPartner(third);
console.log(JSON.stringify([before, !linkedPartner(third), doubleSlot]));
"""
        result = subprocess.run([node, '-'], input=source + script, text=True, capture_output=True,
                                check=True, timeout=10)
        self.assertEqual([True, True, [False, True, True]], json.loads(result.stdout))
