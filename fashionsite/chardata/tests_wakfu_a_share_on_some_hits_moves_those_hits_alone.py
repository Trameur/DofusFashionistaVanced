"""A percent of damage or heals on critical, normal or Light hits only, in the turn and its
weights."""

import collections

from django.test import SimpleTestCase

from fashionistapulp import wakfu_family, wakfu_turn, wakfu_value

NONE = frozenset()


def row(element):
    return wakfu_turn.Row(0, element, 100, 125, 'client', NONE, NONE, 'hit', 1, None, '',
                          collections.Counter(), 'client', False)


def spell(element):
    return wakfu_turn.Spell(1, 'spell', 'fire', 3, 0, 0, 1, 5, (row(element),), (), True, (), 1,
                            None)


def points(**more):
    return collections.Counter(dict({'ap': 3, 'dmg_in_percent': 200, 'ferocity': 40}, **more))


class AShareOnSomeHitsMovesThoseHitsAloneTests(SimpleTestCase):
    def hit(self, element='fire', chance=0, inflicted=0, **more):
        return wakfu_turn._hit(row(element), points(**more), 'distance', 'front', NONE, inflicted,
                               chance)

    def heal(self, chance=0, performed=0, **more):
        healing = wakfu_family.FamilyRow(1, 1, 'fire', 100, 125, 'client')
        return wakfu_turn._heal_worth(healing, spell('fire'), points(**more), 'distance',
                                      NONE, chance, performed)

    def test_the_share_on_critical_hits_leaves_a_normal_hit_as_it_was(self):
        self.assertEqual(self.hit(), self.hit(final_dmg_critical_percent=50))
        self.assertAlmostEqual(self.hit(chance=1, inflicted=50),
                               self.hit(chance=1, final_dmg_critical_percent=50))
        self.assertLess(self.hit(chance=1), self.hit(chance=1, final_dmg_critical_percent=50))

    def test_the_share_on_normal_hits_leaves_a_critical_hit_as_it_was(self):
        self.assertEqual(self.hit(chance=1), self.hit(chance=1, final_dmg_normal_percent=50))
        self.assertAlmostEqual(self.hit(inflicted=50), self.hit(final_dmg_normal_percent=50))
        self.assertLess(self.hit(), self.hit(final_dmg_normal_percent=50))

    def test_the_share_on_light_leaves_the_hits_of_an_element_as_they_were(self):
        self.assertEqual(self.hit(), self.hit(final_dmg_light_percent=-10))
        self.assertAlmostEqual(self.hit('light', inflicted=-10),
                               self.hit('light', final_dmg_light_percent=-10))
        self.assertGreater(self.hit('light'), self.hit('light', final_dmg_light_percent=-10))

    def test_the_share_on_an_element_moves_the_hits_of_that_element(self):
        self.assertEqual(self.hit(), self.hit(final_dmg_water_percent=16))
        self.assertAlmostEqual(self.hit(inflicted=16), self.hit(final_dmg_fire_percent=16))
        self.assertLess(self.hit(), self.hit(final_dmg_fire_percent=16))

    def test_the_share_on_an_element_moves_light_where_that_element_is_the_best(self):
        water = {'dmg_water_percent': 100}
        self.assertEqual(self.hit('light', **water),
                         self.hit('light', final_dmg_fire_percent=16, **water))
        self.assertAlmostEqual(self.hit('light', inflicted=16, **water),
                               self.hit('light', final_dmg_water_percent=16, **water))

    def test_fire_then_water_then_earth_takes_light_on_a_tie(self):
        for order in (('fire', 'water', 'earth', 'air'), ('water', 'earth', 'air'),
                      ('earth', 'air'), ('air',)):
            tied = {'dmg_%s_percent' % element: 100 for element in order}
            for element in order:
                moved = self.hit('light', **dict(tied, **{
                    'final_dmg_%s_percent' % element: 16})) > self.hit('light', **tied)
                self.assertEqual(element == order[0], moved, (order, element))

    def test_the_heals_follow_the_same_split(self):
        more = {'final_heal_critical_percent': -10, 'final_heal_normal_percent': 10}
        self.assertAlmostEqual(self.heal(performed=10), self.heal(**more))
        self.assertAlmostEqual(self.heal(chance=1, performed=-10), self.heal(chance=1, **more))

    def test_the_weights_of_a_turn_hold_the_gain_of_a_point_of_each(self):
        role = wakfu_value.Role(('fire',), 'distance')
        found = {}
        for element in ('fire', 'light'):
            model = wakfu_turn.TurnModel([spell(element)], role, casts_per_spell=1)
            found[element] = model.weights(points())
            for key in (wakfu_value.NORMAL_DAMAGE, wakfu_value.CRITICAL_DAMAGE,
                        wakfu_value.ELEMENT_DAMAGE['fire']):
                gain = model.damage(points(**{key: 1})) / model.damage(points()) - 1
                self.assertAlmostEqual(100 * gain, found[element][key], places=6,
                                       msg=(element, key))
        self.assertGreater(found['light'][wakfu_value.LIGHT_DAMAGE], 0)
        self.assertNotIn(wakfu_value.LIGHT_DAMAGE, found['fire'])
        self.assertNotIn(wakfu_value.ELEMENT_DAMAGE['water'], found['fire'])
