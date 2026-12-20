# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Dofus 2 buff whose effects all wait for a later turn or a trigger raises no cast of the turn."""
from django.test import SimpleTestCase
from django.utils import translation

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import Castable, buffs_in_force, castable_spells
from chardata.spells_view import _create_spell_web_digest

GOLDEN_AGE = 13329
GOLDRUSH = 13342
LUCKY_TUNNEL = 14274
BASTION = 12995
GNAW = 13803
TRIBAL_PAINTBRUSH = 25866
INEBRIATION = 12826

WAITING = {
    GOLDEN_AGE: {0: 'later_turn'},
    GOLDRUSH: {0: 'later_turn'},
    LUCKY_TUNNEL: {0: 'later_turn'},
    BASTION: {0: 'dispelled'},
    TRIBAL_PAINTBRUSH: {12: 'state'},
    INEBRIATION: {4: 'state'},
}


def _scraper(name):
    from chardata.tests import itemscraper_module
    return itemscraper_module(name)


def _power(value, triggers='I', delay=0):
    return {'effect_id': 138, 'dice': {'min': value, 'max': 0}, 'target_mask': 'C',
            'triggers': triggers, 'duration': 1, 'delay': delay, 'order': 1, 'flags': 79,
            'effect_metadata': {'category': 0, 'characteristic': 25, 'bonus_type': 1,
                                'description': {'en': '#1{{~1~2 to }}#2 Power'}}}


def _waits(generator, *effects):
    spell = {'ankama_id': 99100, 'levels': [{'effects': list(effects), 'critical_effects': []}]}
    original = generator.BUFFS_WAIT_FOR_THEIR_TRIGGER
    generator.BUFFS_WAIT_FOR_THEIR_TRIGGER = True
    try:
        return [row['waits'] for row in generator._extract_stat_buff_rows(spell, 1)]
    finally:
        generator.BUFFS_WAIT_FOR_THEIR_TRIGGER = original


def _in_version(test, version):
    from fashionistapulp.structure import set_current_game_version
    test.addCleanup(set_current_game_version, 'dofus3')
    set_current_game_version(version)


def _by_id(version):
    return {spell.spell_id: spell
            for spells in get_damage_spells_for_version(version).values() for spell in spells}


class TheGeneratorReadsTheWaitFromTheEffectsTests(SimpleTestCase):

    def test_a_delay_or_a_trigger_other_than_the_cast_makes_the_row_wait(self):
        generator = _scraper('generate_damage_spells')
        self.assertEqual(['later_turn'], _waits(generator, _power(200, delay=1)))
        self.assertEqual(['dispelled'], _waits(generator, _power(200, triggers='DIS')))
        self.assertEqual([None], _waits(generator, _power(200)))

    def test_one_effect_landing_on_the_cast_keeps_the_row_on_the_cast(self):
        generator = _scraper('generate_damage_spells')
        self.assertEqual([None], _waits(generator, _power(80), _power(15, triggers='D')))

    def test_a_trigger_no_token_reads_is_reported(self):
        generator = _scraper('generate_damage_spells')
        self.assertEqual([''], _waits(generator, _power(20, triggers='D')))


class TheShippedTableMarksTheWaitingBuffsTests(SimpleTestCase):

    def test_the_dofus2_buffs_that_wait(self):
        _in_version(self, 'dofus2')
        waiting = {spell_id: spell.waiting_buffs for spell_id, spell in _by_id('dofus2').items()
                   if getattr(spell, 'waiting_buffs', None)}
        self.assertEqual(WAITING, waiting)

    def test_each_marked_row_is_a_buff_row(self):
        _in_version(self, 'dofus2')
        by_id = _by_id('dofus2')
        for spell_id, rows in WAITING.items():
            digest = by_id[spell_id].get_effects_digest()
            self.assertTrue(digest.non_crit_dams)
            for ranks in (digest.non_crit_dams, digest.crit_dams):
                # No critical hit: each rank's critical list is empty
                for effects in filter(None, ranks or []):
                    for index in rows:
                        self.assertTrue(effects[index].element.startswith('buff'),
                                        (spell_id, index, effects[index].element))

    def test_gnaw_still_counts_its_power(self):
        _in_version(self, 'dofus2')
        gnaw = _by_id('dofus2')[GNAW]
        self.assertFalse(getattr(gnaw, 'waiting_buffs', None))
        self.assertTrue(Castable(gnaw, 0, False).buff_deltas(1))


class AWaitingBuffRaisesNoCastOfTheTurnTests(SimpleTestCase):

    def test_the_cast_adds_no_power_but_a_ticked_buff_does(self):
        _in_version(self, 'dofus2')
        golden_age = _by_id('dofus2')[GOLDEN_AGE]
        castable = Castable(golden_age, 0, False)
        self.assertEqual({}, castable.buff_deltas(1))
        self.assertEqual({'pow': 200}, castable.buff_deltas(1, in_force=True))
        self.assertEqual(200, buffs_in_force('Enutrof', 200, 'dofus2',
                                             {golden_age.name: 'n1'}).get('pow'))

    def test_a_spell_whose_only_row_waits_is_not_cast_for_the_turn(self):
        _in_version(self, 'dofus2')
        by_id = _by_id('dofus2')
        for char_class, spell_id in (('Feca', BASTION), ('Enutrof', GOLDEN_AGE),
                                     ('Enutrof', GOLDRUSH), ('Enutrof', LUCKY_TUNNEL)):
            with self.subTest(spell=by_id[spell_id].name):
                self.assertNotIn(spell_id, {castable.spell_id for castable
                                            in castable_spells(char_class, 200, 'dofus2')})


class TheSpellTableWritesTheWaitTests(SimpleTestCase):

    def test_the_digest_names_what_each_buff_waits_for(self):
        _in_version(self, 'dofus2')
        by_id = _by_id('dofus2')
        with translation.override('en'):
            self.assertEqual({'0': 'only if the target is unbewitched'},
                             _create_spell_web_digest(by_id[BASTION], 'dofus2')['waiting_buffs'])
            self.assertEqual({'0': 'on a later turn'},
                             _create_spell_web_digest(by_id[GOLDEN_AGE], 'dofus2')['waiting_buffs'])
        with translation.override('fr'):
            self.assertEqual({'0': 'seulement si la cible est désenvoûtée'},
                             _create_spell_web_digest(by_id[BASTION], 'dofus2')['waiting_buffs'])
