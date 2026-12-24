# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Bellaphone cast reads the Bellaura size the casts before it left: its damage, AP cost and buff at that size."""
import copy

from django.test import SimpleTestCase
from django.utils import translation

from chardata.management.commands import store_default_elements as defaults
from chardata.spell_combo import (_search_best_turn, ap_back_by_cast, castable_spells, counter_face,
                                  counter_holds, counter_views_by_cast, turn_counters)
from chardata.spell_reference import state_name
from chardata.spells_view import _with_counter_note

VERSIONS = ('dofus3', 'beta')
TOP_LEVEL = 200
COUNTER = 99001


def _generator():
    from chardata.tests import itemscraper_module
    return itemscraper_module('generate_damage_spells')


def _lookup():
    generator = _generator()
    mask = 'C,*Ct%d' % COUNTER
    return {
        COUNTER: {'ankama_id': COUNTER, 'levels': [
            {'grade': 1, 'effects': [{'effect_id': generator.COUNTER_INIT_EFFECT_ID,
                                      'dice': {'min': 2, 'max': 1}, 'target_mask': 'C',
                                      'triggers': 'I'}]},
            {'grade': 2, 'effects': [{'effect_id': 4071, 'dice': {'min': COUNTER}, 'value': 1,
                                      'target_mask': 'C', 'triggers': 'I'}]}]},
        99020: {'ankama_id': 99020, 'levels': [{'grade': 1, 'effects': [
            {'effect_id': 285, 'dice': {'min': 99030}, 'value': 1, 'target_mask': mask + '=1',
             'triggers': 'I'},
            {'effect_id': 296, 'dice': {'min': 99030}, 'value': 1, 'target_mask': mask + '>2',
             'triggers': 'I'}]}]},
        99030: {'ankama_id': 99030, 'levels': [{'grade': 1, 'effects': [
            {'effect_id': 792, 'dice': {'min': COUNTER, 'max': 2}, 'value': 999,
             'target_mask': mask + '<3', 'triggers': 'I'}]}]},
    }


def _castables(game_version, level=TOP_LEVEL):
    return castable_spells('Bellaphone', level, game_version)


def _stats(game_version, ap):
    gear = defaults.gear_line(game_version, TOP_LEVEL)
    return defaults.reference_stats(game_version, 'Bellaphone', 'str', gear, ap, TOP_LEVEL)


def _view_at(castable, value):
    return castable.counter_views[counter_face(castable.counter, value)]


def _step(castable):
    return castable.counter_moves[0][0]


def _without_the_counter(castable):
    kept = copy.copy(castable)
    kept.counter_moves = None
    vars(kept).pop('counter_views', None)
    return kept


class TheGeneratorReadsTheCounterFromTheGameDataTests(SimpleTestCase):

    def test_a_child_run_of_the_counter_spell_is_a_gated_step(self):
        lookup = _lookup()
        self.assertEqual([(str(COUNTER), 1, ((str(COUNTER), '<', '3'),))],
                         _generator()._counter_steps(99030, lookup[99030]['levels'][0], lookup))

    def test_ap_cost_rows_of_another_spell_give_the_cost_at_each_value(self):
        steps = _generator()._ap_steps_by_spell(_lookup())
        self.assertEqual([(-1, ((str(COUNTER), '=', '1'),)), (1, ((str(COUNTER), '>', '2'),))],
                         steps[99030])

    def test_the_spell_carries_its_faces_costs_and_steps(self):
        lookup = _lookup()
        gates = [(str(COUNTER), '=', '1'), (str(COUNTER), '=', '2')]
        self.assertEqual(
            {'id': COUNTER, 'start': 2,
             'faces': [((('=', 1),), [0]), ((('=', 2),), [1])],
             'ap': [((('=', 1),), -1), ((('>', 2),), 1)],
             'moves': [[(1, (('<', 3),))]]},
            _generator()._turn_counter(lookup[99030], gates, [], 1, lookup, {},
                                       [('earth', '10-12'), ('earth', '20-24')]))

    def test_faces_landing_the_same_rows_are_not_faces(self):
        lookup = _lookup()
        gates = [(str(COUNTER), '=', '1'), (str(COUNTER), '=', '2')]
        counter = _generator()._turn_counter(lookup[99030], gates, [], 1, lookup, {},
                                             [('earth', '10-12'), ('earth', '10-12')])
        self.assertNotIn('faces', counter)
        self.assertIn('moves', counter)


class TheShippedSpellsReadTheBellauraSizeTests(SimpleTestCase):

    def test_the_turn_carries_the_bellaura_size_from_its_start_value(self):
        for game_version in VERSIONS:
            with self.subTest(game_version=game_version):
                counters = turn_counters(_castables(game_version))
                self.assertEqual(1, len(counters))
                counter = next(iter(counters))
                self.assertEqual('Bellaura Size', state_name(game_version, 'Ct%d' % counter, 'en'))

    def test_a_cast_costs_the_ap_its_size_gives(self):
        for game_version in VERSIONS:
            readers = [castable for castable in _castables(game_version)
                       if (castable.counter or {}).get('ap')]
            self.assertTrue(readers)
            for castable in readers:
                start = castable.counter['start']
                with self.subTest(game_version=game_version, spell=castable.name):
                    self.assertEqual(castable.cost, _view_at(castable, start).cost)
                    for value in (start - 1, start + 1):
                        added = sum(step for gates, step in castable.counter['ap']
                                    if counter_holds(gates, value))
                        self.assertNotEqual(0, added)
                        self.assertEqual(castable.cost + added, _view_at(castable, value).cost)

    def test_a_buff_gives_the_value_of_its_size(self):
        for game_version in VERSIONS:
            readers = [castable for castable in _castables(game_version)
                       if (castable.counter or {}).get('buffs')]
            self.assertTrue(readers)
            for castable in readers:
                for gates, element, normal, _critical in castable.counter['buffs']:
                    value = gates[0][1]
                    raised = [buff for buff in _view_at(castable, value).buffs
                              if buff.element == element]
                    with self.subTest(game_version=game_version, spell=castable.name):
                        self.assertEqual([int(normal[-1])], [buff.min_dam for buff in raised])
                        self.assertGreater(raised[0].min_dam,
                                           max(buff.min_dam for buff in castable.buffs))

    def test_a_cast_at_a_size_with_no_buff_row_buffs_nothing(self):
        for game_version in VERSIONS:
            for castable in _castables(game_version):
                if not (castable.counter or {}).get('buffs'):
                    continue
                with self.subTest(game_version=game_version, spell=castable.name):
                    self.assertEqual([], _view_at(castable, castable.counter['start'] - 1).buffs)


class TheBestTurnCountsEachCastAtItsSizeTests(SimpleTestCase):

    def test_a_cast_that_shrinks_the_bellaura_makes_the_next_one_cheaper(self):
        for game_version in VERSIONS:
            castables = _castables(game_version)
            shrinking = next(castable for castable in castables
                             if (castable.counter or {}).get('ap') and castable.counter_moves
                             and _step(castable) < 0)
            growing = next(castable for castable in castables
                           if (castable.counter or {}).get('ap') and castable.counter_moves
                           and _step(castable) > 0)
            start = shrinking.counter['start']
            ap = shrinking.cost + _view_at(growing, start - 1).cost
            spells = [shrinking, growing]
            with self.subTest(game_version=game_version):
                _total, order = _search_best_turn(_stats(game_version, ap), spells, ap,
                                                  game_version=game_version,
                                                  caster_level=TOP_LEVEL)
                self.assertEqual(2, len(order))
                self.assertEqual(shrinking.name, order[0][0])
                (_first, _at), (second, at) = counter_views_by_cast(spells, order)
                self.assertEqual({shrinking.counter['id']: start - 1}, at)
                self.assertLess(second.cost, spells[[spell.name for spell in spells]
                                                    .index(order[1][0])].cost)
                _total, alone = _search_best_turn(
                    _stats(game_version, ap), [_without_the_counter(spell) for spell in spells], ap,
                    game_version=game_version, caster_level=TOP_LEVEL)
                self.assertEqual(1, len(alone))

    def test_a_buff_cast_after_the_bellaura_grows_gives_its_larger_value(self):
        for game_version in VERSIONS:
            castables = _castables(game_version)
            raising = next(castable for castable in castables
                           if castable.counter_moves and _step(castable) > 0
                           and not castable.alternatives and not castable.buffs)
            reader = next(castable for castable in castables
                          if (castable.counter or {}).get('buffs'))
            hitting = copy.copy(min((castable for castable in castables
                                     if castable.alternatives and not castable.counter),
                                    key=lambda castable: castable.cost))
            hitting.limit = 1
            spells = [reader, raising, hitting]
            ap = sum(spell.cost for spell in spells)
            grown = reader.counter['buffs'][0][0][0][1]
            with self.subTest(game_version=game_version):
                _total, order = _search_best_turn(_stats(game_version, ap), spells, ap,
                                                  game_version=game_version,
                                                  caster_level=TOP_LEVEL)
                names = [name for name, _damage in order]
                self.assertEqual(3, len(names))
                self.assertLess(names.index(raising.name), names.index(reader.name))
                self.assertLess(names.index(reader.name), names.index(hitting.name))
                as_cast = counter_views_by_cast(spells, order)
                self.assertEqual(grown, as_cast[names.index(reader.name)][1][reader.counter['id']])

    def test_the_casts_of_the_best_turn_fit_its_ap_at_their_sizes(self):
        for game_version in VERSIONS:
            castables = _castables(game_version)
            for ap in defaults.turn_aps(game_version, 'Bellaphone', 'str', TOP_LEVEL):
                _total, order = _search_best_turn(_stats(game_version, ap), castables, ap,
                                                  game_version=game_version,
                                                  caster_level=TOP_LEVEL)
                left = ap
                for (cast, _at), gained in zip(counter_views_by_cast(castables, order),
                                               ap_back_by_cast(castables, order)):
                    with self.subTest(game_version=game_version, ap=ap, cast=cast.name):
                        self.assertLessEqual(cast.cost, left)
                    left += gained - cast.cost


class ThePanelSaysTheSizeACastWasCountedAtTests(SimpleTestCase):

    def test_a_cast_at_another_size_that_changed_it_says_the_size(self):
        for game_version in VERSIONS:
            castable = next(castable for castable in _castables(game_version)
                            if (castable.counter or {}).get('ap'))
            counter, start = castable.counter['id'], castable.counter['start']
            for language in ('en', 'fr'):
                with translation.override(language), self.subTest(game_version=game_version,
                                                                   language=language):
                    note = _with_counter_note('', castable, {counter: start - 1}, game_version)
                    self.assertIn('%s = %d' % (state_name(game_version, 'Ct%d' % counter, language),
                                               start - 1), note)
                    self.assertEqual('', _with_counter_note('', castable, {counter: start},
                                                            game_version))
            with translation.override('en'):
                english = _with_counter_note('', castable, {counter: start - 1}, game_version)
            with translation.override('fr'):
                french = _with_counter_note('', castable, {counter: start - 1}, game_version)
            self.assertTrue(english.startswith('cast at '))
            self.assertNotIn('cast at', french)

    def test_a_cast_its_size_does_not_change_says_nothing(self):
        for game_version in VERSIONS:
            castable = next(castable for castable in _castables(game_version)
                            if castable.counter_moves and not castable.counter.get('faces')
                            and not castable.counter.get('ap')
                            and not castable.counter.get('buffs'))
            counter, start = castable.counter['id'], castable.counter['start']
            with self.subTest(game_version=game_version, spell=castable.name):
                self.assertEqual('', _with_counter_note('', castable, {counter: start + 1},
                                                        game_version))
