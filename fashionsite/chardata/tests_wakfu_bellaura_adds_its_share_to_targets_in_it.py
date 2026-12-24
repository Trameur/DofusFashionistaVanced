"""The Bellaura adds the client's damage and heal shares to the targets standing in it."""

import os
import re
import sqlite3

from django.test import SimpleTestCase

from fashionistapulp import wakfu_aura, wakfu_family, wakfu_turn, wakfu_value
from fashionistapulp.wakfu_value_rules import RULES

BELLAPHONE = 20
LEVEL = 245
BASE = {'ap': (6, 6), 'mp': (3, 3), 'wp': (6, 6)}
MELEE = wakfu_value.DamageDealer(wakfu_value.ELEMENTS, 'melee')
DISTANCE = wakfu_value.DamageDealer(wakfu_value.ELEMENTS, 'distance')
SHARES = re.compile(r'(\d+) % Dommages infligés sur les ennemis et (\d+) % Soins réalisés')
SIZE = re.compile(r'Bellaura</b> est une aura \(cercle de taille (\d+)\)')


def totals(**stats):
    out = wakfu_value.bare_totals(BASE)
    out.update(stats)
    return out


class TheBellauraHeadingTests(SimpleTestCase):
    def test_a_heading_on_the_bellaura_asks_for_the_aura(self):
        for heading in ('Sur les cibles présentes dans la Bellaura',
                        'Si la cible est dans la Bellaura'):
            self.assertEqual(frozenset((wakfu_turn.AURA,)), wakfu_turn.classify(heading)[0])

    def test_a_negated_heading_asks_for_no_aura(self):
        self.assertEqual(frozenset((wakfu_turn.NOT + wakfu_turn.AURA,)),
                         wakfu_turn.classify("Si la cible n'est pas dans la Bellaura")[0])

    def test_the_area_test_holds_only_on_a_cell_of_the_aura(self):
        tree, unread = wakfu_family.prepare('CellContainsSpecificEffectArea(2180, True)')
        self.assertEqual(set(), unread)
        row = wakfu_family.FamilyRow(1, 258, 'water', 1, 1, 'client', (tree,))
        spell = wakfu_family.FamilySpell(1, 'x', BELLAPHONE, None, 3, 0, 0, 1, 4, 1, LEVEL,
                                         (row,), ())
        outside = wakfu_family.Context('ally', 1, {}, frozenset(), BELLAPHONE)
        inside = outside._replace(areas=frozenset((2180,)))
        self.assertFalse(wakfu_family.row_holds(row, spell, outside))
        self.assertTrue(wakfu_family.row_holds(row, spell, inside))


class TheBellauraReadsTheClientTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from fashionistapulp.fashionista_config import get_items_db_path
        path = get_items_db_path('wakfu')
        cls.book = None
        if os.path.exists(path):
            book = wakfu_turn.SpellBook(path)
            if book.client() is None or not book.client().class_spells(BELLAPHONE):
                book.close()
            else:
                cls.book = book

    @classmethod
    def tearDownClass(cls):
        if cls.book is not None:
            cls.book.close()
        super().tearDownClass()

    def setUp(self):
        if self.book is None:
            self.skipTest('no Wakfu database with the Bellaphone client spells')

    def texts(self, pattern):
        found = []
        for (text,) in self.book.conn.execute(
                "SELECT text FROM effect_texts WHERE language = 'fr'"):
            match = pattern.search(text or '')
            if match:
                found.append(tuple(int(one) for one in match.groups()))
        return set(found)

    def test_the_shares_are_the_ones_the_client_text_states(self):
        aura = self.book.aura(BELLAPHONE)
        self.assertIsNotNone(aura)
        self.assertEqual({(aura.damage, aura.heal)}, self.texts(SHARES))

    def test_the_bellaphone_is_the_one_class_with_an_aura(self):
        with_one = [breed for breed in self.book.client().breeds()
                    if wakfu_aura.class_aura(self.book.conn, breed) is not None]
        self.assertEqual([BELLAPHONE], with_one)

    def test_a_melee_target_stands_in_an_aura_as_wide_as_the_melee_reach(self):
        self.assertEqual({(RULES['melee_mastery_up_to_cells'].value,)}, self.texts(SIZE))
        self.assertEqual({'melee': True, 'distance': False},
                         RULES['targets_in_the_aura'].value)

    def test_the_melee_damage_model_holds_the_aura_and_the_distance_one_does_not(self):
        role = wakfu_value.Role(wakfu_value.ELEMENTS, 'mixed', shares={'damage': 1.0})
        models = wakfu_turn.role_turns(self.book, BELLAPHONE, LEVEL, role).models
        self.assertIn(wakfu_turn.AURA, models['melee'].options['conditions'])
        self.assertNotIn(wakfu_turn.AURA, models['distance'].options['conditions'])

    def test_a_hit_in_the_aura_gains_the_damage_share(self):
        aura = self.book.aura(BELLAPHONE)
        spells = self.book.spells(BELLAPHONE, LEVEL)
        stats = totals(**{wakfu_value.ELEMENTAL_MASTERY: 1000})
        held = wakfu_turn.best_turn(spells, MELEE, stats, conditions=(wakfu_turn.AURA,),
                                    aura=aura)
        plain = wakfu_turn.best_turn(spells, MELEE, stats, conditions=(wakfu_turn.AURA,),
                                     aura=aura._replace(damage=0))
        self.assertGreater(plain.damage, 0)
        self.assertAlmostEqual(1 + aura.damage / 100, held.damage / plain.damage)

    def test_a_row_on_targets_in_the_aura_counts_only_there(self):
        spells = self.book.spells(BELLAPHONE, LEVEL)
        gated = [row for spell in spells for row in spell.rows
                 if wakfu_turn.AURA in row.conditions]
        self.assertTrue(gated)
        accepted = frozenset(wakfu_turn.DEFAULT_CONDITIONS)
        for row in gated:
            self.assertFalse(wakfu_turn.lands(row, accepted))
            self.assertTrue(wakfu_turn.lands(row, accepted | {wakfu_turn.AURA}))

    def test_a_heal_in_the_aura_gains_the_heal_share(self):
        aura = self.book.aura(BELLAPHONE)
        spells = self.book.family_spells(BELLAPHONE, LEVEL, 'heal')
        stats = totals(heal_in_percent=1000)
        held = wakfu_turn.family_turn(spells, 'heal', MELEE, stats,
                                      conditions=(wakfu_turn.AURA,), aura=aura)
        plain = wakfu_turn.family_turn(spells, 'heal', MELEE, stats,
                                       conditions=(wakfu_turn.AURA,),
                                       aura=aura._replace(heal=0))
        self.assertGreater(plain.damage, 0)
        self.assertAlmostEqual(1 + aura.heal / 100, held.damage / plain.damage)

    def test_the_heal_share_of_the_aura_adds_to_the_heals_performed_of_the_build(self):
        aura = self.book.aura(BELLAPHONE)
        spells = self.book.family_spells(BELLAPHONE, LEVEL, 'heal')

        def healed(performed, held):
            return wakfu_turn.family_turn(
                spells, 'heal', MELEE, totals(**{wakfu_value.FINAL_HEAL: performed}),
                conditions=(wakfu_turn.AURA,), aura=held).damage

        plain = healed(0, aura._replace(heal=0))
        self.assertAlmostEqual((100 + 30 + aura.heal) / 100, healed(30, aura) / plain)

    def test_a_heal_row_gated_on_the_aura_cells_counts_only_in_it(self):
        aura = self.book.aura(BELLAPHONE)
        spells = self.book.family_spells(BELLAPHONE, LEVEL, 'heal')
        stats = totals(heal_in_percent=1000)
        inside = wakfu_turn.family_turn(spells, 'heal', MELEE, stats,
                                        conditions=(wakfu_turn.AURA,), aura=aura)
        outside = wakfu_turn.family_turn(spells, 'heal', MELEE, stats, aura=aura)
        gated = {entry[:2] for entry in inside.counted + inside.dropped} - \
            {entry[:2] for entry in outside.counted}
        self.assertTrue(gated)
        self.assertGreater(inside.damage, outside.damage)


class TheAuraNeedsItsOwnAreasTests(SimpleTestCase):
    def test_a_share_on_areas_the_class_never_tests_is_no_aura(self):
        conn = sqlite3.connect(':memory:')
        conn.executescript("""
            CREATE TABLE effects (id INTEGER PRIMARY KEY, action INTEGER, container_type TEXT,
                                  container INTEGER, params TEXT, criterion TEXT);
            CREATE TABLE effect_groups (group_id INTEGER, position INTEGER, effect INTEGER);
            CREATE TABLE client_spells (id INTEGER PRIMARY KEY, breed INTEGER);
            CREATE TABLE client_spell_effects (spell INTEGER, position INTEGER, effect INTEGER);
            INSERT INTO client_spells VALUES (1, 30);
            INSERT INTO client_spell_effects VALUES (1, 0, 10);
            INSERT INTO effects VALUES (10, 4, 'SPELL', 1, '[]',
                                        'CellContainsSpecificEffectArea(7, True)');
            INSERT INTO effects VALUES (20, 330, 'STATE', 5, '[]',
                                        'GetTeamId("triggeringTarget") <> GetTeamId("caster")');
            INSERT INTO effects VALUES (21, 330, 'GROUP', 20, '[]',
                                        'CellContainsSpecificEffectArea(8, True)');
            INSERT INTO effects VALUES (22, 1093, 'GROUP', 21, '[40.0, 0.0]', '');
            INSERT INTO effect_groups VALUES (20, 0, 21);
            INSERT INTO effect_groups VALUES (21, 0, 22);
        """)
        self.assertIsNone(wakfu_aura.class_aura(conn, 30))
        conn.execute("UPDATE effects SET criterion = 'CellContainsSpecificEffectArea(7, True)'"
                     " WHERE id = 21")
        self.assertEqual((frozenset((7,)), 40.0, 0, (22,)), wakfu_aura.class_aura(conn, 30))
