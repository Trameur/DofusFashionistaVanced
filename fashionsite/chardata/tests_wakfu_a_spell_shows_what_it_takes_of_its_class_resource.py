import sys
from pathlib import Path

from django.test import SimpleTestCase

from chardata import wakfu_spells_data as data
from chardata.wakfu_spells_view import _spell_context

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'itemscraper'))

import generate_wakfu_special_items as generator  # noqa: E402
import wakfu_client  # noqa: E402

BREEZE, STASIS, OTHER = 90, 91, 92
CHARACTERISTICS = {'HUPPERMAGE_RESOURCE': BREEZE, 'SP': STASIS, 'RAGE': OTHER}


def record(ident, base=(), *cases):
    return wakfu_client.SpellCostRecord(ident, base, cases)


class TheCostsAreReadWithTheirSignTests(SimpleTestCase):
    def costs(self, *records):
        return generator.spell_costs(records, CHARACTERISTICS)

    def test_each_resource_is_what_a_cast_takes(self):
        self.assertEqual(
            {1: (('huppermage_resource', 50, 50),), 2: (('sp', 3, 3),)},
            self.costs(record(1, ((BREEZE, -50, 0),)), record(2, ((STASIS, 3, 0),))))

    def test_a_case_gives_the_least_and_the_most(self):
        self.assertEqual({1: (('huppermage_resource', 0, 100),)}, self.costs(
            record(1, (), ((BREEZE, -25, 0),), ((BREEZE, -100, 0),))))

    def test_a_cost_that_is_not_understood_stops_the_generator(self):
        for one in ((BREEZE, 50, 0), (STASIS, -1, 0), (STASIS, 1, 0.5), (OTHER, 5, 0)):
            with self.subTest(cost=one), self.assertRaises(generator.GeneratorError):
                self.costs(record(1, (one,)))


class TheCardShowsTheResourceTests(SimpleTestCase):
    def chips(self, *resources):
        spell = data.SpellText(1, 1, 'Invented', '', (), (), None, 'fire', False, 3, 0, 0, 1, 5,
                               1, None, resources)
        idx = data.Index('en', (), {}, {}, {}, {})
        return [(one['label'], one['value']) for one in _spell_context(spell, 200, idx)['costs']]

    def test_the_resource_comes_after_the_action_points(self):
        self.assertEqual([('AP', 3), ('Stasis Points', 2)], self.chips(('sp', 2, 2)))
        self.assertEqual([('AP', 3), ('Quadramental Breeze', '0-100')],
                         self.chips(('huppermage_resource', 0, 100)))
        self.assertEqual([('AP', 3), ('Stasis Point', 1)], self.chips(('sp', 1, 1)))
        self.assertEqual([('AP', 3)], self.chips())
