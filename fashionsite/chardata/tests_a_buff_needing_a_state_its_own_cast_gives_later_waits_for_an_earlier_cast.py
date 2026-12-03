# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A buff gated on a state that only a later row of its own cast puts on the same allies lands from an earlier cast only, never in the turn."""
from django.test import SimpleTestCase
from django.utils import translation

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import Castable, castable_spells
from chardata.spells_view import _CONDITIONAL_LABELS, _create_spell_web_digest

LOVING_ARROWS = 32618
CONTRIBUTION = 13701
ALLIES = 'c,h,m,d'
STATE = 7010

LABELS = {
    'en': 'only on the initial allied fighter and another allied fighter, when the spell is then cast '
          'on this other fighter',
    'fr': 'seulement sur le combattant allié initial et un autre combattant allié, quand le sort est '
          'ensuite lancé sur cet autre combattant',
    'es': 'solo en el luchador aliado inicial y otro luchador aliado, cuando el hechizo se lanza '
          'después a este otro luchador',
    'pt': 'apenas no combatente aliado inicial e em outro combatente aliado, quando o feitiço é '
          'lançado depois nesse outro combatente',
    'de': 'nur beim ursprünglichen verbündeten Kämpfer und einem anderen verbündeten Kämpfer, wenn '
          'der Zauber danach auf diesen anderen Kämpfer gewirkt wird',
}


def _generator():
    from chardata.tests import itemscraper_module
    return itemscraper_module('generate_damage_spells')


def _power(mask):
    return {'effect_id': 138, 'dice': {'min': 100, 'max': 0}, 'target_mask': mask, 'triggers': 'I',
            'duration': 2, 'delay': 0, 'order': 1,
            'effect_metadata': {'category': 0, 'characteristic': 25, 'bonus_type': 1,
                                'description': {'en': '#1{{~1~2 to }}#2 Power'}}}


def _state(mask=ALLIES, state=STATE, triggers='I'):
    return {'effect_id': 950, 'value': state, 'dice': {'min': 0, 'max': 0}, 'target_mask': mask,
            'triggers': triggers, 'duration': 1, 'delay': 0}


def _cast(triggers='I'):
    return {'effect_id': 1160, 'dice': {'min': 99102, 'max': 1}, 'target_mask': 'a',
            'triggers': triggers, 'duration': 0, 'delay': 0}


def _waits(*effects):
    generator = _generator()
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


class TheGeneratorReadsTheStateFromTheCastsOwnRowsTests(SimpleTestCase):

    def test_a_buff_before_the_row_giving_its_state_waits_for_an_earlier_cast(self):
        self.assertEqual(['initial_ally'], _waits(_power(ALLIES + ',E7010'), _state()))

    def test_a_buff_after_the_row_giving_its_state_lands_on_the_cast(self):
        self.assertEqual([None], _waits(_state(mask='a'), _power('a,E7010')))

    def test_a_state_given_on_other_fighters_or_later_or_by_another_spell_is_not_read(self):
        cases = {
            'state on other allies': (_power(ALLIES + ',E7010'), _state(mask='a')),
            'another state': (_power(ALLIES + ',E7010'), _state(state=7011)),
            'state at turn end': (_power(ALLIES + ',E7010'), _state(triggers='TE')),
            'no row gives it': (_power(ALLIES + ',E7010'),),
            'a spell cast before the buff may give it': (_cast(), _power(ALLIES + ',E7010'), _state()),
            'the caster': (_power('C,E7010'), _state(mask='C')),
            'enemies': (_power('A,E7010'), _state(mask='A')),
            'a forbidden state': (_power(ALLIES + ',e7010'), _state()),
        }
        for case, effects in cases.items():
            with self.subTest(case=case):
                self.assertEqual([None], _waits(*effects))

    def test_a_spell_cast_at_turn_end_before_the_buff_does_not_hide_the_wait(self):
        self.assertEqual(['initial_ally'], _waits(_cast(triggers='TE'), _power(ALLIES + ',E7010'), _state()))

    def test_the_token_has_a_label(self):
        self.assertIn(_generator().INITIAL_ALLY, _CONDITIONAL_LABELS)


class LovingArrowsRaisesNoCastOfTheTurnTests(SimpleTestCase):

    def test_only_loving_arrows_waits_for_an_earlier_cast_in_every_table(self):
        for version, expected in (('dofus3', {LOVING_ARROWS}), ('beta', {LOVING_ARROWS}), ('dofus2', set())):
            with self.subTest(version=version):
                _in_version(self, version)
                self.assertEqual(expected, {
                    spell_id for spell_id, spell in _by_id(version).items()
                    if 'initial_ally' in (getattr(spell, 'waiting_buffs', None) or {}).values()})

    def test_its_power_is_kept_on_the_page_but_not_cast_for_the_turn(self):
        for version in ('dofus3', 'beta'):
            with self.subTest(version=version):
                _in_version(self, version)
                spell = _by_id(version)[LOVING_ARROWS]
                self.assertEqual({0: 'initial_ally'}, spell.waiting_buffs)
                cast = Castable(spell, 0, False)
                self.assertEqual(['buff_pow'], [effect.element for effect in cast.every_buff])
                self.assertEqual({}, cast.buff_deltas(1))
                self.assertEqual({'pow': 100}, cast.buff_deltas(1, in_force=True))
                self.assertNotIn(LOVING_ARROWS, {castable.spell_id for castable
                                                 in castable_spells('Cra', 200, version)})

    def test_contribution_whose_own_cast_gives_its_state_first_keeps_its_power(self):
        for version in ('dofus3', 'beta', 'dofus2'):
            with self.subTest(version=version):
                _in_version(self, version)
                spell = _by_id(version)[CONTRIBUTION]
                self.assertFalse(getattr(spell, 'waiting_buffs', None))
                self.assertEqual({'pow': 150}, Castable(spell, 0, False).buff_deltas(1))

    def test_the_digest_names_the_wait_in_every_language(self):
        for version in ('dofus3', 'beta'):
            _in_version(self, version)
            spell = _by_id(version)[LOVING_ARROWS]
            for language, label in LABELS.items():
                with self.subTest(version=version, language=language), translation.override(language):
                    self.assertEqual({'0': label}, _create_spell_web_digest(spell, version)['waiting_buffs'])
