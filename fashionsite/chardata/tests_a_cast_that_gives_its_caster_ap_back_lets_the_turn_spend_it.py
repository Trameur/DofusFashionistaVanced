# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A cast that gives its caster AP back at once, its target standing in the Bellaura, lets the same turn spend that AP."""
from unittest import mock

from django.test import SimpleTestCase
from django.utils import translation

from chardata.management.commands import store_default_elements as defaults
from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import _search_best_turn, ap_back, ap_back_by_cast, castable_spells
from chardata.spell_reference import reference_by_spell_id
from chardata.spells_view import _with_ap_back_note

VERSIONS = ('dofus3', 'beta')
TOP_LEVEL = 200
OWNER = 99100
CHILD = 99101
SENTENCE = 'augmente aussi les pa du lanceur'


def _generator():
    from chardata.tests import itemscraper_module
    return itemscraper_module('generate_damage_spells')


def _owner(description=SENTENCE, cost=3):
    return {'ankama_id': OWNER, 'description_fr': description, 'levels': [
        {'grade': 1, 'ap_cost': cost, 'effects': [
            {'effect_id': 792, 'dice': {'min': CHILD, 'max': 3}, 'value': 999,
             'target_mask': 'C', 'triggers': 'I'}]}]}


def _lookup(mask='C,*E7425', gain=1, stack=1):
    return {CHILD: {'ankama_id': CHILD, 'levels': [
        {'grade': 3, 'max_stack': stack, 'effects': [
            {'effect_id': 111, 'dice': {'min': gain, 'max': 0}, 'target_mask': mask,
             'triggers': 'I', 'duration': 2}]}]}}


def _read(owner, lookup):
    generator = _generator()
    with mock.patch.object(generator, 'AP_GAIN_FROM_THE_CARD', {OWNER: SENTENCE}):
        return generator._ap_gain(owner, lookup)


def _card_entries():
    return sorted(_generator()._MODERN_AP_GAIN_FROM_THE_CARD.items())


def _gainers(game_version, level=TOP_LEVEL):
    return [castable for castable in castable_spells('Bellaphone', level, game_version)
            if (castable.spell.casting or {}).get('ap_gain')]


def _gain(castable):
    return castable.spell.casting['ap_gain'][-1]


def _stats(game_version, ap):
    gear = defaults.gear_line(game_version, TOP_LEVEL)
    return defaults.reference_stats(game_version, 'Bellaphone', 'str', gear, ap, TOP_LEVEL)


class TheGeneratorReadsTheApACastGivesBackTests(SimpleTestCase):

    def test_the_ap_row_of_the_spell_cast_on_the_caster_is_the_gain(self):
        self.assertEqual(([1], [1]), _read(_owner(), _lookup()))

    def test_a_gain_with_no_limit_of_casts_is_read_as_such(self):
        self.assertEqual(([1], [0]), _read(_owner(), _lookup(stack=-1)))

    def test_a_card_without_its_sentence_stops_the_generator(self):
        with self.assertRaises(SystemExit):
            _read(_owner(description='rien'), _lookup())

    def test_an_ap_row_on_an_ally_stops_the_generator(self):
        with self.assertRaises(SystemExit):
            _read(_owner(), _lookup(mask='a'))

    def test_a_gain_as_large_as_the_cost_stops_the_generator(self):
        with self.assertRaises(SystemExit):
            _read(_owner(cost=1), _lookup())


class TheShippedSpellsCarryTheGainTheirCardNamesTests(SimpleTestCase):

    def test_each_card_still_says_the_caster_gains_ap(self):
        for game_version in VERSIONS:
            for spell_id, quote in _card_entries():
                entry = reference_by_spell_id(game_version, 'Bellaphone').get(spell_id)
                with self.subTest(game_version=game_version, spell_id=spell_id):
                    self.assertIsNotNone(entry)
                    self.assertIn(quote, entry['description']['fr'].lower())

    def test_each_carded_spell_gives_back_less_than_it_costs_at_every_level(self):
        for game_version in VERSIONS:
            spells = {spell.spell_id: spell
                      for spells in get_damage_spells_for_version(game_version).values()
                      for spell in spells}
            for spell_id, _quote in _card_entries():
                casting = spells[spell_id].casting
                with self.subTest(game_version=game_version, spell_id=spell_id):
                    self.assertEqual(len(casting['ap']), len(casting['ap_gain']))
                    for cost, gain in zip(casting['ap'], casting['ap_gain']):
                        self.assertTrue(0 < gain < cost)


class TheTurnSpendsTheApGivenBackTests(SimpleTestCase):

    def test_the_ap_given_back_fits_one_more_cast(self):
        for game_version in VERSIONS:
            for castable in _gainers(game_version):
                self.assertGreaterEqual(castable.limit, 2)
                fits = 2 * castable.cost - _gain(castable)
                for ap, casts in ((fits, 2), (fits - 1, 1)):
                    _total, order = _search_best_turn(_stats(game_version, ap), [castable], ap,
                                                      game_version=game_version,
                                                      caster_level=TOP_LEVEL)
                    with self.subTest(game_version=game_version, spell=castable.name, ap=ap):
                        self.assertEqual([castable.name] * casts, [name for name, _ in order])

    def test_the_second_cast_adds_no_ap_to_the_one_standing(self):
        for game_version in VERSIONS:
            castable = _gainers(game_version)[0]
            cheap = next(spell for spell in castable_spells('Bellaphone', TOP_LEVEL, game_version)
                         if spell.cost == 2 and spell.alternatives)
            pair = 2 * castable.cost + cheap.cost
            with self.subTest(game_version=game_version):
                self.assertEqual(1, castable.spell.casting['ap_gain_stack'][-1])
                self.assertEqual([_gain(castable), 0],
                                 ap_back_by_cast([castable], [(castable.name, 0)] * 2))
                for gains, fits in ((1, True), (2, False)):
                    ap = pair - gains * _gain(castable)
                    _total, order = _search_best_turn(_stats(game_version, ap), [castable, cheap], ap,
                                                      game_version=game_version, caster_level=TOP_LEVEL)
                    names = [name for name, _damage in order]
                    self.assertEqual(fits, names.count(castable.name) == 2 and cheap.name in names)


class ThePanelSaysTheApACastGaveBackTests(SimpleTestCase):

    def test_a_cast_that_gives_ap_back_says_how_many(self):
        for game_version in VERSIONS:
            castable = _gainers(game_version)[0]
            for language, unit in (('en', 'AP'), ('fr', 'PA')):
                with translation.override(language), self.subTest(game_version=game_version,
                                                                   language=language):
                    note = _with_ap_back_note('', castable, _gain(castable))
                    self.assertRegex(note, r'\b%d %s\b.*\b%d\b' % (castable.cost, unit, _gain(castable)))
                    self.assertIn('Bellaura', note)

    def test_a_cast_that_gives_nothing_back_keeps_its_note(self):
        for game_version in VERSIONS:
            castable = next(castable for castable in castable_spells('Bellaphone', TOP_LEVEL,
                                                                      game_version)
                            if not ap_back(castable) and not getattr(castable, 'ap_steps', None))
            self.assertEqual('kept', _with_ap_back_note('kept', castable))
