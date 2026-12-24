import types
from unittest import mock

from django.test import SimpleTestCase

from chardata import wakfu_spells_data as data
from chardata import wakfu_spells_view as view

ARMOR = 'armor'


def spell(ident, rows=()):
    return types.SimpleNamespace(id=ident, rows=rows, skipped=())


class ASpellWhoseArmorHasNoRowIsNamedTests(SimpleTestCase):
    def left_out(self, texts, figures=(), passives=()):
        idx = types.SimpleNamespace(
            by_breed={1: tuple(texts)},
            spells={one: types.SimpleNamespace(passive=one in passives) for one in texts})
        with mock.patch.object(data, 'figures',
                               lambda *a: types.SimpleNamespace(armor=tuple(figures))), \
                mock.patch.object(data, 'english_lines', lambda class_id: texts), \
                mock.patch.object(view, '_plain_rows', lambda *a: {}):
            return view._left_out(1, ARMOR, idx)

    def test_a_spell_the_figures_do_not_hold_is_named(self):
        self.assertEqual({10}, self.left_out({10: ['120 Armor']}))

    def test_a_spell_with_a_row_or_a_passive_is_not(self):
        texts = {10: ['120 Armor'], 11: ['120 Armor']}
        self.assertEqual(set(), self.left_out(texts, [spell(10, rows=(object(),))], {11}))

    def test_a_line_that_only_speaks_of_armor_gives_none(self):
        for line in ('Penetrates Armor', 'If the target has Armor', 'Armor is doubled',
                     'Damage: 80 (on Armor)', '10% Armor given', 'Removes 50 Armor',
                     '40% of damage inflicted is converted into Armor on the target',
                     'If the Sacrier has 25% or more of their max HP as Armor:'):
            with self.subTest(line=line):
                self.assertEqual([], data.lines_that_give([line], ARMOR))

    def test_a_line_that_gives_armor_under_a_condition_gives_it(self):
        line = 'If no WP have been spent, 1 WP and 1,983 Armor'
        self.assertEqual([line], data.lines_that_give([line], ARMOR))
