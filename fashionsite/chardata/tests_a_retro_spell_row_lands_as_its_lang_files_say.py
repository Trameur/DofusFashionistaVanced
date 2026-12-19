# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The defence generator reads the Dofus Retro lang rows, which carry no target mask: who each reaches, when, by what chance and with what value."""
from django.test import SimpleTestCase

from chardata.tests import itemscraper_module

HEAL, AP_GIVEN, AP_LOST, REDUCED, FIRE_STEAL, HP_PAID = 108, 111, 168, 105, 94, 89
INTELLIGENCE, VITALITY, PUNISHMENT, STATE, WEAKER, PLACES = 126, 125, 788, 950, 215, 181
EFFECTS = {
    HEAL: ('PDV rendus : #1 \u00e0 #2', 0, '+', False), AP_GIVEN: ('+#1 \u00e0 #2 PA', 1, '+', True),
    AP_LOST: ('-#1 \u00e0 -#2 PA', 1, '-', False), REDUCED: ('Dommages r\u00e9duits de #1 \u00e0 #2', 6, '+', False),
    FIRE_STEAL: ('Vole #1 \u00e0 #2 PDV (feu)', 0, '+', False),
    HP_PAID: ('Dommages : #1 \u00e0 #2 % de la vie du lanceur (neutre)', 0, '-', False),
    INTELLIGENCE: ('+#1 \u00e0 #2 en intelligence', 15, '+', True), VITALITY: ('+#1 \u00e0 #2 en vitalit\u00e9', 11, '+', True),
    PUNISHMENT: ('Ch\u00e2timent de #2 sur #3 tour', 0, '+', False), STATE: ('Etat #3', 71, '/', False),
    WEAKER: ("+#1 \u00e0 #2 % de faiblesse face \u00e0 la terre", 33, '-', False),
    PLACES: ('Invoque : #1', 0, '/', False),
}
FIRST = 9000000


def _generator():
    return itemscraper_module('generate_defense_spells')


def _row(effect_id, low=0, high=None, third=None, chance=0, turns=0, dice=None):
    tail = [chance, turns, third, high, low, effect_id]
    return [dice or '', True, ''] + tail if dice else [True, ''] + tail


def _level(rows, critical=None, zones=None, low=0, high=5, forbidden=(), needed=(), asks=1):
    level = [0, False, asks, list(forbidden), list(needed), zones or 'Pa' * (len(rows) + len(critical or ())), 0, 0, 0, 0,
             False, False, True, False, 100, 40, high, low, 3]
    return level + [critical, rows]


def _tables(text, *levels, **more):
    spell = {'n': 'Invented', 'd': text}
    spell.update(('l%d' % rank, level) for rank, level in enumerate(levels, 1))
    return {
        'spells': {'S': dict({str(FIRST + 1): spell}, **more)}, 'classes': {'G': {'8': {'s': [FIRST + 1]}}},
        'effects': {'EDMG': {'NF': 99, 'VF': FIRE_STEAL}, 'EHEL': {'N': HEAL}, 'E': {
            str(number): {'d': words, 'c': characteristic, 'o': sign, 'f': plain}
            for number, (words, characteristic, sign, plain) in EFFECTS.items()}},
        'states': {'ST': {'94': {'n': 'Insoignable'}, '1': {'n': 'Saoul'}}},
    }


class ARetroSpellRowLandsAsItsLangFilesSayTest(SimpleTestCase):

    def rows(self, level, text='', aim='self', key='effects'):
        """(kind, low, high, why it stays apart) of each row a cast of this level leads to."""
        generator = _generator()
        classes, spells = generator.retro_spell_rows.transformed(_tables(text, level))
        spell = classes['Iop']['spells'][0]
        walk = generator.Walk(generator.gds._build_spell_lookup(spells), generator.kinds_by_wording('retro'), spell,
                              spell['levels'][0], aim).run(spell['levels'][0], key)
        return [(row['kind'], row['min'], row['max'], row.get('apart')) for row in walk.rows]

    def whys(self, *args, **more):
        return [why for _kind, _low, _high, why in self.rows(*args, **more)]

    def test_a_heal_is_read_from_the_end_of_its_row_and_from_its_dice(self):
        for row in (_row(HEAL, 8, 11), _row(HEAL, 8, 11, dice='1d4+7')):
            with self.subTest(row=row):
                self.assertEqual([('heal', 8, 11, None)], self.rows(_level([row])))
        self.assertEqual([('heal', 20, 20, None)], self.rows(_level([_row(HEAL, 20)])))

    def test_the_normal_rows_come_last_and_the_critical_ones_before(self):
        level = _level([_row(HEAL, 8, 11)], critical=[_row(HEAL, 20)])
        self.assertEqual([('heal', 8, 11, None)], self.rows(level))
        self.assertEqual([('heal', 20, 20, None)], self.rows(level, key='critical_effects'))

    def test_a_heal_that_cannot_be_cast_on_the_caster_goes_to_an_ally(self):
        self.assertEqual(['ally'], self.whys(_level([_row(HEAL, 8)], low=1), aim='enemy'))

    def test_a_text_naming_an_ally_keeps_the_caster_out(self):
        for number in (HEAL, REDUCED):
            with self.subTest(effect_id=number):
                self.assertEqual([None], self.whys(_level([_row(number, 8)]), 'Rend des points de vie.'))
                self.assertEqual(['ally'], self.whys(_level([_row(number, 8)]), 'Soigne un alli\u00e9.'))

    def test_a_heal_beside_a_hit_an_hp_cost_or_another_heal_depends_on_the_fight(self):
        for beside in (FIRE_STEAL, HP_PAID, HEAL):
            with self.subTest(beside=beside):
                self.assertIn('condition', self.whys(_level([_row(HEAL, 8), _row(beside, 5)])))

    def test_a_steal_waits_for_its_share_and_one_that_costs_hp_depends_on_the_fight(self):
        self.assertEqual(['steal'], self.whys(_level([_row(FIRE_STEAL, 8)], low=1), aim='enemy'))
        self.assertEqual(['condition'], self.whys(_level([_row(FIRE_STEAL, 8), _row(HP_PAID, 5)], low=1), aim='enemy'))

    def test_a_heal_with_a_chance_or_a_duration_is_not_counted(self):
        self.assertEqual(['random'], self.whys(_level([_row(HEAL, 8, chance=50)])))
        self.assertEqual(['later'], self.whys(_level([_row(HEAL, 8, turns=4)])))
        self.assertEqual([None], self.whys(_level([_row(REDUCED, 8, turns=4)])))

    def test_a_weakness_is_for_an_enemy_and_a_reduction_for_the_caster(self):
        self.assertEqual([('resist_percent_lost', 10, 10, 'enemy')],
                         self.rows(_level([_row(WEAKER, 10, turns=3)]), aim='enemy'))
        self.assertEqual([('hit_reduction', 14, 14, None)], self.rows(_level([_row(REDUCED, 14, turns=3)])))

    def test_a_punishment_reads_the_text_of_the_effect_it_puts(self):
        self.assertEqual([('vitality_when_hurt', 200, 200, None)],
                         self.rows(_level([_row(PUNISHMENT, HEAL, 200, third=5, turns=5)])))

    def test_a_zone_per_row_is_asked_for(self):
        with self.assertRaises(SystemExit):
            self.rows(_level([_row(HEAL, 8)], zones='PaPa'))

    def test_the_states_a_level_asks_for_become_its_criterion(self):
        rows = _generator().retro_spell_rows
        self.assertEqual('HS=1&HS!94&HS!50', rows.criterion_of(_level([], needed=(1,), forbidden=(94, 50, 50))))

    def test_a_boost_the_caster_pays_hp_for_raises_nothing_and_its_vitality_is_still_listed(self):
        rows = _generator().retro_spell_rows
        effects = rows.Effects(_tables('')['effects'])
        for number, mask in ((INTELLIGENCE, rows.NOT_READ), (AP_GIVEN, rows.NOT_READ), (VITALITY, rows.CASTER)):
            with self.subTest(effect_id=number):
                self.assertEqual(mask, rows.who_it_reaches(number, [HP_PAID], effects, [], 0))
                self.assertEqual(rows.CASTER, rows.who_it_reaches(number, [], effects, [], 0))

    def test_rolled_ap_and_ap_taken_back_are_no_sure_ap(self):
        rows = _generator().retro_spell_rows
        effects = rows.Effects(_tables('')['effects'])
        for row, sure in ((_row(AP_GIVEN, 1), True), (_row(AP_GIVEN, 1, 2), False), (_row(AP_LOST, 1, 2), False)):
            with self.subTest(row=row):
                self.assertEqual(sure, not rows.effect_row(row, [], 'Pa', effects, [], 0)['random'])


class TheReadingOfTheRetroFilesStopsWhenTheyChangeTest(SimpleTestCase):

    def test_a_sentence_that_includes_the_caster_and_is_gone_stops_the_reading(self):
        rows = _generator().retro_spell_rows
        self.assertEqual([], rows.names_somebody_else(20, "Le lanceur ou un alli\u00e9 devient invincible."))
        with self.assertRaises(SystemExit):
            rows.names_somebody_else(20, 'Un alli\u00e9 devient invincible.')

    def test_an_effect_whose_sign_or_characteristic_moved_stops_the_reading(self):
        generator = _generator()
        rows, kinds = generator.retro_spell_rows, generator.kinds_by_wording('retro')
        tables = _tables('', _level([_row(REDUCED, 14)]))
        spells = rows.transformed(tables)[1]
        rows.check_signs(tables, spells, lambda row: kinds.get(generator.wording_of(row)))
        tables['effects']['E'][str(REDUCED)]['o'] = '-'
        with self.assertRaises(SystemExit):
            rows.check_signs(tables, spells, lambda row: kinds.get(generator.wording_of(row)))

    def test_the_unhealable_state_is_found_by_its_name_or_the_reading_stops(self):
        rows = _generator().retro_spell_rows
        tables = _tables('')
        self.assertEqual(frozenset((94,)), rows.incurable_states(tables))
        del tables['states']['ST']['94']
        with self.assertRaises(SystemExit):
            rows.incurable_states(tables)
