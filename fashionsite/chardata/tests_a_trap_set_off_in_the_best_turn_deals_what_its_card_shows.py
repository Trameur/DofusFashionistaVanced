# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A trap set off in the best turn deals what its spell card shows, trap bonuses included."""
from types import SimpleNamespace
from unittest import mock, skipUnless

from django.core.cache import caches
from django.test import SimpleTestCase

from chardata import solution_scores, spell_combo
from chardata.node_for_tests import NODE, run_node
from chardata.removal_marks import trap_rows
from chardata.spell_combo import best_turn, castable_spells, one_cast_damage, same_turn, turn_tables
from chardata.spells_view import _create_spell_web_digest
from chardata.tests_the_compare_page_and_the_spell_table_hit_alike import _between
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta')
TRAPPERS = ('Sram', 'Cra')
BONUSES = {'trapdam': 45, 'trapdamper': 70}

CARDS = """
var cards = JSON.parse(process.argv[2]).cards, current;
var $ = {extend: Object.assign, each: function (items, run) { items.forEach((v, i) => run(i, v)); }};
var NON_DAMAGE_ELEMENTS = {}, HEAL_ROUNDING = 'none';
function getTotalStats() { return current.stats; }
eval(process.argv[1]);
console.log(JSON.stringify(cards.map(function (card) {
    current = card;
    return calculateFinalDamage(card.spell, card.rows, false, 0).map(hit => (hit.min_dam + hit.max_dam) / 2);
})));
"""


def _stats(version, **more):
    stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
    stats.update({'str': 420, 'int': 310, 'cha': 260, 'agi': 530, 'pow': 80, 'dam': 17, 'earthdam': 12,
                  'airdam': 23, 'hp': 3900, 'ap': 12})
    stats.update(more)
    return stats


def _set_off(stats, char_class, version, trap):
    """The damage the first move that sets this trap off gains from it."""
    spells = castable_spells(char_class, 200, version)
    movers = turn_tables(version, char_class)[0]['removes']['trap']
    mover = next(spell.name for spell in spells if spell.spell_id in movers)

    def turn(*names):
        return same_turn(stats, spells, 40, [(name, 0) for name in names], game_version=version)[-1][1]
    return turn(trap.name, mover) - turn(mover)


def _marks(char_class, version):
    return [spell for spell in castable_spells(char_class, 200, version) if getattr(spell, 'mark', None)]


class TrapBonusesInTheBestTurnTests(SimpleTestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.addCleanup(set_current_game_version, 'dofus3')

    @skipUnless(NODE, 'node is not installed')
    def test_each_trap_set_off_deals_what_its_card_shows(self):
        source = ''.join(_between('spells.html', start, end) for start, end in (
            ('getBestElementKey', 'getTotalStats'), ('calculateFinalDamage', 'getStatKeyForElement')))
        cards, landed = [], []
        for version in VERSIONS:
            for char_class in TRAPPERS:
                for trap in _marks(char_class, version):
                    if not trap.mark['placed']:
                        continue
                    digest = _create_spell_web_digest(trap.spell, version, 200)
                    faces = [vars(row) for face in trap.mark_hit.plain_alternatives for row in face]
                    rows = [vars(row) for row in digest['non_crit_dams'][len(trap.spell.level_req) - 1]]
                    for bonuses in ({}, BONUSES, {'trapdam': 45}, {'trapdamper': 70},
                                    {'trapdam': -20, 'trapdamper': -200}):
                        stats = _stats(version, **bonuses)
                        cards.append({'stats': dict(stats, powweap=0), 'rows': rows, 'spell': {
                            'type': 'spell', 'trap_rows': digest.get('trap_rows', [])},
                            'faces': [row in faces for row in rows]})
                        landed.append(((version, trap.name, bonuses), _set_off(stats, char_class, version, trap)))
        shown = [hits for start in range(0, len(cards), 8)
                 for hits in run_node(CARDS, source, {'cards': cards[start:start + 8]})]
        self.assertGreater(len(landed), 100)
        for card, hits, (case, damage) in zip(cards, shown, landed):
            with self.subTest(case=case):
                self.assertAlmostEqual(max(hit for hit, lands in zip(hits, card['faces']) if lands), damage)

    def test_the_bonuses_raise_every_trap_and_no_other_mark(self):
        raised = {True: 0, False: 0}
        for version in VERSIONS:
            for char_class in TRAPPERS + ('Rogue', 'Enutrof'):
                for spell in _marks(char_class, version):
                    with self.subTest(version=version, spell=spell.name):
                        plain, more = (one_cast_damage(_stats(version, **bonuses), spell.mark_hit,
                                                       game_version=version)[0] for bonuses in ({}, BONUSES))
                        self.assertEqual(spell.mark['placed'], bool(trap_rows(spell.spell)))
                        self.assertEqual(spell.mark['placed'], more > plain)
                        raised[more > plain] += 1
        self.assertTrue(raised[True] and raised[False], raised)

    def test_a_cast_that_is_not_a_trap_reads_no_trap_bonus(self):
        for version in VERSIONS:
            for spell in castable_spells('Sram', 200, version):
                with self.subTest(version=version, spell=spell.name):
                    self.assertEqual(*(one_cast_damage(_stats(version, **bonuses), spell, game_version=version)
                                       for bonuses in ({}, BONUSES)))

    def test_the_bonuses_can_make_a_trap_worth_laying(self):
        for version in VERSIONS:
            spells = castable_spells('Sram', 200, version)
            traps = {spell.name for spell in _marks('Sram', version) if spell.mark['placed']}
            counts = [sum(name in traps for name, _damage in best_turn(
                _stats(version, **bonuses), spells, 8, game_version=version)[1])
                for bonuses in ({'trapdam': -400}, {'trapdam': 400})]
            self.assertEqual(0, counts[0], version)
            self.assertGreater(counts[1], 0, version)

    def test_weapon_hits_kept_without_the_bonuses_are_read_again_for_the_builds_they_raise(self):
        for char_class, bonuses, moved in (('Sram', BONUSES, True), ('Cra', {'trapdam': 5}, True),
                                           ('Sram', {}, False), ('Iop', BONUSES, False)):
            solution = SimpleNamespace(item_list=[], input=None, get_stats_total=lambda: dict(bonuses))
            char = SimpleNamespace(char_class=char_class, level=200, weapon_forge='')
            with self.subTest(char_class=char_class, bonuses=bonuses), \
                    mock.patch.object(solution_scores, 'turn_reach', return_value='mixed'), \
                    mock.patch.object(solution_scores, 'turn_distance', return_value=1):
                now = solution_scores._weapon_hits_key(char, solution, {}, 'dofus3')
                with mock.patch.object(solution_scores, 'lays_traps', return_value=False):
                    before = solution_scores._weapon_hits_key(char, solution, {}, 'dofus3')
                self.assertEqual(moved, now != before)

    def test_the_search_that_skips_casts_finds_the_turn_the_full_one_finds(self):
        for version in VERSIONS:
            for char_class in TRAPPERS:
                spells = castable_spells(char_class, 200, version)
                for bonuses in ({}, BONUSES, {'trapdam': 400, 'trapdamper': 300}):
                    for ap in (6, 8):
                        with self.subTest(version=version, char_class=char_class, bonuses=bonuses, ap=ap):
                            totals = []
                            for scores in (spell_combo.CEILING_SCORES, -1):
                                caches['best_turn'].clear()
                                with mock.patch.object(spell_combo, 'CEILING_SCORES', scores):
                                    totals.append(best_turn(_stats(version, **bonuses), spells, ap, pushback=True,
                                                            caster_level=200, game_version=version)[0])
                            self.assertAlmostEqual(*totals)
