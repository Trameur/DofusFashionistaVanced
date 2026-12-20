# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Dofus 3 or beta buff whose effects all wait for a later turn or a trigger raises no cast of the turn."""
from django.test import SimpleTestCase
from django.utils import translation

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import Castable, buffs_in_force, castable_spells
from chardata.spells_view import _CONDITIONAL_LABELS, _DELAYED_LABELS, _create_spell_web_digest

VERSIONS = ('dofus3', 'beta')

GOLDEN_AGE = 13329
GOLDRUSH = 13342
LUCKY_TUNNEL = 14274
PRIDE = 14614
BASTION = 12995
AGITATION = 13143
SUBLIMATION = 13684
GNAW = 13803
LOVING_ARROWS = 32618
TRIBAL_PAINTBRUSH = 25866
INEBRIATION = 12826

REINFORCED_PROTECTION, PASTURELAND = 12997, 13013

WAITING = {
    GOLDEN_AGE: {0: 'later_turn'},
    GOLDRUSH: {0: 'later_turn'},
    LUCKY_TUNNEL: {0: 'later_turn'},
    PRIDE: {0: 'later_turn'},
    BASTION: {0: 'attacked_in_close_combat_or_dispelled'},
    AGITATION: {0: 'target_uses_mp'},
    SUBLIMATION: {0: 'earth_attack_suffered', 1: 'fire_attack_suffered',
                  2: 'water_attack_suffered', 3: 'air_attack_suffered'},
    LOVING_ARROWS: {0: 'initial_ally'},
    TRIBAL_PAINTBRUSH: {24: 'state'},
    INEBRIATION: {4: 'state'},
    REINFORCED_PROTECTION: {0: 'state', 1: 'state', 2: 'state', 3: 'state'},
    PASTURELAND: {1: 'in_the_aura'},
}

CASTERS = (('Feca', BASTION), ('Enutrof', GOLDEN_AGE), ('Enutrof', GOLDRUSH),
           ('Enutrof', LUCKY_TUNNEL), ('Eliotrope', PRIDE), ('Iop', AGITATION),
           ('Huppermage', SUBLIMATION))

LABELS = {
    BASTION: {
        'en': 'only if the target is attacked in close combat or unbewitched',
        'fr': 'seulement si la cible est attaquée en mêlée ou désenvoûtée',
        'es': 'solo si el objetivo es atacado cuerpo a cuerpo o desembrujado',
        'pt': 'apenas se o alvo for atacado no corpo a corpo ou desencantado',
        'de': 'nur wenn das Ziel im Nahkampf angegriffen oder entzaubert wird',
    },
    AGITATION: {
        'en': 'only when the target uses MP, for each MP used',
        'fr': 'seulement quand la cible utilise des PM, pour chaque PM utilisé',
        'es': 'solo cuando el objetivo utiliza PM, por cada PM utilizado',
        'pt': 'apenas quando o alvo utiliza PM, para cada PM utilizado',
        'de': 'nur wenn das Ziel BP verwendet, für jeden verwendeten BP',
    },
}

SUBLIMATION_FR = {
    '0': "seulement sur l'attaquant, quand la cible subit une attaque Terre",
    '1': "seulement sur l'attaquant, quand la cible subit une attaque Feu",
    '2': "seulement sur l'attaquant, quand la cible subit une attaque Eau",
    '3': "seulement sur l'attaquant, quand la cible subit une attaque Air",
}


def _generator():
    from chardata.tests import itemscraper_module
    return itemscraper_module('generate_damage_spells')


def _power(value, triggers='I', delay=0, characteristic=25, label='#1{{~1~2 to }}#2 Power'):
    return {'effect_id': 138, 'dice': {'min': value, 'max': 0}, 'target_mask': 'a',
            'triggers': triggers, 'duration': 1, 'delay': delay, 'order': 1, 'flags': 79,
            'effect_metadata': {'category': 0, 'characteristic': characteristic, 'bonus_type': 1,
                                'description': {'en': label}}}


def _waits(generator, *effects):
    spell = {'ankama_id': 99101, 'levels': [{'effects': list(effects), 'critical_effects': []}]}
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


class TheGeneratorReadsTheModernTriggersTests(SimpleTestCase):

    def test_every_version_reads_the_wait(self):
        self.assertEqual({'dofus3': True, 'beta': True, 'dofus2': True},
                         _generator().BUFFS_WAIT_FOR_THEIR_TRIGGER_BY_VERSION)

    def test_melee_or_dispel_and_mp_use_each_have_a_token(self):
        generator = _generator()
        self.assertEqual(['attacked_in_close_combat_or_dispelled'],
                         _waits(generator, _power(200, triggers='DIS|DM')))
        self.assertEqual(['attacked_in_close_combat_or_dispelled'],
                         _waits(generator, _power(200, triggers='DM|DIS')))
        self.assertEqual(['target_uses_mp'], _waits(generator, _power(20, triggers='CCMPARR')))

    def test_each_attack_element_has_its_own_token(self):
        generator = _generator()
        for code, token in (('DE', 'earth_attack_suffered'), ('DF', 'fire_attack_suffered'),
                            ('DW', 'water_attack_suffered'), ('DA', 'air_attack_suffered')):
            with self.subTest(trigger=code):
                self.assertEqual([token], _waits(generator, _power(50, triggers=code)))

    def test_every_token_a_buff_can_wait_for_has_a_label(self):
        generator = _generator()
        tokens = set(generator.BUFF_TRIGGERS.values()) | {
            generator.LATER_TURN, generator.INITIAL_ALLY, generator.IN_THE_AURA}
        self.assertEqual(set(), tokens - set(_CONDITIONAL_LABELS) - set(_DELAYED_LABELS))


class TheShippedTablesMarkTheWaitingBuffsTests(SimpleTestCase):

    def test_the_buffs_that_wait(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                _in_version(self, version)
                waiting = {spell_id: spell.waiting_buffs
                           for spell_id, spell in _by_id(version).items()
                           if getattr(spell, 'waiting_buffs', None)}
                self.assertEqual(WAITING, waiting)

    def test_each_marked_row_is_a_buff_row(self):
        for version in VERSIONS:
            _in_version(self, version)
            by_id = _by_id(version)
            for spell_id, rows in WAITING.items():
                digest = by_id[spell_id].get_effects_digest()
                for ranks in (digest.non_crit_dams, digest.crit_dams):
                    for effects in filter(None, ranks or []):
                        for index in rows:
                            self.assertTrue(effects[index].element.startswith('buff'),
                                            (version, spell_id, index))

    def test_gnaw_counts_what_its_cast_gives_and_not_what_each_wound_adds(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                _in_version(self, version)
                gnaw = _by_id(version)[GNAW]
                self.assertFalse(getattr(gnaw, 'waiting_buffs', None))
                self.assertEqual({'pow': 80, 'pshdam': 40}, Castable(gnaw, 0, False).buff_deltas(1))


class AWaitingBuffRaisesNoCastOfTheTurnTests(SimpleTestCase):

    def test_the_cast_adds_nothing_but_a_ticked_buff_does(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                _in_version(self, version)
                by_id = _by_id(version)
                bastion = Castable(by_id[BASTION], 2, False)
                self.assertEqual({}, bastion.buff_deltas(1))
                self.assertEqual({'pow': 200}, bastion.buff_deltas(1, in_force=True))
                sublimation = Castable(by_id[SUBLIMATION], 0, False)
                self.assertEqual({}, sublimation.buff_deltas(1))
                self.assertEqual({'str': 50, 'int': 50, 'cha': 50, 'agi': 50},
                                 sublimation.buff_deltas(1, in_force=True))
                self.assertEqual(150, buffs_in_force('Eliotrope', 200, version,
                                                     {by_id[PRIDE].name: 'n1'}).get('pow'))

    def test_a_spell_whose_only_rows_wait_is_not_cast_for_the_turn(self):
        for version in VERSIONS:
            _in_version(self, version)
            by_id = _by_id(version)
            for char_class, spell_id in CASTERS:
                with self.subTest(version=version, spell=by_id[spell_id].name):
                    self.assertNotIn(spell_id, {castable.spell_id for castable
                                                in castable_spells(char_class, 200, version)})


class TheSpellTableWritesTheWaitTests(SimpleTestCase):

    def test_the_digest_names_each_new_trigger_in_every_language(self):
        for version in VERSIONS:
            _in_version(self, version)
            by_id = _by_id(version)
            for spell_id, labels in LABELS.items():
                for language, label in labels.items():
                    with self.subTest(version=version, spell=spell_id, language=language), \
                            translation.override(language):
                        self.assertEqual({'0': label}, _create_spell_web_digest(
                            by_id[spell_id], version)['waiting_buffs'])

    def test_sublimation_names_the_element_of_each_row(self):
        _in_version(self, 'dofus3')
        with translation.override('fr'):
            self.assertEqual(SUBLIMATION_FR, _create_spell_web_digest(
                _by_id('dofus3')[SUBLIMATION], 'dofus3')['waiting_buffs'])

    def test_pride_waits_for_a_later_turn(self):
        _in_version(self, 'dofus3')
        with translation.override('en'):
            self.assertEqual({'0': 'on a later turn'}, _create_spell_web_digest(
                _by_id('dofus3')[PRIDE], 'dofus3')['waiting_buffs'])
