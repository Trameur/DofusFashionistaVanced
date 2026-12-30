# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Monster pages show base spell dice and damage for the selected grade."""
import contextlib
import html
import io
import re
import sqlite3
from collections import defaultdict
from unittest import mock

from django.test import SimpleTestCase, TestCase
from django.utils.translation import override

from chardata import monster_damage
from chardata.tests import itemscraper_module
from fashionistapulp.fashionista_config import get_items_db_path

VERSIONS = ('dofus3', 'beta', 'dofus2')
WITH_CHARACTERISTICS = ('dofus3', 'beta')
BLUE_LARVA = 31
PLAIN = {
    'earth': {'category': 2, 'elementId': 1}, 'none': {'category': 2, 'elementId': -1},
    'buff': {'category': 0, 'elementId': 1},
}
ELEMENTS = {'neutral': 0, 'earth': 1, 'fire': 2, 'water': 3, 'air': 4,
            'best-element': -1, 'best element': -1}
NAMED_HIT = re.compile(r'(?<![\d%])(\d+)(?: to (\d+))? \(?(neutral|earth|fire|water|air|best[- ]element) '
                       r'(damage|steal)\b(?! for #?\d| \()', re.I)
STATS = {'strength': 400, 'intelligence': 10, 'chance': 20, 'agility': 30,
         'percent_damage_bonus': 500, 'damage_bonus': 7, 'earth_damage_bonus': 3,
         'fire_damage_bonus': 0, 'water_damage_bonus': 0, 'air_damage_bonus': 0,
         'neutral_damage_bonus': 0}


def _storer():
    return itemscraper_module('store_monster_spells')


def _rows(version, sql, params=()):
    conn = sqlite3.connect(get_items_db_path(version))
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def _row(effect_id, low, high, mask='A', **extra):
    return dict({'actionId': effect_id, 'diceNum': low, 'diceSide': high, 'targetMask': mask,
                 'triggers': 'I', 'duration': 0, 'delay': 0, 'random': 0, 'm_flags': 79,
                 'zoneDescr': {'shape': 80, 'param1': 1, 'param2': 0}}, **extra)


class DamageKindTests(SimpleTestCase):

    def test_each_client_wording_gives_its_kind(self):
        kind = _storer().damage_kind
        for effect_id, effect, text, expected in (
                (97, 'earth', '#1{{~1~2 to }}#2 Earth damage', 'damage'),
                (97, 'earth', '#1{~1~2 to }#2 (Earth damage)', 'damage'),
                (92, 'earth', '#1{{~1~2 to }}#2 Earth steal', 'steal'),
                (2822, 'none', '#1{{~1~2 to }}#2 best-element damage', 'damage'),
                (2828, 'none', '#1{~1~2 to }#2 (Best Element steal)', 'steal'),
                (1063, 'earth', '#1{{~1~2 to }}#2 Earth damage (fixed)', 'fixed'),
                (82, 'earth', '#1{{~1~2 to }}#2 Neutral health steal (fixed)', 'fixed'),
                (1070, 'earth', "Earth damage: #1{{~1~2 to }}#2% of the target's HP", 'other'),
                (1135, 'earth', '#2 Earth damage for #1 <sprite name="PA"> AP used', 'other'),
                (3000, 'earth', '#1{{~1~2 to }}#2 Earth heals', None),
                (5, 'none', 'Pushes back #1 cell{{~ps}}{{~zs}}', None),
                (422, 'buff', '#1{{~1~2 to }}#2 Earth damage', None)):
            with self.subTest(text=text):
                self.assertEqual(expected, kind(effect_id, PLAIN[effect], text))

    def test_an_elemental_hit_reworded_by_the_client_stops_the_store(self):
        with self.assertRaises(ValueError):
            _storer().damage_kind(97, PLAIN['earth'], '#1 Earth damage per cell')


class DamageRowsTests(SimpleTestCase):
    EFFECTS = {97: PLAIN['earth'], 181: {'category': 0}}
    KINDS = {97: 'damage', 181: None}

    def _read(self, normal, critical=(), chance=10):
        level = {'effects': {'Array': list(normal)}, 'criticalEffect': {'Array': list(critical)},
                 'criticalHitProbability': chance}
        return [(lands, hit[0], hit[3], hit[4]) for lands, hit in _storer().damage_rows(
            level, self.KINDS, self.EFFECTS, {42: 'Bouftou'})]

    def test_summon_and_client_only_rows_are_left_out(self):
        self.assertEqual([(0, 97, 13, 16)], self._read(
            [_row(97, 13, 16), _row(181, 42, 1), _row(97, 1, 2, m_flags=95),
             _row(97, 3, 4, forClientOnly=True), _row(97, 5, 6, mask='A,F999')], chance=0))

    def test_a_critical_row_equal_to_the_normal_one_is_stored_once(self):
        self.assertEqual([(2, 97, 13, 16), (0, 97, 5, 6), (1, 97, 8, 9)], self._read(
            [_row(97, 13, 16), _row(97, 5, 6)], [_row(97, 13, 16), _row(97, 8, 9)]))

    def test_a_spell_that_never_crits_keeps_no_critical_row(self):
        self.assertEqual([(0, 97, 13, 16)], self._read([_row(97, 13, 16)], [_row(97, 19, 24)], 0))

    def test_both_dumps_write_the_same_area(self):
        zone = _storer()._zone
        self.assertEqual('P1', zone({'rawZone': 'P1'}))
        self.assertEqual('P1', zone(_row(97, 1, 2)))
        self.assertEqual('X1,2', zone({'zoneDescr': {'shape': 88, 'param1': 1, 'param2': 2}}))


class StoredDamageMatchesTheTextTests(SimpleTestCase):

    def test_the_dice_and_element_are_those_the_grade_text_names(self):
        for version in VERSIONS:
            stored = defaultdict(set)
            for spell, grade, kind, element, low, high in _rows(
                    version, "SELECT spell_ankama_id, grade, kind, element, dice_num, dice_side "
                             "FROM monster_spell_damage WHERE critical != 1 "
                             "AND kind IN ('damage', 'steal')"):
                stored[spell, grade].add((element, low, max(low, high), kind))
            checked = 0
            absent = []
            for spell, grade, text in _rows(
                    version, "SELECT spell_ankama_id, grade, description "
                             "FROM monster_spell_grade_descriptions WHERE language = 'en' "
                             "UNION ALL SELECT l.spell_ankama_id, l.grade, n.description "
                             "FROM monster_spell_names n JOIN monster_spell_levels l USING (spell_ankama_id) "
                             "WHERE n.language = 'en' AND n.description IS NOT NULL "
                             "AND n.spell_ankama_id NOT IN "
                             "(SELECT spell_ankama_id FROM monster_spell_grade_descriptions)"):
                named = {(ELEMENTS[hit[3].lower()], int(hit[1]), int(hit[2] or hit[1]),
                          hit[4].lower()) for hit in NAMED_HIT.finditer(text)}
                if not named:
                    continue
                if not stored[spell, grade]:
                    absent.append((spell, grade))
                    continue
                checked += 1
                with self.subTest(version=version, spell=spell, grade=grade):
                    self.assertLessEqual(stored[spell, grade], named)
            with self.subTest(version=version):
                self.assertGreater(checked, 1500)
                self.assertLess(len(absent), checked * 0.03)

    def test_every_hit_belongs_to_a_spell_grade_with_its_casting_limits(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertGreater(_rows(version, 'SELECT COUNT(*) FROM monster_spell_damage')[0][0], 4000)
                self.assertEqual([(0,)], _rows(
                    version, 'SELECT COUNT(*) FROM monster_spell_damage d LEFT JOIN monster_spell_levels l '
                             'ON l.spell_ankama_id = d.spell_ankama_id AND l.grade = d.grade '
                             'WHERE l.max_per_turn IS NULL OR l.max_per_target IS NULL '
                             'OR l.cast_interval IS NULL OR l.critical_chance IS NULL'))


class HitWithCharacteristicsTests(SimpleTestCase):

    def test_a_hit_of_thousands_is_grouped_as_the_page_language_groups_it(self):
        with override('en'):
            self.assertEqual(['1,500-2,000', '950', '12,000'],
                             [monster_damage._span(*hit) for hit in ((1500, 2000), (950, 950), (12000, 12000))])
        with override('de'):
            self.assertEqual('1.500-2.000', monster_damage._span(1500, 2000))

    def test_power_adds_to_the_element_and_the_bonuses_come_after(self):
        self.assertEqual(13 * 10 + 7 + 3, monster_damage.hit_with(STATS, 1, 'damage', 13))
        self.assertEqual(13 * 10 + 7, monster_damage.hit_with(STATS, 0, 'steal', 13))
        self.assertEqual(13 * 610 // 100 + 7, monster_damage.hit_with(STATS, 2, 'damage', 13))

    def test_the_best_element_is_the_grades_highest_characteristic(self):
        self.assertEqual(13 * 10 + 7 + 3, monster_damage.hit_with(STATS, -1, 'damage', 13))

    def test_a_negative_power_lowers_the_hit_and_nothing_goes_below_zero(self):
        weak = dict(STATS, percent_damage_bonus=-250)
        self.assertEqual(13 * 250 // 100 + 10, monster_damage.hit_with(weak, 1, 'damage', 13))
        self.assertEqual(0, monster_damage.hit_with(dict(STATS, damage_bonus=-900), 1, 'damage', 13))

    def test_a_fixed_hit_ignores_the_characteristics(self):
        self.assertEqual(13, monster_damage.hit_with(STATS, 1, 'fixed', 13))

    def test_only_hits_on_the_enemy_side_reach_a_player(self):
        for mask, expected in (('A', True), ('a,A', True), ('A,e2020', True), ('L,M', True),
                               ('g', False), ('a', False), ('C', False), ('J,j', False),
                               ('A,F6118', False), ('A,f3522', True)):
            with self.subTest(mask=mask):
                self.assertEqual(expected, monster_damage.reaches_a_player(mask))

    def test_a_version_without_every_term_gives_no_characteristics(self):
        for version in VERSIONS:
            conn = sqlite3.connect(get_items_db_path(version))
            try:
                stats = monster_damage.attack_stats(conn.cursor(), BLUE_LARVA)
            finally:
                conn.close()
            with self.subTest(version=version):
                self.assertEqual(version in WITH_CHARACTERISTICS, bool(stats))


class MonsterPageDamageTests(TestCase):

    def _page(self, version, monster_id=BLUE_LARVA, language='en'):
        from chardata.official_site import get_monster_link
        name = _rows(version, 'SELECT name FROM monster_names WHERE monster_ankama_id = ? '
                              'AND language = ?', (monster_id, language))[0][0]
        response = self.client.get(get_monster_link(monster_id, name, version),
                                   HTTP_ACCEPT_LANGUAGE=language)
        self.assertEqual(200, response.status_code)
        return html.unescape(response.content.decode('utf-8'))

    def test_the_page_gives_the_dice_and_each_grades_own_hit(self):
        for version in WITH_CHARACTERISTICS:
            spell, low, high = _rows(
                version, "SELECT s.spell_ankama_id, dice_num, dice_side FROM monster_spells s "
                         "JOIN monster_spell_damage d ON d.spell_ankama_id = s.spell_ankama_id "
                         "AND d.grade = 1 AND d.critical = 0 AND d.element = 3 "
                         "WHERE monster_ankama_id = ?", (BLUE_LARVA,))[0]
            hits = ['%d-%d' % tuple(roll * (100 + chance + power) // 100 + flat + water
                                    for roll in (low, high))
                    for chance, power, flat, water in _rows(
                        version, 'SELECT chance, percent_damage_bonus, damage_bonus, water_damage_bonus '
                                 'FROM monster_grades WHERE monster_ankama_id = ? ORDER BY grade',
                        (BLUE_LARVA,))]
            self.assertGreater(len(set(hits)), 1)
            page = self._page(version)
            with self.subTest(version=version, spell=spell):
                self.assertIn('<th scope="row">Water</th><td>%d-%d</td><td data-grades="%s">%s</td>'
                              % (low, high, '|'.join(hits), hits[0]), page)
                self.assertIn('id="monster-spells-grade"', page)

    def test_the_elements_a_spell_draws_at_random_say_so_and_the_sure_ones_do_not(self):
        for version in VERSIONS:
            drawn = [monster for monster, in _rows(
                version, "SELECT DISTINCT s.monster_ankama_id FROM monster_spells s "
                         "JOIN monster_spell_damage d ON d.spell_ankama_id = s.spell_ankama_id "
                         "AND d.grade = 1 JOIN monster_names n ON n.monster_ankama_id = s.monster_ankama_id "
                         "AND n.language = 'en' WHERE s.grade_mapping || ',' LIKE '1,%' AND d.random > 0 "
                         "AND d.kind = 'damage' AND d.critical != 1 AND d.target_mask = 'A' "
                         "ORDER BY 1 LIMIT 3")]
            self.assertTrue(drawn, version)
            for monster in drawn:
                with self.subTest(version=version, monster=monster):
                    self.assertIn(' (at random)</th>', self._page(version, monster))
            with self.subTest(version=version, monster=BLUE_LARVA):
                self.assertNotIn('(at random)', self._page(version))

    def test_dofus2_gives_the_dice_alone_and_says_why(self):
        page = self._page('dofus2')
        self.assertRegex(page, r'<th scope="row">Water</th><td>\d+-\d+</td></tr>')
        self.assertIn("do not give a monster's Power or damage bonuses", page)
        self.assertNotIn('monster-hit-grade">', page)

    def test_the_reasons_are_translated(self):
        english = self._page('dofus2')
        for language in ('fr', 'es', 'pt', 'de'):
            page = self._page('dofus2', language=language)
            with self.subTest(language=language):
                self.assertIn('class="monster-hits"', page)
                self.assertNotIn("do not give a monster's Power", page)
        self.assertIn('class="monster-hits"', english)

    def test_touch_and_retro_pages_carry_no_damage_block(self):
        for version in ('touch', 'retro'):
            page = self._page(version)
            with self.subTest(version=version):
                self.assertNotIn('class="monster-hits"', page)
                self.assertNotIn('monster-spells-grade"', page)
                self.assertNotIn("getElementById('monster-spells-grade')", page)


class Dofus2PipelineTests(SimpleTestCase):

    def test_the_dofus2_update_stores_the_monster_spells_of_the_imported_build(self):
        import update_data_dofus2
        commands = {}

        def run_step(label, command, cwd=None):
            commands[label] = [str(part) for part in command]
            return True, []
        with mock.patch.object(update_data_dofus2, 'run_step', side_effect=run_step), \
                mock.patch.object(update_data_dofus2, 'set_dofus2_version',
                                  side_effect=lambda version: version), \
                mock.patch.object(update_data_dofus2.sys, 'argv',
                                  ['pipeline', '--version', '2.73.3.14', '--community-sources',
                                   '--skip-images']), \
                contextlib.redirect_stdout(io.StringIO()):
            update_data_dofus2.main()
        self.assertEqual(['store_monster_spells.py', '--game-version', 'dofus2', '--tag', '2.73.3.14'],
                         commands['monsters/spells'][1:])
        order = list(commands)
        for earlier in ('spells/d2o-tables', 'drops/store'):
            self.assertLess(order.index(earlier), order.index('monsters/spells'))
