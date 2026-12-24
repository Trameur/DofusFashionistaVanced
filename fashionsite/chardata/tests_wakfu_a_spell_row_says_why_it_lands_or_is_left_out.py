"""The heal and armor rows of a spell's table: the ones the client switched off, the copies, the
passive a row needs, and the note on a heal the table does not hold."""

import types

from django.test import SimpleTestCase

from chardata import wakfu_spells_data as data
from chardata.wakfu_spells_view import UNNAMED_CONDITION, _shown_rows
from fashionistapulp import wakfu_criteria, wakfu_family

PASSIVE = 5
IDX = types.SimpleNamespace(spells={PASSIVE: types.SimpleNamespace(name='Invented Passive')})
UNNAMED = [str(UNNAMED_CONDITION)]


def row(ident, base, *trees):
    return wakfu_family.FamilyRow(ident, 1, 'fire', base, base, 'client', trees)


def in_deck(spell):
    return wakfu_criteria.Call('IsSpellInDeck', (spell,))


class TheRowsOfATableSayWhatTheyNeedTests(SimpleTestCase):
    def shown(self, rows, plain=()):
        return [(one.id, marks) for one, marks in _shown_rows(rows, plain, IDX)]

    def test_a_row_the_client_switched_off_is_left_out(self):
        self.assertEqual([(1, [])], self.shown(
            [row(1, 50), row(2, 80, wakfu_criteria.Const(False))], plain=(1, 2)))

    def test_a_row_of_a_passive_names_it(self):
        self.assertEqual([(1, []), (2, ['with Invented Passive in the deck'])], self.shown(
            [row(1, 50), row(2, 25, in_deck(PASSIVE))], plain=(1,)))
        both = wakfu_criteria.And((in_deck(PASSIVE), wakfu_criteria.Call('IsBreed', ('IOP',))))
        self.assertEqual([PASSIVE], wakfu_family.passives_asked(row(3, 25, both)))

    def test_a_copy_of_a_row_that_always_lands_is_left_out_and_another_figure_stays(self):
        self.assertEqual([(1, []), (3, UNNAMED)], self.shown(
            [row(1, 50), row(2, 50), row(3, 70), row(4, 70)], plain=(1,)))


class TheTextTellsWhetherAHealIsMissingTests(SimpleTestCase):
    def test_a_heal_with_its_figure_in_the_table_is_not_missing(self):
        self.assertFalse(data.heals_left_out(['Heal: 50', 'Damage: 80'], [50]))

    def test_a_second_heal_of_the_same_figure_is_missing(self):
        lines = ['Heal: 50', 'Heals the caster: 50']
        self.assertTrue(data.heals_left_out(lines, [50]))
        self.assertFalse(data.heals_left_out(lines, [50, 50]))

    def test_a_line_that_only_speaks_of_heals_or_armor_gives_none(self):
        lines = ['-20% Heals received', '10% Armor given', 'Removes 50 Armor']
        self.assertFalse(data.heals_left_out(lines, []))
        self.assertEqual([], data.lines_that_give(lines, 'armor'))
