"""A turn never takes more of the resource of a class than the class has, and counts what the
runes give back. The records are invented unless a test says it reads the generated block."""

import collections
import itertools

from django.template.loader import render_to_string
from django.test import SimpleTestCase

from chardata import wakfu_page_turn
from fashionistapulp import wakfu_turn, wakfu_value

try:
    from fashionistapulp import wakfu_special_items as live
except ImportError:
    live = None

BREEZE = {'breed': 1, 'per_wp': 75, 'takes_wp': False, 'most': 1000, 'rune': 25,
          'spells': {1: ('fire', ()), 2: ('water', ()), 3: (None, (('fire', 25),)),
                     4: (None, ()), 5: (None, ((2, 50),))}}
COSTS = {3: (('breeze', 100, 100),), 4: (('breeze', 0, 100),), 5: (('breeze', 100, 100),)}
STASIS = {'breed': 2, 'per_wp': 0.5, 'takes_wp': True, 'most': None, 'rune': 0,
          'spells': {1: ('fire', ()), 2: ('fire', ())}}


def breeze(wp=2):
    return wakfu_turn.ClassGauge('breeze', BREEZE, COSTS, wp)


class TheGaugeTests(SimpleTestCase):
    def test_it_starts_at_what_the_wp_fill_and_never_above_the_most(self):
        self.assertEqual([150, 450, 1000], [breeze(wp).start for wp in (2, 6, 20)])

    def test_half_the_wp_turn_into_the_other_resource_rounded_down(self):
        found = [wakfu_turn.ClassGauge('stasis', STASIS, {}, wp) for wp in (6, 7)]
        self.assertEqual([(3, 3), (3, 3)], [(one.start, one.wp_taken) for one in found])

    def test_an_element_makes_its_rune_once(self):
        left, runes = breeze().cast(1, 100, frozenset())
        self.assertEqual((125, {'fire'}), (left, runes))
        self.assertEqual((125, {'fire'}), breeze().cast(1, left, runes))

    def test_a_rune_used_up_gives_back(self):
        self.assertEqual((25, frozenset()), breeze().cast(3, 100, frozenset({'fire'})))
        self.assertEqual((0, {'water'}), breeze().cast(3, 100, frozenset({'water'})))
        self.assertEqual((50, frozenset()), breeze().cast(5, 100, frozenset({'fire', 'water'})))

    def test_a_cost_per_rune_follows_the_runes_held(self):
        self.assertEqual([0, 25, 50], [breeze().cost(4, held) for held in (0, 1, 2)])

    def test_a_spent_wp_takes_its_share(self):
        self.assertEqual(175, breeze().cost(3, wp=1))

    def test_too_little_left_refuses_the_cast(self):
        self.assertIsNone(breeze().cast(3, 99, frozenset()))


class TheOrderTests(SimpleTestCase):
    def test_the_casts_come_back_in_an_order_that_can_be_played(self):
        self.assertEqual((1, 3, 1, 3), breeze(2).order((3, 3, 1, 1), {}))
        gauge = breeze()
        left, runes = gauge.start, frozenset()
        for ident in gauge.order((3, 1, 1, 2), {}):
            left, runes = gauge.cast(ident, left, runes)
        self.assertGreaterEqual(left, 0)

    def test_no_order_is_none(self):
        self.assertIsNone(breeze().order((3, 3, 3), {}))

    def test_the_account_gives_what_is_taken_and_what_comes_back(self):
        gauge = breeze(3)
        self.assertEqual({'name': 'breeze', 'wp': 3, 'start': 225, 'spent': 200, 'back': 75},
                         gauge.account((1, 3, 1, 3), {}))
        self.assertIsNone(gauge.account((1, 1), {}))


class TheBestCastsTests(SimpleTestCase):
    OPTIONS = [(3, 100.0, (2, 0, 0), 5), (1, 30.0, (2, 0, 0), 5), (2, 20.0, (1, 0, 0), 2)]

    def brute_force(self, ap, gauge):
        best = 0.0
        for times in itertools.product(*(range(one[3] + 1) for one in self.OPTIONS)):
            casts = tuple(one[0] for one, count in zip(self.OPTIONS, times) for _ in range(count))
            if (sum(one[2][0] * count for one, count in zip(self.OPTIONS, times)) <= ap
                    and any(self.playable(order, gauge)
                            for order in set(itertools.permutations(casts)))):
                best = max(best, sum(one[1] * count for one, count in zip(self.OPTIONS, times)))
        return best

    @staticmethod
    def playable(order, gauge):
        left, runes = gauge.start, frozenset()
        for ident in order:
            after = gauge.cast(ident, left, runes)
            if after is None:
                return False
            left, runes = after
        return True

    def test_the_casts_match_a_brute_force(self):
        for wp, ap in itertools.product((1, 2, 3), (4, 8)):
            with self.subTest(wp=wp, ap=ap):
                gauge = breeze(wp)
                worth, casts = wakfu_turn.rotation(self.OPTIONS, ap, 0, 0, gauge=gauge)
                self.assertTrue(self.playable(casts, gauge))
                self.assertAlmostEqual(self.brute_force(ap, gauge), worth)

    def test_without_a_gauge_nothing_changes(self):
        self.assertEqual((500.0, (3,) * 5), wakfu_turn.rotation(self.OPTIONS, 10, 0, 0))


class TheClassesOfTheGameTests(SimpleTestCase):
    def setUp(self):
        if live is None or not hasattr(live, 'GAUGES'):
            self.skipTest('generated Wakfu block is absent')

    def test_the_block_holds_the_two_resources_a_spell_costs(self):
        self.assertEqual({one[0] for costs in live.SPELL_COSTS.values() for one in costs},
                         set(live.GAUGES))
        self.assertEqual({'huppermage_resource': (19, 75, 25), 'sp': (16, 0.5, 0)},
                         {name: (one['breed'], one['per_wp'], one['rune'])
                          for name, one in live.GAUGES.items()})

    def test_the_turn_of_a_huppermage_can_be_played(self):
        spells = wakfu_turn.SpellBook().spells(19, 245)
        totals = collections.Counter({'ap': 16, 'wp': 6, 'mp': 4, 'dmg_in_percent': 1000})
        turn = wakfu_turn.best_turn(
            spells, wakfu_value.Role(('fire', 'water', 'earth', 'air'), 'melee', 'single'),
            totals, **wakfu_turn.game_limits(245))
        gauge = wakfu_turn.class_gauge(spells, totals)
        left, runes = gauge.start, frozenset()
        for ident in turn.casts:
            left, runes = gauge.cast(ident, left, runes)
            self.assertGreaterEqual(left, 0)
        self.assertEqual(450, turn.settings['gauge']['start'])

    def test_another_class_has_none(self):
        self.assertIsNone(wakfu_turn.class_gauge(wakfu_turn.SpellBook().spells(1, 245),
                                                 {'wp': 6}))


class ThePageSaysItTests(SimpleTestCase):
    def text(self, **settings):
        found = wakfu_page_turn.Found(
            collections.namedtuple('Turn', 'settings')({'gauge': settings or None}), {},
            'melee', 1)
        gauge = wakfu_page_turn.gauge(found)
        return gauge and ' '.join(render_to_string('chardata/wakfu/turn_gauge.html',
                                                   {'gauge': gauge}).split())

    def test_what_the_turn_takes(self):
        text = self.text(name='huppermage_resource', wp=6, start=450, spent=300, back=50)
        self.assertIn('Quadramental Breeze: 450 at the start of the fight, from 6 WP. '
                      'This turn takes 300.', text)
        self.assertNotIn('runes', text)

    def test_the_runes_when_the_turn_needs_them(self):
        self.assertIn('give 100 back', self.text(
            name='huppermage_resource', wp=6, start=450, spent=500, back=100))

    def test_nothing_for_a_turn_that_takes_nothing(self):
        self.assertIsNone(self.text())
