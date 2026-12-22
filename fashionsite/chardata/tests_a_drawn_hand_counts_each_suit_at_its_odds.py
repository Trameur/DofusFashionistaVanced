# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Bluff draws four cards: the turn counts each suit at the odds the stored cards give it."""
import copy
import itertools
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from types import SimpleNamespace

from django.test import SimpleTestCase

from chardata.spell_combo import best_turn, castable_spells, crit_chance, hands_of, row_value, row_values
from chardata.spell_modifiers import raised_row
from chardata.spells_view import _DRAWN_HAND, _create_spell_web_digest, _localized_aggregate_label
from chardata.targets import ELEMENTS, custom_target
from chardata.tests import itemscraper_module
from chardata.wearing import Wear, let_through
from fashionistapulp.structure import get_structure, set_current_game_version

BLUFF = 29785
VERSIONS = ('dofus3', 'beta', 'dofus2')
DRAWS = 16 ** 4
HELD = DRAWS - 15 ** 4
SUIT = DRAWS - 12 ** 4
ONE_SUIT = 24
BASE = (4 + 6 + 8 + 10) * HELD + 28 * ONE_SUIT

TEMPLATES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates', 'chardata')

_PAGE_DRIVER = r"""
var vm = require('vm');
var written = [];
function node() { return {append: function (text) { if (typeof text === 'string') written.push(text); return this; }}; }
global.$ = function () { return node(); };
$.each = function (items, callback) {
  for (var i = 0; i < items.length; i++) callback.call(items[i], i, items[i]);
};
global.calculateFinalDamage = function (_spell, damage) { return damage; };
global.aggregatesWithRowsThatAlwaysLand = function (spell) { return spell.aggregates; };
global.shouldHideBuffHit = global.isPaddingHit = global.landsOnlyOnTheOtherHit = function () { return false; };
global.whatRowWaitsFor = function () { return ''; };
global.appendScalingBuffRows = global.appendHpShareRows = global.appendDamageTakenRows = function () {};
global.writeDamageLine = function (element, low, high) { written.push(element + ' ' + low + ' ' + high); };
vm.runInThisContext(source);
getHits(spell, spell.non_crit_dams[1], false, 1);
console.log(JSON.stringify(written));
"""


class _InEachVersion(SimpleTestCase):

    def each_version(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        for version in VERSIONS:
            set_current_game_version(version)
            with self.subTest(version=version):
                yield version

    def bluff(self, version, crit=False):
        return next(spell for spell in castable_spells('Ecaflip', 200, version, crit=crit) if spell.spell_id == BLUFF)

    def stats(self, version, **values):
        return dict({stat.key: 0 for stat in get_structure(version).get_stats_list()}, **values)


class ADrawnHandCountsEachSuitAtItsOddsTests(_InEachVersion):

    def test_the_odds_are_those_of_four_cards_drawn_out_of_sixteen(self):
        for version in self.each_version():
            for crit, least in ((False, 4), (True, 8)):
                cast = self.bluff(version, crit)
                self.assertFalse(cast.random_draw)
                (rows,) = cast.alternatives
                self.assertEqual(['air', 'water', 'fire', 'earth'], [row.element for row in rows])
                for row in rows:
                    self.assertEqual((least, least + 52), (row.min_dam, row.max_dam))
                    self.assertAlmostEqual(SUIT / DRAWS, sum(chance for _base, chance in row.drawn))
                    self.assertAlmostEqual((BASE + (least - 4) * SUIT) / DRAWS,
                                           sum(base * chance for base, chance in row.drawn))
                    self.assertAlmostEqual(ONE_SUIT / DRAWS, dict(row.drawn)[least + 52])

    def test_one_cast_worked_by_hand(self):
        # 100 Power and 40 damage: 800 multiplies a base by 10, 50 by 2.5, 450 by 6.5; no base is odd, nothing rounds
        for (strong, weak), normal, critical in (((800, 50), 221.04, 268.89), ((450, 450), 275.28, 346.37)):
            sure = {}
            for kind, base in (('normal', BASE), ('critical', BASE + 4 * SUIT)):
                sure[kind] = sum(base * (100 + stat + 100) / 100 + 40 * SUIT
                                 for stat in (strong, weak, weak, weak)) / DRAWS
            self.assertAlmostEqual(normal, sure['normal'], places=2)
            self.assertAlmostEqual(critical, sure['critical'], places=2)
            for version in self.each_version():
                spell = self.bluff(version)
                for element in ('str', 'int', 'cha', 'agi'):
                    stats = self.stats(version, **dict({'str': weak, 'int': weak, 'cha': weak, 'agi': weak,
                                                        'pow': 100, 'dam': 40}, **{element: strong}))
                    odds = crit_chance(spell.crit_rate, stats, version)
                    total, order = best_turn(stats, [spell], 3, game_version=version, caster_level=200)
                    self.assertEqual(1, len(order))
                    self.assertAlmostEqual(sure['normal'] * (1 - odds) + sure['critical'] * odds, total, places=6)

    def test_flat_damage_lands_once_per_suit_drawn(self):
        for version in self.each_version():
            rows = self.bluff(version).plain_alternatives[0]
            bare, flat = (row_value(rows, self.stats(version, dam=dam), False, True, 1.0) for dam in (0, 100))
            self.assertAlmostEqual(4 * 100 * SUIT / DRAWS, flat - bare)

    def test_a_target_takes_each_draw_through_its_own_resistances(self):
        for version in self.each_version():
            target = custom_target(version, 'c50.50.50.50.50_10.10.10.10.10_0_0_0_m')
            stats = self.stats(version, agi=800, pow=100, dam=40)
            air = self.bluff(version).plain_alternatives[0][0]
            by_draw = 0.0
            for base, chance in air.drawn:
                roll = copy.copy(air)
                roll.drawn, roll.min_dam, roll.max_dam = None, base, base
                by_draw += chance * row_value([roll], stats, False, True, 1.0, target)
            raw, taken = row_values([air], stats, False, True, 1.0, target)
            self.assertAlmostEqual(by_draw, taken)
            self.assertAlmostEqual((BASE * 10 + 40 * SUIT) / DRAWS, raw)
            self.assertLess(taken, raw)

    def test_the_hands_split_into_outcomes_that_add_up(self):
        rows = self.bluff('dofus3').plain_alternatives[0]
        hands = hands_of(rows)
        self.assertAlmostEqual(1.0, sum(chance for chance, _rows in hands))
        for row in rows:
            landing = [(chance, hit) for chance, hand in hands for hit in hand if hit.element == row.element]
            self.assertAlmostEqual(SUIT / DRAWS, sum(chance for chance, _hit in landing))
            self.assertAlmostEqual(BASE / DRAWS, sum(chance * base * odds for chance, hit in landing
                                                     for base, odds in hit.drawn))
        plain = [SimpleNamespace(element='fire')]
        self.assertEqual([(1.0, plain)], hands_of(plain))

    def test_a_resistance_that_wears_down_meets_the_same_hits_as_the_real_hands(self):
        elements = ('air', 'water', 'fire', 'earth')

        def hit(element, base):
            return element, lambda on: base * (100 - on.percent[ELEMENTS.index(element)])

        real = []
        for hand, draws in Counter(map(frozenset, itertools.product(range(16), repeat=4))).items():
            bases = Counter()
            for card in hand:
                bases[elements[card // 4]] += 4 + 2 * (card % 4)
            real.append((draws / DRAWS, [hit(element, base + (28 if len(hand) == 4 and len(bases) == 1 else 0))
                                         for element, base in bases.items()]))
        split = [(chance, [hit(row.element, sum(base * odds for base, odds in row.drawn)) for row in rows])
                 for chance, rows in hands_of(self.bluff('dofus3').plain_alternatives[0])]
        target = custom_target('dofus3', 'c50.40.30.20.10_0.0.0.0.0_0_0_0_m').replace(wears=Wear((5,) * 5, 2))
        worn = let_through([real] * 4, target)
        self.assertGreater(worn, 0)
        self.assertAlmostEqual(worn, let_through([split] * 4, target))

    def test_an_item_raising_the_base_damage_raises_each_draw(self):
        row = self.bluff('dofus3').plain_alternatives[0][0]
        self.assertEqual([(base + 5, chance) for base, chance in row.drawn], raised_row(row, 5).drawn)
        self.assertEqual(4, row.drawn[0][0])

    def test_the_label_is_the_generators(self):
        from django.utils import translation
        self.assertEqual(itemscraper_module('generate_damage_spells').DRAWN_HAND_LABEL, _DRAWN_HAND)
        shown = set()
        for language in ('en', 'fr', 'es', 'pt', 'de'):
            with translation.override(language):
                shown.add(_localized_aggregate_label(_DRAWN_HAND))
        self.assertEqual(5, len(shown))


class TheSpellTableListsEachSuitTests(_InEachVersion):

    def test_the_spell_table_lists_the_suits_without_a_choice_or_a_sum(self):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        with open(os.path.join(TEMPLATES, 'spells.html'), encoding='utf-8') as handle:
            source = re.search(r'^[ ]*function membersOfFaces\b.*?(?=^[ ]*function appendDamageTakenRows\b)',
                               handle.read(), re.S | re.M).group(0)
        for version in self.each_version():
            digest = _create_spell_web_digest(self.bluff(version).spell, version, 200)
            self.assertEqual([[_DRAWN_HAND, [0, 1, 2, 3], 'each']], digest['aggregates'])
            with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf-8', delete=False) as handle:
                handle.write('var source = %s;\nvar spell = %s;\n%s' % (
                    json.dumps(source), json.dumps(digest, default=vars), _PAGE_DRIVER))
            try:
                done = subprocess.run([node, handle.name], capture_output=True, text=True, encoding='utf-8')
            finally:
                os.unlink(handle.name)
            self.assertEqual(0, done.returncode, done.stderr[-800:])
            head, *lines = json.loads(done.stdout)
            self.assertIn(_DRAWN_HAND, head)
            self.assertEqual(['%s 4 56' % element for element in ('air', 'water', 'fire', 'earth')], lines)


def _effect(effect_id, mask, low=0, high=0, value=0, **extra):
    return dict({'effect_id': effect_id, 'target_mask': mask, 'dice': {'min': low, 'max': high}, 'value': value}, **extra)


class TheGeneratorReadsTheOddsFromTheCardsTests(SimpleTestCase):

    def setUp(self):
        self.generator = itemscraper_module('generate_damage_spells')

    def book(self, full_suit=10):
        """A deck of two cards, 11 and 12, raising hit 20 by 1 and 2, both held by 10 more."""
        def card(spell_id, raise_by):
            return {'ankama_id': spell_id, 'levels': [{'grade': 1, 'effects': [
                _effect(950, 'C,*e%d' % spell_id, value=spell_id), _effect(950, 'C', value=5),
                _effect(293, 'C,*e%d' % spell_id, 20, value=raise_by),
                _effect(293, 'C', 20, value=raise_by, flags=self.generator.CLIENT_ONLY_FLAG),
                _effect(792, 'C', 13, 1)]}]}
        deck = {'levels': [{'grade': 1, 'effects': [
            _effect(792, 'C,e11', 11, 1, random=50, group=1), _effect(792, 'C,e12', 12, 1, random=50, group=2)]}]}
        hand = {'levels': [{'grade': 1, 'effects': [_effect(293, 'C,E11,E12', 20, value=full_suit),
                                                   _effect(792, 'C', 13, 1)]}]}
        suit = {'levels': [{'grade': 1, 'effects': [_effect(98, 'A,*E5', effect_element=self.air)],
                            'critical_effects': [_effect(98, 'A,*E5', 4, effect_element=self.air)]}]}
        return {10: deck, 11: card(11, 1), 12: card(12, 2), 13: hand, 20: suit}

    @property
    def air(self):
        return next(number for number, token in self.generator.ELEMENT_ID_TO_TOKEN.items() if token == 'AIR')

    def cast(self, text='Pioche 4 Cartes aléatoires.'):
        effects = [_effect(792, 'C,e9', 10, 1)] * 2 + [_effect(1160, 'A', 20, 1)]
        return {'ankama_id': BLUFF, 'description_fr': text,
                'levels': [{'effects': effects, 'critical_effects': effects}]}

    def read(self, spell=None, book=None, shown=('1-13', '5-17')):
        rows, crit = ([{'element': 'AIR', 'ranges': [text]}] for text in shown)
        return self.generator._drawn_hits(spell or self.cast(), rows, crit, book or self.book())

    def test_two_draws_out_of_two_cards(self):
        self.assertEqual({'draws': 4, 'normal': [[[1, 1], [2, 1], [13, 2]]], 'critical': [[[5, 1], [6, 1], [17, 2]]]},
                         self.read())

    def test_only_a_listed_spell_is_read(self):
        self.assertIsNone(self.read(dict(self.cast(), ankama_id=1)))

    def test_a_card_or_a_deck_that_changed_stops_the_generator(self):
        with self.assertRaisesRegex(SystemExit, 'no longer says'):
            self.read(self.cast('Pioche une Carte.'))
        with self.assertRaisesRegex(SystemExit, 'damage its card shows'):
            self.read(book=self.book(full_suit=11))
        uneven = self.book()
        uneven[10]['levels'][0]['effects'][0]['random'] = 60
        with self.assertRaisesRegex(SystemExit, 'drawn alike'):
            self.read(book=uneven)
