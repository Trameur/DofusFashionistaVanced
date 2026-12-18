# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The defence generator reads the raw Touch spell tables as the Touch client does: masks, zones, casts run and effect signs."""
from unittest import mock

from django.test import SimpleTestCase

from chardata.tests import itemscraper_module

SHIELD, HEAL, SHARE, STATE, RUN, RUN_AS_TARGET, RUN_ONCE, POWER = 2849, 108, 1109, 950, 1160, 792, 2160, 138
COOLDOWN, REMOVES_AN_EFFECT, REMOVES_A_SPELL = 1045, 2945, 406
EFFECTS = {
    SHIELD: (0, 0, 0, '#1{~1~2 to }#2% of level to shield'), HEAL: (2, 0, 0, '#1{~1~2 to }#2 HP restored (Fire)'),
    SHARE: (0, 0, 0, 'Heal: #1{~1~2 to }#2% of max HP'), STATE: (0, 71, 0, '#3 state'),
    RUN: (0, 0, 0, '#1'), RUN_AS_TARGET: (0, 0, 0, '#1'), RUN_ONCE: (0, 0, 0, '#1'),
    POWER: (0, 17, 1, '#1{~1~2 to }#2 Power'), COOLDOWN: (3, 0, 0, '#1: #3 turns until recast'),
    REMOVES_AN_EFFECT: (0, 0, 0, ''), REMOVES_A_SPELL: (0, 0, 0, 'Dispels the effects of #3'),
}
FIRST = 9000000


def _generator():
    return itemscraper_module('generate_defense_spells')


def _row(effect_id, low=0, high=0, mask='a', zone='P', **more):
    row = {'effectId': effect_id, 'diceNum': low, 'diceSide': high, 'value': 0, 'targetMask': mask,
           'rawZone': zone, 'triggers': 'I', 'delay': 0, 'duration': 0, 'random': 0, 'order': 0,
           'isPreview': False}
    row.update(more)
    return row


def _level(rows, low=0, high=5, critical=(), **more):
    return dict({'minPlayerLevel': 1, 'apCost': 3, 'minRange': low, 'range': high, 'effects': list(rows),
                 'criticalEffect': list(critical), 'criticalHitProbability': 0, 'maxStack': -1,
                 'statesRequired': [], 'statesForbidden': []}, **more)


def _tables(*levels):
    return {
        ('Breeds', 'fr'): {'8': {'breedSpellsId': [FIRST + 1]}},
        ('Spells', 'fr'): {str(FIRST + place): {'nameId': 'Invented %d' % place, 'spellLevels': [place]}
                           for place in range(1, len(levels) + 1)},
        ('SpellLevels', 'fr'): {str(place): level for place, level in enumerate(levels, 1)},
        ('Effects', 'en'): {str(number): {'category': category, 'characteristic': characteristic,
                                          'bonusType': bonus, 'descriptionId': text}
                            for number, (category, characteristic, bonus, text) in EFFECTS.items()},
        ('SpellStates', 'fr'): {'76': {'nameId': 'Insoignable'}, '3': {'nameId': 'Saoul'}},
        ('SpellStates', 'en'): {'76': {'nameId': 'Unhealable'}, '3': {'nameId': '<b>Drunk</b>'}},
    }


class ATouchSpellRowLandsAsItsClientReadsItTest(SimpleTestCase):

    def rows(self, *levels, aim='self', states=(), key='effects'):
        """(kind, why it stays apart) of each row a cast of the first level leads to."""
        generator = _generator()
        kinds = generator.kinds_by_wording('touch')
        classes, spells = generator.touch_spell_rows.transformed(_tables(*levels), generator.plain_wording)
        spell = classes['Iop']['spells'][0]
        walk = generator.Walk(generator.gds._build_spell_lookup(spells), kinds, spell, spell['levels'][0], aim,
                              states).run(spell['levels'][0], key)
        return [(row['kind'], row.get('apart')) for row in walk.rows]

    def test_the_caster_is_hit_by_its_own_letters_and_by_no_other_ally_letter(self):
        for mask, apart in (('a', None), ('c', None), ('C', None), ('#a', None), ('h,x', 'ally'),
                            ('a,g', 'ally'), ('a,P', None), ('a,p', 'condition'), ('', None)):
            with self.subTest(mask=mask):
                self.assertEqual(('heal', apart), self.rows(_level([_row(HEAL, 5, 6, mask)]))[0])

    def test_a_row_for_a_creature_or_a_test_nothing_answers_stays_apart(self):
        for mask, apart in (('a,F3112', 'summon'), ('a,f3112', None), ('a,V50', 'life'), ('a,*E7', 'state'),
                            ('a,Au', 'condition'), ('a,b6', 'condition'), ('a,T', 'condition')):
            with self.subTest(mask=mask):
                self.assertEqual([('heal', apart)], self.rows(_level([_row(HEAL, 5, 6, mask)])))

    def test_a_row_masked_c_reaches_the_caster_from_a_cast_on_an_enemy(self):
        for mask, apart in (('C', None), ('a', 'ally')):
            with self.subTest(mask=mask):
                self.assertEqual([('shield_percent_level', apart)],
                                 self.rows(_level([_row(SHIELD, 100, 0, mask)], low=1), aim='enemy'))

    def test_a_spell_run_on_an_enemy_shields_the_caster_only_when_the_caster_runs_it(self):
        child = _level([_row(SHIELD, 200, 0, 'C', 'A')])
        for effect_id, apart in ((RUN, None), (RUN_ONCE, None), (RUN_AS_TARGET, 'whose')):
            with self.subTest(effect_id=effect_id):
                self.assertEqual([('shield_percent_level', apart)], self.rows(
                    _level([_row(effect_id, FIRST + 2, 1, 'H,M')], low=1), child, aim='enemy'))

    def test_the_allies_of_a_spell_an_enemy_runs_are_not_the_caster(self):
        child = _level([_row(SHARE, 10, 0, 'a', 'a')])
        self.assertEqual([('heal_percent_max_hp', 'whose')], self.rows(
            _level([_row(RUN_AS_TARGET, FIRST + 2, 1, 'A')], low=1), child, aim='enemy'))

    def test_a_row_for_monsters_alone_does_not_land_on_an_enemy_player(self):
        child = _level([_row(SHIELD, 300, 0, 'C', 'A')])
        for mask, apart in (('H', None), ('M', 'condition'), ('I,S', 'condition')):
            with self.subTest(mask=mask):
                self.assertEqual([('shield_percent_level', apart)], self.rows(
                    _level([_row(RUN, FIRST + 2, 1, mask)], low=1), child, aim='enemy'))

    def test_a_level_with_critical_rows_alone_plays_them_when_another_spell_runs_it(self):
        child = _level([], critical=[_row(SHIELD, 150, 0, 'C')])
        self.assertEqual([('shield_percent_level', None)],
                         self.rows(_level([_row(RUN, FIRST + 2, 1, 'C')]), child))

    def test_rows_are_played_in_their_order_and_not_as_the_table_lists_them(self):
        child = _level([_row(HEAL, 5, 6, 'C,E7')])
        run = _row(RUN, FIRST + 2, 1, 'C', order=2)
        gives = _row(STATE, mask='C', value=7, order=1)
        self.assertEqual([('heal', None)], self.rows(_level([run, gives]), child))

    def test_a_preview_row_is_never_counted(self):
        self.assertEqual([('heal', 'shown')], self.rows(_level([_row(HEAL, 5, 6, 'a', isPreview=True)])))


    def test_a_shield_the_first_hit_takes_off_stays_apart(self):
        off = dict(triggers='D|DTE|MD', duration=1)
        own = _row(REMOVES_A_SPELL, value=FIRST + 1, **off)
        for taken_off, apart in (
                (_row(REMOVES_AN_EFFECT, **off), 'next_hit'), (_row(REMOVES_AN_EFFECT, mask='a,e9', **off), 'next_hit'),
                (own, 'next_hit'), (dict(own, value=FIRST + 2), None), (dict(own, triggers='PD'), None),
                (dict(own, triggers='I|D'), None), (dict(own, targetMask='A'), None),
                (_row(STATE, value=7, **off), None)):
            with self.subTest(row=taken_off):
                rows = self.rows(_level([taken_off, _row(SHIELD, 100), _row(HEAL, 5, 6)]))
                self.assertEqual([('shield_percent_level', apart), ('heal', None)], rows)

    def test_a_shield_is_apart_only_for_a_hit_row_of_its_own_level(self):
        child = _level([_row(REMOVES_AN_EFFECT, mask='C', triggers='D')])
        self.assertEqual([('shield_percent_level', None)], self.rows(
            _level([_row(RUN, FIRST + 2, 1, 'C'), _row(SHIELD, 100)]), child))

    def test_a_heal_asking_for_lost_hp_counts_and_a_shield_or_a_lower_share_does_not(self):
        for effect_id, mask, apart in ((HEAL, 'a,V100', None), (HEAL, 'a,V50', 'life'), (HEAL, 'a,v100', 'life'),
                                       (SHIELD, 'a,V100', 'life')):
            with self.subTest(effect_id=effect_id, mask=mask):
                self.assertEqual([apart], [why for _kind, why in self.rows(_level([_row(effect_id, 5, 6, mask)]))])


class TheStepsOfATurnFollowTheRowsOfItsSpellsTest(SimpleTestCase):

    def steps(self, wanted, *rows, aim='self'):
        """What the wanted steps of an invented spell with a shield and these rows carry."""
        generator = _generator()
        classes, spells = generator.touch_spell_rows.transformed(
            _tables(_level([_row(SHIELD, 100, mask='C'), *rows], low=int(aim == 'enemy'))), generator.plain_wording)
        with mock.patch.object(generator, 'check_wordings'):
            found = generator.build(classes, spells, 'touch', 'x', frozenset(), {3: 'Drunk'})[0]
        return [arg for entry in found['classes']['Iop'] for part in entry['parts']
                for _mine, _theirs, op, arg in part if op == wanted]

    def test_a_cooldown_put_on_the_caster_locks_the_spell_it_names(self):
        self.assertEqual([77], self.steps('lock', _row(COOLDOWN, 77, mask='C', value=1)))
        self.assertEqual([77], self.steps('lock', _row(COOLDOWN, 77, mask='C', value=2), aim='enemy'))

    def test_a_shield_the_first_hit_takes_off_is_no_step_of_the_turn(self):
        self.assertEqual([], self.steps('row', _row(REMOVES_AN_EFFECT, mask='C', triggers='D')))
        self.assertEqual(['shield_percent_level'],
                         [row['kind'] for row in self.steps('row', _row(REMOVES_AN_EFFECT, mask='C', triggers='PD'))])

    def test_a_cooldown_of_no_turn_or_put_on_an_enemy_locks_nothing(self):
        self.assertEqual([], self.steps('lock', _row(COOLDOWN, 77, mask='C', value=0)))
        self.assertEqual([], self.steps('lock', _row(COOLDOWN, 77, mask='A', value=1), aim='enemy'))
        self.assertEqual([], self.steps('lock', _row(COOLDOWN, 77, mask='C', value=1, triggers='TB')))


class TheTouchTablesAreReadWholeTest(SimpleTestCase):

    def test_required_and_forbidden_states_open_a_level_as_a_criterion_does(self):
        generator = _generator()
        level = _level([], statesRequired=[99], statesForbidden=[3, 4])
        self.assertEqual([(frozenset((99,)), frozenset((3, 4)))],
                         generator.criterion_states(generator.touch_spell_rows.criterion_of(level)))

    def test_power_raises_the_stat_a_steal_reads(self):
        generator = _generator()
        _classes, spells = generator.touch_spell_rows.transformed(
            _tables(_level([_row(POWER, 100)])), generator.plain_wording)
        self.assertEqual('pow', generator.raised_stat(spells[0]['levels'][0]['effects'][0], None))

    def test_a_kind_read_from_a_text_of_another_category_stops_the_generator(self):
        generator = _generator()
        rows, kinds = generator.touch_spell_rows, generator.kinds_by_wording('touch')
        tables = _tables(_level([]))
        rows.check_signs(tables, kinds, generator.plain_wording, set(EFFECTS))
        tables['Effects', 'en'][str(HEAL)]['category'] = 0
        with self.assertRaisesRegex(SystemExit, '%s reads as heal' % HEAL):
            rows.check_signs(tables, kinds, generator.plain_wording, set(EFFECTS))

    def test_every_kind_worded_for_touch_has_its_signs(self):
        generator = _generator()
        for version in generator.TOUCH_VERSIONS:
            self.assertEqual(set(generator.touch_spell_rows.SIGNS), set(generator.WORDINGS_BY_VERSION[version]))

    def test_the_state_that_stops_heals_is_found_by_its_name_or_stops_the_generator(self):
        rows = _generator().touch_spell_rows
        tables = _tables(_level([]))
        self.assertEqual(frozenset((76,)), rows.incurable_states(tables))
        self.assertEqual({76: 'Unhealable', 3: 'Drunk'}, rows.state_names(tables))
        del tables['SpellStates', 'fr']['76']
        with self.assertRaises(SystemExit):
            rows.incurable_states(tables)

    def test_a_heal_or_shield_effect_touch_shares_with_no_kind_never_enters_the_total(self):
        generator = _generator()
        kinds = generator.kinds_by_wording('touch')
        for text in ('#1 to #2% of hp to shield', 'splash healing (#1% of damage inflicted)',
                     'shield splash (#1% of damage inflicted)'):
            with self.subTest(text=text):
                self.assertNotIn(kinds[text], generator.TURN_KINDS)
