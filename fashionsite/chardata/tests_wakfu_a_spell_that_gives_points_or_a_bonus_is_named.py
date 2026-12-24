import contextlib
import sqlite3
import types

from django.test import SimpleTestCase

from chardata.tests_wakfu_turn_counts_rows_under_the_roles_conditions import InventedSpells
from fashionistapulp import wakfu_turn


def spell(ident, *mechanics):
    return types.SimpleNamespace(id=ident, gap=None, unread=(), skipped=(), mechanics=mechanics)


class ASpellThatGivesPointsOrABonusIsNamedTests(SimpleTestCase):
    def test_the_points_and_bonuses_of_the_caster_are_read(self):
        for shown, keys in (
                ('Lanceur : - 2 PA', (wakfu_turn.GAIN,)),
                ('Rend 1 PW', (wakfu_turn.GAIN,)),
                ('Lanceur : - 20 % Dommages infligés', (wakfu_turn.BONUS,)),
                ('Lanceur : - 15 % Coup critique', (wakfu_turn.BONUS, wakfu_turn.HEAL_BONUS)),
                ('Lanceur : - 25 % Soins réalisés', (wakfu_turn.HEAL_BONUS,))):
            with self.subTest(shown=shown):
                self.assertEqual(keys, wakfu_turn.gives(shown))

    def test_a_cost_a_loss_and_what_an_ally_gets_are_not(self):
        for shown in ('Coûte 1 PA de moins', 'Ennemi : - -2 PA', 'Consomme 1 PW',
                      'Allié : 20 % Dommages infligés', '-20 % Dommages infligés',
                      'Vole 10 % Coup critique', '', None):
            with self.subTest(shown=shown):
                self.assertEqual((), wakfu_turn.gives(shown))

    def test_each_turn_names_only_what_would_raise_it(self):
        given = tuple((key, wakfu_turn.LABELS[key], (ident,)) for key, ident in (
            (wakfu_turn.GAIN, 1), (wakfu_turn.BONUS, 2), (wakfu_turn.HEAL_BONUS, 3)))
        for family, wanted in (('heal', {wakfu_turn.GAIN, wakfu_turn.HEAL_BONUS}),
                               ('armor', {wakfu_turn.GAIN})):
            with self.subTest(family=family):
                self.assertEqual(wanted, {key for _ids, key, _name in wakfu_turn._family_unmodelled(
                    (), given, family=family)})
        self.assertEqual({wakfu_turn.GAIN, wakfu_turn.BONUS},
                         {key for _ids, key, _name in wakfu_turn._unmodelled((), given)})

    def test_a_bonus_already_told_of_a_spell_is_not_told_twice(self):
        given = ((wakfu_turn.BONUS, wakfu_turn.LABELS[wakfu_turn.BONUS], (1, 2)),)
        out = wakfu_turn._unmodelled((spell(1, ('damage bonus', '')),), given)
        self.assertEqual([(2,)], [ids for ids, key, _name in out if key == wakfu_turn.BONUS])


class TheActiveSpellsOfTheClassAreReadTests(SimpleTestCase):
    def test_a_spell_without_a_cost_the_client_does_not_hold_is_not_one(self):
        cast = (None, 2, None, None, None, {245: []})
        spells = InventedSpells({30: cast, 31: (None, None, None, None, None, {245: []}), 32: cast})
        self.addCleanup(spells.remove)
        with contextlib.closing(sqlite3.connect(spells.path)) as conn:
            conn.execute("UPDATE spell_text SET shown = 'Lanceur : - 2 PA' WHERE spell IN (30, 31)")
            conn.commit()
        with contextlib.closing(spells.book()) as book:
            self.assertEqual(((wakfu_turn.GAIN, wakfu_turn.LABELS[wakfu_turn.GAIN], (30,)),),
                             book.given(spells.CLASS, 245))
