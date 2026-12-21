# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A mark riding a state on the target (Sticky Bomb) lands its hit when a later cast of the turn takes the state off, the spells doing so read from the client's rows."""
from types import SimpleNamespace
from unittest import mock

from django.core.cache import caches
from django.test import SimpleTestCase

from chardata import weight_tuning as tuning
from chardata.spell_combo import best_turn, castable_spells, same_turn, turn_tables
from chardata.tests import itemscraper_module
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta')
STICKY_BOMB, EXPLOBOMB, DETONATOR = 'Sticky Bomb', 'Explobomb', 'Detonator'
STATS = {'str': 300, 'int': 800, 'cha': 300, 'agi': 300, 'pow': 100, 'dam': 40, 'hp': 4000, 'ap': 11}

MARK, BUFF, BLAST, THROW, ACTIVATE, RING = 500, 501, 502, 503, 504, 505
STATE = 700
CLIENT_ONLY = 16


def _row(effect_id, mask, low=0, high=0, value=0, triggers='I', flags=0, param2=0):
    return {'effect_id': effect_id, 'dice': {'min': low, 'max': high}, 'value': value, 'triggers': triggers,
            'target_mask': mask, 'flags': flags, 'random': 0, 'zone': {'shape': 80, 'param1': 1, 'param2': param2}}


def _spell(spell_id, *rows):
    return {'ankama_id': spell_id, 'name_en': 'spell %d' % spell_id, 'level_requirements': [1],
            'description_fr': '', 'levels': [{'grade': 1, 'effects': list(rows)}]}


def _book(blast=(17, 19), given='A,e700', ring_only=False):
    shown = _row(2822, 'a,A', 17, 19, flags=CLIENT_ONLY)
    spells = [
        _spell(MARK, shown, _row(1160, 'A', BUFF, 1)),
        _spell(BUFF, _row(1160, 'A', BLAST, 1, triggers='EOFF%d' % STATE), _row(950, given, value=STATE)),
        _spell(BLAST, _row(2822, 'A', *blast)),
        _spell(THROW, _row(951, 'A', value=STATE, param2=1 if ring_only else 0)),
        _spell(ACTIVATE, _row(951, 'A', value=STATE, param2=1 if ring_only else 0)),
        _spell(RING, _row(951, 'A', value=STATE, param2=1)),
    ]
    reader = itemscraper_module('removal_marks')
    return reader.read({'Rogue': {MARK, THROW, ACTIVATE, RING}}, spells, 'dofus3', {'Rogue': {MARK, THROW, RING}},
                       {MARK: {0: 'trigger', 1: 'trigger'}}, {}, lambda spell, count: {'ap': [1] * count})


class TheGeneratorTests(SimpleTestCase):

    def test_a_hit_run_when_the_state_given_to_the_target_goes_off_is_a_mark(self):
        rogue = _book()['Rogue']
        self.assertEqual({MARK: {'trigger': 'trigger', 'rows': [0, 1], 'hits': 1}}, rogue['marks'])

    def test_the_casts_taking_the_state_off_the_target_set_it_off(self):
        rogue = _book()['Rogue']
        self.assertEqual({'trigger': {THROW: [1], ACTIVATE: [1]}}, rogue['removes'])
        self.assertEqual([ACTIVATE], [entry['spell_id'] for entry in rogue['casts']])

    def test_a_hit_the_card_does_not_preview_is_no_mark(self):
        self.assertEqual({}, _book(blast=(20, 22)))

    def test_a_state_given_to_someone_else_than_the_target_is_no_mark(self):
        self.assertEqual({}, _book(given='C'))

    def test_a_mark_no_cast_can_set_off_on_the_target_is_left_out(self):
        self.assertEqual({}, _book(ring_only=True))

    def test_sticky_bomb_is_set_off_by_the_bombs_and_the_activation_spells(self):
        for version in VERSIONS:
            marks, _hands, _elements = turn_tables(version, 'Rogue')
            self.assertEqual({13479}, set(marks['marks']), version)
            removers = set(marks['removes'][marks['marks'][13479]['trigger']])
            self.assertTrue({13444, 13435, 13436, 13491, 13432, 13470} <= removers, version)


def _stats(version):
    stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
    stats.update(STATS)
    return stats


class TheTurnTests(SimpleTestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.addCleanup(set_current_game_version, 'dofus3')

    def _turn(self, order, version='dofus3'):
        turn = same_turn(_stats(version), castable_spells('Rogue', 200, version), 30, [(name, 0) for name in order],
                         game_version=version)
        return turn and [round(damage, 6) for _name, damage in turn]

    def test_a_bomb_cast_after_it_lands_its_hit(self):
        for version in VERSIONS:
            for remover in (EXPLOBOMB, DETONATOR):
                with self.subTest(version=version, remover=remover):
                    (alone,) = self._turn([remover], version)
                    left, set_off = self._turn([STICKY_BOMB, remover], version)
                    self.assertEqual(0.0, left)
                    self.assertGreater(set_off, alone)

    def test_a_bomb_cast_before_it_leaves_it_waiting(self):
        (alone,) = self._turn([EXPLOBOMB])
        self.assertEqual([alone, 0.0], self._turn([EXPLOBOMB, STICKY_BOMB]))

    def test_alone_it_lands_nothing(self):
        self.assertEqual([0.0], self._turn([STICKY_BOMB]))

    def test_the_best_turn_throws_it_before_a_bomb_when_the_ap_allows_both(self):
        spells = [spell for spell in castable_spells('Rogue', 200, 'dofus3') if spell.name in (STICKY_BOMB, EXPLOBOMB)]
        alone, _order = best_turn(_stats('dofus3'), spells, 2, game_version='dofus3')
        total, order = best_turn(_stats('dofus3'), spells, 5, game_version='dofus3')
        self.assertEqual([STICKY_BOMB, EXPLOBOMB], [name for name, _damage in order])
        self.assertGreater(total, alone)


def _castable(spell_id, cost, alternatives=(), waiting=(), **more):
    return SimpleNamespace(spell_id=spell_id, cost=cost, plain_alternatives=[list(a) for a in alternatives],
                           alternatives=[], waiting_plain=list(waiting), **more)


class TheGateTests(SimpleTestCase):

    def _share(self, castables):
        reference = {'Cls': [{'id': 1, 'name': {'en': 'Hit'}, 'description': {'en': 'Inflicts Fire damage.'}}]}
        with mock.patch('chardata.spell_reference.get_spell_reference', return_value=reference), \
                mock.patch('chardata.spell_buffs.get_damage_spells_for_version', return_value={'Cls': []}), \
                mock.patch('chardata.spell_combo.castable_spells', return_value=castables):
            return tuning.visible_damage_share('Cls', 200, 'dofus3')

    def _mark(self):
        row = SimpleNamespace(min_dam=17, max_dam=19)
        return _castable(2, 3, waiting=[(row, 'trigger')] * 4, mark={'trigger': 'trigger', 'hits': 1})

    def test_a_mark_another_cast_sets_off_is_seen(self):
        hit = SimpleNamespace(min_dam=17, max_dam=19)
        bomb = _castable(1, 2, [[hit]], removes={'trigger': 1})
        self.assertEqual(1.0, self._share([bomb, self._mark()]))

    def test_a_mark_no_cast_sets_off_still_waits(self):
        hit = SimpleNamespace(min_dam=17, max_dam=19)
        self.assertLess(self._share([_castable(1, 2, [[hit]]), self._mark()]), 1.0)
