import os
import types

from django.test import SimpleTestCase, TestCase

from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_deck
from chardata import wakfu_spells_data as spells
from chardata.wakfu_flag_for_tests import wakfu_flag
from fashionistapulp import wakfu_turn, wakfu_value

LEVELS = (50, 125, 245)


class ABoundedRotationTests(SimpleTestCase):
    def test_a_spell_without_a_limit_is_cast_as_often_as_the_points_pay(self):
        limits = {1: 2, 2: None}
        self.assertEqual(2, wakfu_turn.most_casts(limits, 1, (3, 0, 0), (12, 1, 4), 3))
        self.assertEqual(4, wakfu_turn.most_casts(limits, 2, (3, 0, 0), (12, 1, 4), 3))
        self.assertEqual(1, wakfu_turn.most_casts(limits, 2, (3, 1, 0), (12, 1, 4), 3))
        self.assertEqual(3, wakfu_turn.most_casts(limits, 2, (0, 0, 0), (12, 1, 4), 3))
        self.assertEqual(3, wakfu_turn.most_casts(limits, 9, (3, 0, 0), (12, 1, 4), 3))
        self.assertEqual(3, wakfu_turn.most_casts(None, 1, (3, 0, 0), (12, 1, 4), 3))

    def test_a_turn_holds_no_more_different_spells_than_slots(self):
        options = [(1, 10.0, (2, 0, 0), 1), (2, 9.0, (2, 0, 0), 1), (3, 5.0, (2, 0, 0), 3)]
        self.assertEqual((29.0, (1, 2, 3, 3)), wakfu_turn.rotation(options, 8, 0, 0))
        self.assertEqual((25.0, (1, 3, 3, 3)), wakfu_turn.rotation(options, 8, 0, 0, slots=2))
        self.assertEqual((15.0, (3, 3, 3)), wakfu_turn.rotation(options, 8, 0, 0, slots=1))


class AWakfuTurnStaysWithinTheCastsTheGameAllowsTests(TestCase):
    def setUp(self):
        if not os.path.exists(data.database_path()):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')
        self.index = spells.index('en')
        self.limits = spells.cast_limits(self.index)
        if not self.limits:
            self.skipTest('no cast limits; run generate_wakfu_special_items.py')

    def test_every_class_spell_with_a_cost_has_its_limits(self):
        for spell in self.index.spells.values():
            if spell.ap or spell.mp or spell.wp:
                self.assertIsNotNone(spell.casts, spell.id)
                self.assertIn(spell.id, self.limits)

    def test_no_turn_casts_a_spell_more_than_the_game_allows(self):
        totals = {'ap': 16, 'mp': 6, 'wp': 6, 'dmg_in_percent': 300}
        checked = 0
        for class_id, _name in self.index.classes:
            for level in LEVELS:
                figures, slots = spells.figures(class_id, level), wakfu_deck.slots_open(level)[0]
                for reach in ('melee', 'distance'):
                    turns = [wakfu_turn.best_turn(
                        figures.damage, wakfu_value.DamageDealer((element,), reach), totals,
                        limits=self.limits, slots=slots) for element in wakfu_value.ELEMENTS]
                    role = types.SimpleNamespace(reach=reach, elements=(), movement=None)
                    turns += [wakfu_turn.family_turn(
                        held, family, role, totals, limits=self.limits, slots=slots)
                        for family, held in (('heal', figures.heal), ('armor', figures.armor))]
                    for turn in turns:
                        self.assertLessEqual(len(set(turn.casts)), slots)
                        for ident in set(turn.casts):
                            times = turn.casts.count(ident)
                            per_turn, per_target, cooldown = self.index.spells[ident].casts
                            self.assertTrue(times <= (per_turn or times)
                                            and times <= (per_target or times)
                                            and (not cooldown or times == 1),
                                            (class_id, level, ident, times))
                            checked += 1
        self.assertGreater(checked, 500)

    def test_the_class_page_shows_the_uses_of_a_spell(self):
        spell = next(one for one in self.index.spells.values()
                     if one.casts and one.casts[0] == 2 and one.breed == 8)
        with wakfu_flag(True):
            response = self.client.get('/wakfu/spells/', follow=True)
            self.assertEqual(200, response.status_code)
            path = next(one for one in response.content.decode('utf-8').split('"')
                        if one.startswith('/wakfu/spells/class/8-'))
            html = self.client.get(path).content.decode('utf-8')
        self.assertIn(spell.name, html)
        self.assertIn('2 uses per turn', html)
        self.assertNotIn('None', html.split('<main', 1)[-1])
