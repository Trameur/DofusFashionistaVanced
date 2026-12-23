# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Every class spell effect ends as damage, as a defensive row or in the report, and a class whose spells protect the caster gets a turn."""
import hashlib
import itertools
import json
import os
import random
import re
import tempfile
from unittest import mock

from django.test import SimpleTestCase

from chardata import defense_turn
from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import best_turn, castable_spells
from chardata.spell_reference import get_spell_reference
from fashionistapulp import dofus_constants
from fashionistapulp.game_versions import main_game

REPORTS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                       'itemscraper', 'defense_report')
STATS = {'str': 310, 'int': 290, 'cha': 300, 'agi': 280, 'heals': 31, 'ch': 13, 'hp': 3411,
         'pow': 90, 'dam': 20, 'cridam': 10, 'perspedam': 0, 'perweadam': 0, 'earthdam': 0,
         'firedam': 0, 'waterdam': 0, 'airdam': 0, 'neutdam': 0, 'final': 0, 'range': 2}
LEVEL = 200
FIRST = 9000000
SPEAKS_OF_A_HEAL_OR_SHIELD = re.compile(r'\bheal|\bshield', re.I)
SPARES_THE_CASTER = re.compile(r'\bheals? do(?:es)? not affect the caster', re.I)
# Class whose spells speak of a heal or shield and land none on the caster in a turn of its own:
# why each of the rows stays apart
# Every other class has a turn: the records of these versions source the share a steal heals
_MODERN = {'Feca': set()}
_TOUCH = {'Feca': {'next_hit', 'ally'}, 'Sram': set(), 'Xelor': {'ally', 'shown'}}
# The heal of Ecaflip that is in no group turns into a loss one time in two
_RETRO = {'Ecaflip': {None, 'condition', 'random', 'enemy'}, 'Feca': set(), 'Osamodas': {'ally'}, 'Pandawa': set(),
          'Sadida': {'later', 'enemy'}}
WITHOUT_A_TURN = {'dofus3': _MODERN, 'beta': _MODERN, 'dofus2': _MODERN,
                  'touch': _TOUCH, 'touchbeta': _TOUCH, 'retro': _RETRO, 'retrobeta': _RETRO}
# Run by 23801 and not in the spells.json of 2.73.3.14 itself
ABSENT_FROM_THE_FILES = {'dofus2': [30610]}
WORDINGS = {'heal': '#1{{~1~2 to }}#2 Fire heals', 'shield': '#1{{~1~2 to }}#2% of level to shield',
            'share': 'Heal: #1{{~1~2 to }}#2% of max HP', 'damage': '#1{{~1~2 to }}#2 Fire damage',
            'steal': '#1{{~1~2 to }}#2 Fire steal', 'state': '#3 state', 'run': '#1'}

RAISES_INTELLIGENCE = {'effect_metadata': {'category': 0, 'characteristic': 15, 'bonus_type': 1,
                                           'description': {'en': '#1{{~1~2 to }}#2 Intelligence'}}}


def _generator():
    from chardata.tests import itemscraper_module
    return itemscraper_module('generate_defense_spells')


def _report(version):
    with open(os.path.join(REPORTS, '%s.json' % version), encoding='utf-8') as handle:
        return json.load(handle)


def _effect(wording, low=0, high=0, mask='a', effect_id=1, triggers='I', category=0, **more):
    effect = {'effect_id': effect_id, 'dice': {'min': low, 'max': high}, 'target_mask': mask,
              'triggers': triggers, 'delay': 0, 'random': 0, 'duration': 0, 'flags': 79, 'value': 0,
              'zone': {'shape': 80, 'param1': 1, 'param2': 0},
              'effect_metadata': {'category': category, 'characteristic': 0,
                                  'description': {'en': WORDINGS.get(wording, wording)}}}
    effect.update(more)
    return effect


def _level(effects, low=0, high=5, criterion='', **more):
    return dict({'grade': 1, 'min_player_level': 1, 'ap_cost': 3, 'range': {'min': low, 'max': high},
                 'effects': effects, 'critical_effects': [], 'states_criterion': criterion}, **more)


class TheGeneratedReportLeavesNothingOutTest(SimpleTestCase):

    def test_every_row_is_counted_on_exactly_one_side(self):
        for version in defense_turn.VERSIONS:
            report = _report(version)
            with self.subTest(version=version):
                self.assertGreater(report['rows'], 4500 if main_game(version) == 'retro' else 10000)
                self.assertEqual(report['rows'], sum(report['classified'].values()))
                self.assertEqual(report['classified']['unclassified'],
                                 sum(entry['rows'] for entry in report['unclassified']))
                self.assertEqual(report['classified']['defensive'],
                                 sum(report['defensive_kinds'].values()))
                self.assertEqual(ABSENT_FROM_THE_FILES.get(version, []),
                                 report['spells_run_but_absent_from_the_files'])

    def test_no_reported_text_names_a_defence(self):
        generator = _generator()
        for version in defense_turn.VERSIONS:
            named = [entry['text'] for entry in _report(version)['unclassified']
                     if generator.NAMES_A_DEFENCE.search(entry['text'])
                     and entry['text'] not in generator.NAMES_NO_DEFENCE]
            with self.subTest(version=version):
                self.assertEqual([], named)

    def test_a_defence_worded_in_a_way_no_kind_covers_stops_the_generator(self):
        generator = _generator()
        kinds = generator.kinds_by_wording('dofus3')
        for text in ('Shields #1 to #2 allies', 'Halves the damage received', 'Heals everything'):
            with self.subTest(text=text), self.assertRaises(SystemExit):
                generator.classify(_effect(text), kinds, {})
        self.assertEqual(generator.UNCLASSIFIED, generator.classify(_effect('#3 state'), kinds, {})[0])

    def test_a_wording_gone_from_the_client_stops_the_generator(self):
        generator = _generator()
        wordings = set(generator.kinds_by_wording('beta'))
        generator.check_wordings('beta', wordings)
        with self.assertRaises(SystemExit):
            generator.check_wordings('beta', wordings - {'#1 to #2 shield'})


class ARowLandsWhereItsMaskSaysTest(SimpleTestCase):

    def rows(self, level, spells=(), aim='self', states=(), marks=()):
        generator = _generator()
        kinds = generator.kinds_by_wording('dofus3')
        walk = generator.Walk({spell['ankama_id']: spell for spell in spells}, kinds,
                              {'ankama_id': 1, 'levels': [level]}, level, aim, states, marks).run(
                                  level, 'effects')
        return [(row['kind'], row.get('apart')) for row in walk.rows]

    def test_an_ally_mask_never_lands_on_the_caster(self):
        self.assertEqual([('heal', 'ally')], self.rows(_level([_effect('heal', 5, 6, 'g')])))
        self.assertEqual([('heal', None)], self.rows(_level([_effect('heal', 5, 6, 'a')])))

    def test_an_enemy_mask_never_lands_on_the_caster(self):
        for aim in ('self', 'enemy'):
            with self.subTest(aim=aim):
                self.assertEqual([('shield_percent_level', 'enemy')],
                                 self.rows(_level([_effect('shield', 100, 0, 'A')]), aim=aim))

    def test_the_lower_case_c_is_the_caster_where_the_zone_holds_it(self):
        for mask in ('c', 'l,m,c', 'c,A'):
            with self.subTest(mask=mask):
                rows = self.rows(_level([_effect('shield', 450, 0, mask)]))
                self.assertIn(('shield_percent_level', None), rows)
        self.assertEqual([('shield_percent_level', 'ally')],
                         self.rows(_level([_effect('shield', 450, 0, 'l,m,c')]), aim='enemy'))
        self.assertEqual([('shield_percent_level', 'ally')],
                         self.rows(_level([_effect('shield', 450, 0, 'l,m')])))
        generator = _generator()
        for mask, shown in (('c', True), ('C', True), ('g', False)):
            with self.subTest(mask=mask):
                self.assertEqual(shown, generator.shown_on_the_caster(
                    _level([_effect('shield', 450, 0, mask)]), generator.kinds_by_wording('dofus3')))

    def test_a_zone_around_the_caster_hits_one_enemy(self):
        child = {'ankama_id': 2, 'levels': [_level([_effect('shield', 75, 0, 'a', zone={'shape': 97})])]}
        for zone, reason in (({'shape': 67, 'param1': 2, 'param2': 0}, None),
                             ({'shape': 80, 'param1': 1, 'param2': 0}, 'enemy')):
            level = _level([_effect('run', 2, 1, 'A', 1160, zone=zone)])
            with self.subTest(shape=chr(zone['shape'])):
                self.assertEqual(('shield_percent_level', reason), self.rows(level, [child])[0])

    def test_a_shield_read_on_a_marked_enemy_lands_once_the_mark_stands(self):
        child = {'ankama_id': 2, 'levels': [_level([_effect('shield', 150, 0, 'C')])]}
        level = _level([_effect('shield', 150, 0, 'C', flags=95), _effect('run', 2, 1, 'A,E290', 1160)], low=1)
        self.assertIn(('shield_percent_level', 'state'), self.rows(level, [child], aim='enemy'))
        self.assertEqual([('shield_percent_level', None)],
                         self.rows(level, [child], aim='enemy', marks=(290,)))

    def test_the_rows_of_a_level_read_the_states_it_starts_with(self):
        given = _effect('state', 0, 0, 'C,e7', 950, value=7, duration=1)
        self.assertEqual([('heal', None)], self.rows(_level([given, _effect('heal', 5, 6, 'C,e7')])))
        self.assertEqual([('heal', 'state')], self.rows(_level([given, _effect('heal', 5, 6, 'C,E7')])))
        child = {'ankama_id': 2, 'levels': [_level([_effect('heal', 5, 6, 'C,E7')])]}
        self.assertEqual([('heal', None)],
                         self.rows(_level([given, _effect('run', 2, 1, 'C', 1160)]), [child]))

    def test_the_card_lands_a_state_bound_row_only_when_it_shows_that_one_amount(self):
        card, gated = _effect('share', 10, 0, 'a', flags=95), _effect('share', 10, 0, 'a,*E5176')
        landed, held_back = [('heal_percent_max_hp', None)], [('heal_percent_max_hp', 'state')]
        self.assertEqual(landed, self.rows(_level([card, gated])))
        self.assertEqual(held_back, self.rows(_level([gated])))
        for other in (_effect('share', 5, 0, 'a', flags=95), _effect('share', 10, 0, 'g')):
            with self.subTest(mask=other['target_mask']):
                self.assertNotIn(landed[0], self.rows(_level([card, other, gated])))
        self.assertNotIn(landed[0], self.rows(_level([card, gated, _effect('share', 20, 0, 'a,*E5177')])))

    def test_a_criterion_reads_every_alternative_or_none(self):
        read = _generator().criterion_states
        state = lambda *found: frozenset(found)
        self.assertEqual([(state(), state())], read(''))
        self.assertEqual([(state(515), state()), (state(517), state())], read('HS=515|HS=517'))
        self.assertEqual([(state(3360), state(3378)), (state(3589), state(3378))],
                         read('(HS=3360|HS=3589)&HS!3378'))
        for text in ('HS=515|PL>100', '(HS=515', 'HS=515)'):
            with self.subTest(text=text):
                self.assertIsNone(read(text))
        generator = _generator()
        level = _level([_effect('heal', 5, 6, 'a')], criterion='HS=515|PL>100')
        cast = generator.Cast({}, generator.kinds_by_wording('dofus3'),
                              {'ankama_id': 1, 'levels': [level]}, level, 'self')
        self.assertEqual(['condition'], [row['apart'] for row in cast.at()['normal'][0]])

    def test_a_later_triggered_random_or_state_bound_row_is_kept_apart(self):
        for more, reason in (({'delay': 1}, 'later'), ({'triggers': 'TB'}, 'later'),
                             ({'triggers': 'D'}, 'trigger'), ({'random': 50}, 'random'),
                             ({'target_mask': 'C,*E96'}, 'state'), ({'target_mask': 'C,v50'}, 'life')):
            with self.subTest(more=more):
                self.assertEqual([('heal', reason)],
                                 self.rows(_level([_effect('heal', 5, 6, **more)])))
        held = _level([_effect('heal', 5, 6, 'C,*E96')])
        self.assertEqual([('heal', None)], self.rows(held, states=(96,)))

    def test_a_row_of_a_spell_the_cast_runs_is_read_and_a_placed_one_waits(self):
        child = {'ankama_id': 2, 'levels': [_level([_effect('shield', 80, 0, 'a')])]}
        for effect_id, reason in ((1160, None), (401, 'later')):
            level = _level([_effect('run', 2, 1, 'a', effect_id)])
            with self.subTest(effect_id=effect_id):
                self.assertEqual([('shield_percent_level', reason)], self.rows(level, [child]))

    def test_what_a_spell_cast_by_a_summon_does_to_its_caster_is_the_summons(self):
        heal = _effect('share', 100, mask='C')
        boosted = {'ankama_id': 8, 'levels': [_level([heal])]}
        for effect_id, why in ((792, 'summon'), (2792, 'summon'), (1160, 'condition')):
            helper = {'ankama_id': 7, 'levels': [_level([
                _effect('run', 8, 1, mask='a,F3958', effect_id=effect_id, zone={'shape': 97, 'param1': 0, 'param2': 0}),
                heal])]}
            run = _level([_effect('run', 7, 1, mask='a,T', effect_id=2160)], per_turn=1)
            with self.subTest(effect=effect_id):
                self.assertEqual([why, 'condition'], [why for _kind, why in self.rows(run, [helper, boosted])])

    def test_a_heal_that_names_a_summon_is_the_summons_unless_it_names_the_caster_too(self):
        for mask, why in (('a,F3958', 'summon'), ('C,a,F3958', 'condition')):
            helper = {'ankama_id': 7, 'levels': [_level([_effect('share', 40, mask=mask)])]}
            run = _level([_effect('run', 7, 1, mask='C,T', effect_id=1160)], per_turn=1)
            with self.subTest(mask=mask):
                self.assertEqual([('heal_percent_max_hp', why)], self.rows(run, [helper]))

    def test_what_a_summon_steals_goes_to_the_summon(self):
        steal = _effect('steal', 9, 11, 'A', 94, category=2)
        bite = {'ankama_id': 8, 'levels': [_level([steal])]}
        for effect_id, why in ((792, 'summon'), (1160, 'ally')):
            run = _level([_effect('run', 8, 1, mask='a,P,F5865', effect_id=effect_id)])
            with self.subTest(effect=effect_id):
                self.assertEqual([('steal', why)], self.rows(run, [bite], aim='enemy'))

    def test_a_heal_the_card_shows_and_no_row_lands_is_kept_apart(self):
        self.assertEqual([('heal_percent_max_hp', 'shown')],
                         self.rows(_level([_effect('share', 4, 0, 'a', 1109, flags=95)])))

    def test_a_steal_is_damage_listed_apart(self):
        steal = _effect('steal', 9, 11, 'A', 94, category=2)
        generator = _generator()
        self.assertEqual(generator.DAMAGE,
                         generator.classify(steal, generator.kinds_by_wording('dofus3'), {})[0])
        self.assertEqual([('steal', 'steal')], self.rows(_level([steal]), aim='enemy'))


class TheTurnFollowsTheEffectsOfTheSpellsTest(SimpleTestCase):

    def built(self, *spells, run=(), **options):
        generator = _generator()
        with mock.patch.multiple(generator, check_wordings=mock.DEFAULT, **options):
            return generator.build({'Iop': {'spells': spells}}, (*spells, *run), 'dofus3', 'x', frozenset(),
                                   {1: 'Drunk'})[0]

    def entries(self, *spells):
        return self.built(*spells)['classes']['Iop']

    def whole_turn(self, *spells, ap=12, **options):
        found = self.built(*spells, **options)
        with mock.patch.object(defense_turn, '_generated', return_value=found):
            return defense_turn.best_defensive_turn(STATS, 'Iop', LEVEL, 'dofus3', ap)

    def turn(self, *spells, **options):
        turn = self.whole_turn(*spells, **options)
        return turn['hp'], turn['shield']

    def spell(self, number, *effects, **level):
        return {'ankama_id': FIRST + number, 'name_en': 'Invented %d' % number,
                'levels': [_level(list(effects), max_cast_per_turn=1, **level)]}

    def test_a_shield_counts_every_card_it_reads_past_six(self):
        reader = self.spell(1, *[_effect('shield', 100 + state, 0, 'C,E%d' % state) for state in range(1, 10)])
        givers = [self.spell(10 + state, _effect('state', 0, 0, 'C', 950, value=state, duration=1))
                  for state in range(1, 10)]
        self.assertEqual((0, 2 * (107 + 108 + 109)), self.turn(reader, *givers))

    def test_a_boost_the_damage_tables_keep_whoever_it_lands_on_raises_no_heal(self):
        def without_boosts(*args, **kwargs):
            found = castable_spells(*args, **kwargs)
            for castable in found:
                castable.buffs = []
            return found

        for version, char_class in (('dofus3', 'Osamodas'), ('beta', 'Osamodas'), ('dofus2', 'Huppermage')):
            boosted = [castable.name for castable in castable_spells(char_class, LEVEL, version) if castable.buffs]
            turn = defense_turn.best_defensive_turn(STATS, char_class, LEVEL, version, 12)
            with mock.patch.object(defense_turn, 'castable_spells', without_boosts):
                bare = defense_turn.best_defensive_turn(STATS, char_class, LEVEL, version, 12)
            with self.subTest(version=version, char_class=char_class):
                self.assertTrue(boosted)
                self.assertGreater(turn['hp'], 0)
                self.assertEqual((bare['hp'], bare['shield']), (turn['hp'], turn['shield']))

    def test_a_boost_counts_only_at_the_aim_its_mask_lands_on_the_caster(self):
        heal = self.spell(1, _effect('heal', 20, 20, 'C'))
        plain = self.turn(heal)[0]
        self.assertGreater(plain, 0)
        for mask, criterion, raised in (('C', 0, True), ('a', 0, True), ('g', 0, False), ('A', 0, False),
                                        ('a', 1, False)):
            giver = self.spell(2, _effect('raise', 200, 0, mask, 118, duration=2, **RAISES_INTELLIGENCE), low=criterion)
            with self.subTest(mask=mask, low=criterion):
                self.assertEqual(raised, self.turn(heal, giver)[0] > plain)

    def test_a_raise_of_the_base_heals_adds_to_the_roll_of_the_spell_it_names(self):
        boosted, other = (self.spell(number, _effect('heal', 20, 20, 'C')) for number in (1, 2))
        plain = self.turn(boosted)[0]
        self.assertEqual(plain, self.turn(other)[0])
        for mask, raised in (('C', True), ('a', True), ('g', False), ('A', False)):
            giver = self.spell(3, _effect('#1: +#3 base heals', FIRST + 1, 0, mask, 2935, value=10, duration=3))
            dearer = self.spell(1, _effect('heal', 30 if raised else 20, 0, 'C'))
            with self.subTest(mask=mask):
                self.assertEqual(self.turn(dearer), self.turn(boosted, giver))
                self.assertEqual(plain, self.turn(other, giver)[0])

    def test_a_cast_that_gives_ap_back_to_its_caster_pays_for_another(self):
        shield = self.spell(1, _effect('shield', 100, 0, 'C'), ap_cost=5)
        for effect_id, mask, more, gained in (
                (111, 'C', {'duration': 1}, 2), (120, 'C', {}, 2), (120, 'a', {}, 2), (120, 'g', {}, 0), (120, 'A', {}, 0),
                (111, 'C', {'duration': 1, 'delay': 1}, 0), (120, 'C', {'random': 50}, 0), (120, 'C,T', {}, 0),
                (120, 'C,E9', {}, 0), (120, 'C,e9', {}, 2)):
            giver = self.spell(2, _effect('gives', 2, 0, mask, effect_id, **more), ap_cost=1)
            with self.subTest(effect_id=effect_id, mask=mask, more=more):
                turn = self.whole_turn(shield, giver, ap=4)
                self.assertEqual((100 * gained, gained), (turn['shield'], turn['ap_back']))

    def test_a_boost_on_the_caster_counts_inside_a_spell_run_on_the_enemy(self):
        heal = self.spell(1, _effect('heal', 20, 20, 'C'))
        plain = self.turn(heal)[0]
        for mask, raised in (('C', True), ('g', False), ('A', False)):
            child = {'ankama_id': FIRST + 8, 'name_en': 'Run',
                     'levels': [_level([_effect('raise', 200, 0, mask, 118, duration=2, **RAISES_INTELLIGENCE)])]}
            giver = self.spell(2, _effect('run', FIRST + 8, 1, 'A', 1160), low=1)
            with self.subTest(mask=mask):
                self.assertEqual(raised, self.turn(heal, giver, run=(child,))[0] > plain)

    def test_the_turn_names_the_steps_it_leaves_out_and_no_other(self):
        heal = self.spell(1, _effect('heal', 20, 20, 'C'))
        steps = [self.spell(number, _effect('state', 0, 0, 'C' + asked, 950, value=number, duration=1))
                 for number, asked in ((2, ''), (3, ',E2'))]
        near, far = (self.spell(number, _effect('raise', 200, 0, 'C,E%d' % asked, 118, duration=2, **RAISES_INTELLIGENCE))
                     for number, asked in ((4, 2), (5, 3)))
        for most, cut in ((2, [FIRST + 5]), (3, [])):
            left_out = self.whole_turn(heal, *steps, near, far, MOST_CASTS_FOLLOWED=most)['not_counted']
            with self.subTest(most=most):
                for why in ('boosts_out_of_reach', 'steps_past_the_casts_followed'):
                    self.assertEqual(cut, [found['spell_id'] for found in left_out.get(why, [])])

    def test_a_random_draw_counts_nothing_and_the_turn_names_its_spell(self):
        sure = self.spell(1, _effect('shield', 100, 0, 'C'))
        drawn = self.spell(2, _effect('shield', 300, 0, 'C', random=50), _effect('shield', 900, 0, 'C', random=50))
        turn = self.whole_turn(sure, drawn)
        self.assertEqual(200, turn['shield'])
        self.assertEqual([{'spell': 'Invented 2', 'spell_id': FIRST + 2}], turn['not_counted']['by_chance'])
        self.assertEqual([], self.whole_turn(sure)['not_counted']['by_chance'])

    def test_ap_given_back_on_a_test_nothing_answers_is_named(self):
        shield = self.spell(1, _effect('shield', 100, 0, 'C'))
        giver = self.spell(2, _effect('gives', 2, 0, 'C,T', 120))
        self.assertEqual([FIRST + 2], [found['spell_id'] for found in
                                       self.whole_turn(shield, giver)['not_counted']['ap_on_condition']])

    def test_no_spell_is_cast_once_a_row_put_it_on_cooldown_for_the_turn(self):
        low = self.spell(3, _effect('shield', 100, 0, 'C'), criterion='HS=1')
        high = self.spell(4, _effect('shield', 300, 0, 'C'), criterion='HS=2')
        for mask, value, more, shield in (('C', 1, {}, 600), ('C', 2, {}, 600), ('a', 1, {}, 600), ('C', 0, {}, 800),
                                          ('g', 1, {}, 800), ('C,E9', 1, {}, 800), ('C', 1, {'triggers': 'TB'}, 800),
                                          ('C', 1, {'flags': _generator().gds.CLIENT_ONLY_FLAG}, 800)):
            stances = [self.spell(
                number, _effect('', 0, 0, 'C', 951, value=other), _effect('state', 0, 0, 'C', 950, value=number, duration=1),
                _effect('#1: cooldown set to #3', FIRST + other, 0, mask, 1045, value=value, **more), ap_cost=1, high=0)
                for number, other in ((1, 2), (2, 1))]
            with self.subTest(mask=mask, value=value, more=more):
                self.assertEqual((0, shield), self.turn(*stances, low, high))

    def test_a_hole_in_the_files_stops_the_generator(self):
        generator = _generator()
        sound = self.spell(1, _effect('shield', 100, 0, 'C'))
        self.assertTrue(self.built(sound)['classes'])
        with self.assertRaisesRegex(SystemExit, 'no spell'):
            self.built()
        with self.assertRaisesRegex(SystemExit, 'without a level'):
            self.built(sound, dict(self.spell(2), levels=[]))
        with self.assertRaisesRegex(SystemExit, str(FIRST + 7)):
            self.built(sound, self.spell(2, _effect('run', FIRST + 7, 1, 'C', 1160)))
        with mock.patch.object(generator, 'check_wordings'), self.assertRaisesRegex(SystemExit, 'no state has a name'):
            generator.build({'Iop': {'spells': [sound]}}, [sound], 'dofus3', 'x', frozenset(), {})
        classes = {name: {'spells': [sound]} for name in generator.gds.CHARACTER_CLASSES if name != 'Cra'}
        with mock.patch.object(generator.gds, 'load_json', return_value=classes), \
                self.assertRaisesRegex(SystemExit, 'Cra'):
            generator.read_version('dofus3', generator.ROOT, 'x')

    def test_a_cast_that_removes_a_spells_effects_takes_its_shield_off(self):
        shield = self.spell(1, _effect('shield', 200, 0, 'C', duration=2),
                            _effect('state', 0, 0, 'C', 950, value=7, duration=1))
        for number, left in ((FIRST + 1, 500), (FIRST + 9, 900)):
            stripper = self.spell(2, _effect('strip', 0, 0, 'C', 406, value=number),
                                  _effect('shield', 250, 0, 'C', duration=2), criterion='HS=7')
            with self.subTest(number=number):
                self.assertEqual((0, left), self.turn(shield, stripper))

    def test_a_script_lands_what_the_walk_of_the_rows_lands(self):
        generator = _generator()
        kinds = generator.kinds_by_wording('dofus3')
        draw = random.Random(20261217)
        landed = 0
        for case in range(250):
            def effects(count):
                for _row in range(count):
                    tests = ''.join(draw.choice(('', '', ',E%d', ',e%d', ',*E%d', ',*e%d')).replace(
                        '%d', str(draw.randint(1, 4))) for _test in range(2))
                    mask = draw.choice(('C', 'a', 'A', 'g', 'c', 'a,A')) + tests
                    yield draw.choice((
                        lambda: _effect('shield', draw.randint(1, 99), 0, mask),
                        lambda: _effect('heal', draw.randint(1, 99), 0, mask),
                        lambda: _effect('state', 0, 0, mask, 950, value=draw.randint(1, 4), duration=draw.randint(0, 2)),
                        lambda: _effect('state', 0, 0, mask, 951, value=draw.randint(1, 4)),
                        lambda: _effect('run', draw.choice((2, 3)), 1, mask, 1160)))()
            child = {'ankama_id': 2, 'levels': [_level(list(effects(3)))]}
            other = {'ankama_id': 3, 'levels': [_level(list(effects(3)))]}
            spell = {'ankama_id': 1, 'levels': [_level(list(effects(4)))]}
            spells = {found['ankama_id']: found for found in (spell, child, other)}
            sources = generator.Sources(spells, kinds, [spell])
            for aim in ('self', 'enemy'):
                cast = generator.Cast(spells, kinds, spell, spell['levels'][0], aim, None, sources)
                scripts = generator.Scripts(spells, kinds, sources, generator.stats_read([cast]))
                first = [scripts.of(cast, 'normal')]
                places, parts = scripts.written(first)
                built = defense_turn.Aim(json.loads(json.dumps(parts)), [places[first[0]]])
                for held in itertools.product((False, True), repeat=4):
                    states = frozenset(state for state, stands in zip(range(1, 5), held) if stands)
                    marks = frozenset(draw.sample(range(1, 5), 2))
                    rows, _walk = cast.at(states, marks)['normal']
                    expected = sorted((row['kind'], row['min']) for row in rows if not row.get('apart'))
                    landed += len(expected)
                    self.assertEqual(expected, sorted((row['kind'], row['min']) for row, _anew in
                                                      built.at(states, marks).faces[0]), case)
        self.assertGreater(landed, 500)

    def test_a_state_no_cast_gives_from_nothing_is_marked_as_the_fights_own(self):
        sober, drunk = (self.spell(number, _effect('state', 0, 0, 'C,E%d' % held, 950, value=given, duration=2))
                        for number, held, given in ((1, 2, 1), (2, 1, 2)))
        shield = self.spell(3, _effect('shield', 100, 0, 'C'), criterion='HS=2')
        found = {entry['spell_id']: entry.get('begins_in') for entry in self.entries(sober, drunk, shield)}
        self.assertEqual([2], found[FIRST + 3])
        free = self.spell(2, _effect('state', 0, 0, 'C', 950, value=2, duration=2))
        found = {entry['spell_id']: entry.get('begins_in') for entry in self.entries(sober, free, shield)}
        self.assertIsNone(found[FIRST + 3])

    def test_the_states_the_client_marks_internal_get_no_name(self):
        self.assertEqual({'1': 'Drunk'}, _generator().named_states(
            {1: 'Drunk', 2: '[!] Mot de Jouvence rang 3', 4: 'Sober'}, {1, 2, 3}))


class TheRowsFollowTheVersionServedTest(SimpleTestCase):

    def test_the_rows_and_the_report_carry_the_tag_the_site_serves(self):
        generator = _generator()
        for version in defense_turn.VERSIONS:
            with self.subTest(version=version):
                served = generator._tag_of(version)
                self.assertEqual(served, defense_turn._generated(version)['tag'])
                self.assertEqual(served, _report(version)['tag'])

    def test_the_update_of_each_version_rebuilds_its_rows(self):
        root = os.path.dirname(os.path.dirname(REPORTS))
        for script in ('update_data_touch.py', 'update_data_retro.py'):
            with self.subTest(script=script), open(os.path.join(root, script), encoding='utf-8') as handle:
                self.assertRegex(handle.read(), r'"itemscraper\.generate_defense_spells", "--game-version", key,')
        for script, version in (('update_data.py', 'dofus3'), ('update_data_beta.py', 'beta'),
                                ('update_data_dofus2.py', 'dofus2')):
            with open(os.path.join(root, script), encoding='utf-8') as handle:
                step = re.findall(r'"itemscraper\.generate_defense_spells",\s*"--game-version", "(\w+)", '
                                  r'"--tag", version', handle.read())
            with self.subTest(script=script):
                self.assertEqual([version], step)


class TheDamageModulesStayAsTheyAreTest(SimpleTestCase):

    def test_a_run_of_the_generator_writes_only_its_rows_and_its_report(self):
        generator = _generator()
        folder = os.path.dirname(dofus_constants.__file__)
        modules = [os.path.join(folder, name) for name in sorted(os.listdir(folder))
                   if name.startswith('dofus_constants') and name.endswith('.py')]

        def digests():
            out = {}
            for path in modules:
                with open(path, 'rb') as handle:
                    out[path] = hashlib.sha256(handle.read()).hexdigest()
            return out

        before = digests()
        self.assertGreaterEqual(len(before), 3)
        level = _level([_effect('heal', 5, 6, 'a')])
        spell = {'ankama_id': 2, 'name': {'en': 'Invented'}, 'levels': [level]}
        with tempfile.TemporaryDirectory() as out, \
                mock.patch.object(generator, 'check_wordings'), \
                mock.patch.object(generator, 'incurable_states', return_value=frozenset()), \
                mock.patch.object(generator.gds, 'AP_GAIN_FROM_THE_CARD'), \
                mock.patch.object(generator, 'state_names', return_value={1: 'Drunk'}), \
                mock.patch.object(generator.gds, 'load_json', side_effect=[
                    {name: {'spells': [spell]} for name in generator.gds.CHARACTER_CLASSES}, [spell]]):
            from pathlib import Path
            generator.main(['--out', os.path.join(out, 'rows'), '--report', os.path.join(out, 'report')])
            written = sorted(str(path.relative_to(out)).replace(os.sep, '/')
                             for path in Path(out).rglob('*.json'))
        self.assertEqual(['report/dofus3.json', 'rows/dofus3.json'], written)
        self.assertEqual(before, digests())

    def test_a_defensive_turn_changes_no_damage_turn(self):
        for version in defense_turn.VERSIONS:
            for char_class in ('Eniripsa', 'Iop', 'Sram' if main_game(version) in ('touch', 'retro') else 'Forgelance'):
                turns = []
                for _run in range(2):
                    spells = castable_spells(char_class, LEVEL, version)
                    turns.append(best_turn(dict(STATS), tuple(spells) + (), 11, game_version=version,
                                           caster_level=LEVEL))
                    defense_turn.best_defensive_turn(STATS, char_class, LEVEL, version, 11)
                with self.subTest(version=version, char_class=char_class):
                    self.assertEqual(turns[0], turns[1])
                    self.assertGreater(turns[0][0], 0)


class TheLocksOfTheClassSpellsTest(SimpleTestCase):

    def test_a_mask_cast_over_another_locks_the_two_spells_of_the_mask_it_takes_off(self):
        intrepid, tireless, psychopath = 13386, 13409, 13388
        for version in defense_turn.VERSIONS:
            if main_game(version) in ('touch', 'retro'):
                continue
            casts = {cast.spell_id: cast for cast in defense_turn._class_casts('Masqueraider', LEVEL, version)}
            worn, = casts[intrepid].defence['self'].at(frozenset(), frozenset()).gives & (
                casts[tireless].defence['self'].at(frozenset(), frozenset()).gives)
            for states, locked in (((), set()), ((worn,), {intrepid, tireless})):
                with self.subTest(version=version, states=states):
                    self.assertEqual(locked, casts[psychopath].defence['self'].at(
                        frozenset(states), frozenset()).locks)

    def test_no_damage_turn_holds_a_spell_and_another_one_that_locks_it(self):
        """A pair the engine itself bars, through a caster state one puts on and the other forbids, is held by no turn."""
        for version in defense_turn.VERSIONS:
            locks = {(char_class, entry['spell_id'], arg)
                     for char_class, entries in defense_turn.defense_rows(version).items() for entry in entries
                     for part in entry['parts'] for _mine, _theirs, op, arg in part if op == 'lock'}
            self.assertEqual(main_game(version) != 'retro', bool(locks), version)
            for char_class in {char_class for char_class, _by, _spell in locks}:
                for level in range(10, LEVEL + 1, 10):
                    casts = {cast.spell_id: cast for cast in castable_spells(char_class, level, version)}
                    reached = [(by, spell) for found, by, spell in locks if found == char_class
                               and by in casts and spell in casts]
                    with self.subTest(version=version, char_class=char_class, level=level):
                        self.assertEqual([], [(by, spell) for by, spell in reached
                                              if (by != spell or casts[spell].limit != 1)
                                              and not casts[by].gives_states & casts[spell].forbids_states])


class AClassThatProtectsItselfGetsATurnTest(SimpleTestCase):

    def test_every_class_whose_spells_speak_of_a_heal_or_shield_gets_a_turn_or_says_why(self):
        for version in defense_turn.VERSIONS:
            expected = WITHOUT_A_TURN[version]
            rows = defense_turn.defense_rows(version)
            speaking = {char_class for char_class, spells in get_spell_reference(version).items()
                        if char_class != 'default' and any(
                            SPEAKS_OF_A_HEAL_OR_SHIELD.search(spell['description'].get('en') or '')
                            for spell in spells)}
            self.assertGreaterEqual(len(speaking), {'touch': 16, 'retro': 6}.get(main_game(version), 18))
            without = {}
            for char_class in sorted(speaking):
                turn = defense_turn.best_defensive_turn(STATS, char_class, LEVEL, version, 12)
                if turn['hp'] + turn['shield'] > 0:
                    continue
                without[char_class] = {
                    row.get('apart') for entry in rows.get(char_class, [])
                    for faces in entry['rows'][-1].values() for row in faces.get('normal') or []
                    if row['kind'].startswith(('heal', 'shield'))
                    and row['kind'] != 'heals_received'}
            with self.subTest(version=version):
                self.assertEqual(expected, without)

    def test_a_bound_that_forgets_the_boosts_raised_finds_the_turn_of_the_wider_bound(self):
        prepared = defense_turn.Tally.bound

        def wider(tally, spells, casts):
            prepared(tally, spells, casts)
            tally.few = False
        for char_class in defense_turn.defense_rows('dofus3'):
            with self.subTest(char_class=char_class):
                found = defense_turn.best_defensive_turn(STATS, char_class, LEVEL, 'dofus3', 9)
                with mock.patch.object(defense_turn.Tally, 'bound', wider):
                    self.assertEqual(defense_turn.best_defensive_turn(STATS, char_class, LEVEL, 'dofus3', 9), found)

    def test_the_turn_of_a_huppermage_is_found_in_a_few_thousand_casts(self):
        played = defense_turn.Tally.outcomes
        for version in ('dofus3', 'beta', 'dofus2'):
            with self.subTest(version=version), mock.patch.object(
                    defense_turn.Tally, 'outcomes', autospec=True, side_effect=played) as casts:
                defense_turn.best_defensive_turn(STATS, 'Huppermage', LEVEL, version, 12)
                self.assertLess(casts.call_count, 8000)

    def test_a_spell_whose_text_spares_the_caster_never_heals_it(self):
        for version in ('dofus3', 'beta'):
            spared = {spell['id'] for spells in get_spell_reference(version).values() for spell in spells
                      if SPARES_THE_CASTER.search(spell['description'].get('en') or '')}
            entries = [entry for found in defense_turn.defense_rows(version).values()
                       for entry in found if entry['spell_id'] in spared]
            self.assertGreaterEqual(len(entries), 4)
            for entry in entries:
                with self.subTest(version=version, spell=entry['name']):
                    self.assertEqual([], [row for faces in entry['rows'][-1].values()
                                          for row in faces.get('normal') or []
                                          if row['kind'] in defense_turn.HEALS
                                          and not row.get('apart')])

    def test_the_rows_name_the_levels_and_casting_of_the_damage_tables(self):
        for version in defense_turn.VERSIONS:
            for char_class, entries in defense_turn.defense_rows(version).items():
                known = {spell.spell_id: spell for spell in
                         get_damage_spells_for_version(version).get(char_class, [])}
                for entry in entries:
                    spell = known.get(entry['spell_id'])
                    if spell is None:
                        continue
                    with self.subTest(version=version, spell=entry['name']):
                        self.assertEqual((spell.name, list(spell.level_req), spell.casting['ap']),
                                         (entry['name'], entry['levels'], entry['casting']['ap']))
