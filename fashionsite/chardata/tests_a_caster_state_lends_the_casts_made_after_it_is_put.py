# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On Dofus Touch what a caster state lends raises the casts of the turn from the one after it is put to the one that takes it off."""
from django.test import SimpleTestCase

from chardata.spell_combo import Castable, _search_best_turn, castable_spells, same_turn
from chardata.tests import itemscraper_module
from fashionistapulp.dofus_constants import Effects, Spell

STATE, ATTACHED = 5, 90
LENT = {STATE: {'final': 50}}
STATS = {'str': 0, 'int': 0, 'cha': 0, 'agi': 0, 'pow': 0, 'dam': 0, 'ch': 0, 'cridam': 0, 'hp': 1000,
         'earthdam': 0, 'firedam': 0, 'waterdam': 0, 'airdam': 0, 'neutdam': 0, 'perspedam': 0}


def _row(effect, value=0, mask='C', triggers='I', duration=0, child=0):
    return {'effectId': effect, 'diceNum': child, 'diceSide': 1, 'value': value, 'targetMask': mask,
            'triggers': triggers, 'duration': duration, 'delay': 0, 'random': 0}


PUTS = _row(950, STATE, 'C,e%d' % STATE, duration=-1, child=ATTACHED)
TAKES = _row(951, STATE)
LIFTS = _row(1171, 50, duration=1)
ENDS_WITH_THE_STATE = _row(406, ATTACHED, triggers='Eo%d' % STATE, duration=-1)


def _state_buffs(attached, puts=PUTS):
    """{state: what it lends} read from invented raw rows."""
    reader = itemscraper_module('get_spells_touch')
    rows = {1: ([puts], {}), 2: ([TAKES], {'statesRequired': [STATE]}), ATTACHED: (attached, {})}
    spells = {str(number): {'id': number, 'spellLevels': [number]} for number in rows}
    levels = {str(number): dict({'effects': effects, 'criticalEffect': []}, **fields)
              for number, (effects, fields) in rows.items()}
    return reader.state_buffs([spells['1'], spells['2']], spells, levels)


def _cast(name, cost, power=0, limit=1, **states):
    effects = Effects([['%d-%d' % (power, power)]] if power else [], None, ['earth'] if power else [])
    castable = Castable(Spell(name, [1], effects, casting={'ap': [cost], 'per_turn': [limit]}, spell_id=None,
                              caster_states={key: [[STATE]] for key in states}), 0, False)
    if 'gives' in states or 'flips' in states:
        castable.state_buffs = LENT
    return castable


def _turn(spells, ap):
    total, order = _search_best_turn(dict(STATS), spells, ap, game_version='touch')
    assert same_turn(dict(STATS), spells, ap, order, game_version='touch') == order
    return total, order


class TheReaderTakesWhatAStateLendsFromItsAttachedSpellTests(SimpleTestCase):

    def test_final_damage_lent_for_the_turn_and_lost_with_the_state_is_read(self):
        self.assertEqual({STATE: {'final': 50}}, _state_buffs([ENDS_WITH_THE_STATE, LIFTS]))

    def test_the_copy_only_the_card_shows_lends_nothing(self):
        self.assertEqual({}, _state_buffs([ENDS_WITH_THE_STATE, dict(LIFTS, isPreview=True)]))

    def test_a_state_with_nothing_attached_lends_nothing(self):
        self.assertEqual({}, _state_buffs([], dict(PUTS, diceNum=0)))

    def test_a_buff_no_rule_reads_stops_the_run(self):
        for row in (dict(LIFTS, duration=2), dict(LIFTS, targetMask='A'), dict(LIFTS, triggers='D'),
                    _row(118, 30, duration=1)):
            with self.subTest(row=row), self.assertRaisesRegex(SystemExit, 'no rule reads yet'):
                _state_buffs([ENDS_WITH_THE_STATE, row])

    def test_a_buff_that_outlives_the_state_stops_the_run(self):
        with self.assertRaisesRegex(SystemExit, 'once state 5 is left'):
            _state_buffs([LIFTS])


class ACastMadeInTheStateIsRaisedTests(SimpleTestCase):

    def test_the_cast_that_puts_the_state_is_not_raised_and_the_one_that_takes_it_off_is(self):
        total, order = _turn([_cast('Puts', 2, 100, forbids=1, gives=1), _cast('Takes', 2, 100, needs=1, takes=1),
                              _cast('Forbids', 2, 100, forbids=1)], 6)
        self.assertEqual({'Puts': 100.0, 'Takes': 150.0, 'Forbids': 100.0}, dict(order))
        self.assertEqual(350.0, total)

    def test_a_state_left_by_the_turn_before_raises_nothing(self):
        self.assertEqual((100.0, [('Needs', 100.0)]), _turn([_cast('Needs', 2, 100, needs=1)], 2))

    def test_a_cast_that_only_moves_the_state_is_made_when_what_it_lends_is_worth_its_ap(self):
        flips = _cast('Flips', 1, flips=1)
        strong, weak = _cast('Strong', 3, 300, needs=1), _cast('Weak', 1, 100)
        self.assertEqual((450.0, ['Flips', 'Strong']), self._names(_turn([flips, strong, weak], 4)))
        self.assertEqual((400.0, ['Strong', 'Weak']), self._names(
            _turn([flips, _cast('Strong', 3, 300, forbids=1), weak], 4)))

    def test_a_cast_of_ap_alone_is_kept_when_its_state_lends(self):
        flips = _cast('Flips', 1, limit=2, flips=1)
        flips.ap_steps = ((0, 1, False), (2, 0, False))
        total, names = self._names(_turn([flips, _cast('Needs', 2, 300, needs=1)], 3))
        self.assertEqual((450.0, ['Flips', 'Needs']), (total, names[:2]))

    def test_a_recast_after_the_state_is_left_and_put_again_is_raised_again(self):
        total, _order = _turn([_cast('Flips', 1, limit=2, flips=1), _cast('Takes', 2, 100, 2, needs=1, takes=1)], 6)
        self.assertEqual(300.0, total)

    @staticmethod
    def _names(turn):
        total, order = turn
        return total, sorted(name for name, _damage in order)


class DrunkLendsFinalDamageTests(SimpleTestCase):

    def test_every_spell_that_puts_drunk_lends_the_ten_percent_its_rows_give(self):
        for version in ('touch', 'touchbeta'):
            lending = {spell.spell_id: spell.state_buffs for spell in castable_spells('Pandawa', 200, version)
                       if getattr(spell, 'state_buffs', None)}
            with self.subTest(version=version):
                self.assertEqual({7001: {1: {'final': 10}}, 7017: {1: {'final': 10}}, 7023: {1: {'final': 10}},
                                  7049: {1: {'final': 10}}}, lending)

    def test_no_other_class_and_no_other_version_lends(self):
        for version, char_class in (('touch', 'Iop'), ('retro', 'Pandawa'), ('dofus2', 'Pandawa'),
                                    ('dofus3', 'Pandawa')):
            with self.subTest(version=version, char_class=char_class):
                self.assertFalse([spell.name for spell in castable_spells(char_class, 200, version)
                                  if getattr(spell, 'state_buffs', None)])
