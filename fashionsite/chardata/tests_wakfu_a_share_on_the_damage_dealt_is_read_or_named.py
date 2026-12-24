import sys
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'itemscraper'))

import generate_wakfu_special_items as generator  # noqa: E402

try:
    from fashionistapulp import wakfu_special_items as block
except ImportError:
    block = None

DAMAGE, HEALS, ARMOR = 2, 1, 2235
FIRE, LIGHT = 5, 11
GIVEN, RECEIVED = (1, 5, 2), (2, 2, 4)
THEORY_OF_MATTER = 6000


def triggers(when=(), turn=(), start=()):
    return [list(when), [], [], list(turn), [], list(start), []]


def effect(ident, action, params=(0, 0), criterion='', armed=None, bytes_=GIVEN):
    side, target, caster = bytes_
    return {'id': ident, 'action_id': action, 'params': list(params), 'criterion': criterion,
            'triggers': armed or triggers(), 'min_level': 0, 'max_level': 32767,
            'trigger_side': side, 'trigger_target': target, 'trigger_caster': caster}


def entry_of(*effects):
    """The entry of an invented state whose effects are nested one in the other."""
    return entry_of_groups(effects, [effects[0]['id']], zip(effects, effects[1:]))


def entry_of_two(effects):
    """The entry of an invented state with two effects, each with one inside."""
    return entry_of_groups(effects, [effects[0]['id'], effects[2]['id']],
                           (effects[:2], effects[2:]))


def entry_of_groups(effects, roots, nested):
    groups = [{'id': outer['id'], 'effect_ids': [inner['id']]} for outer, inner in nested]
    states = [{'id': 1, 'bcw': '', 'effect_ids': roots, 'max_level': 0}]
    texts = {'texts': {'state_names': {'en': {}}, 'state_descriptions': {'en': {}},
                       'spell_names': {'en': {}}, 'effect_texts': {'en': {}},
                       'action_texts': {'en': {'330': 'group'}}}}
    tables = generator.Tables(
        {'effects': list(effects), 'groups': groups, 'states': states, 'spells': []},
        texts, {'characteristics': {}})
    return tables.entry(tables.states[1]['effect_ids'], {1})[0]


def listener(when, criterion='', bytes_=GIVEN, turn=()):
    return effect(10, 330, criterion=criterion, armed=triggers(when, turn), bytes_=bytes_)


class AnEffectOnEveryHitTheBearerDealsIsALineTests(TestCase):
    def test_a_share_on_the_damage_dealt_is_damage_inflicted(self):
        entry = entry_of(listener([DAMAGE]), effect(11, 1093, (-50, 0)))
        self.assertEqual([('A', 'final_dmg_in_percent', -50, 0, ())], entry['lines'])
        self.assertEqual([], entry['uncounted'])

    def test_a_share_on_damage_and_heals_is_one_line_of_each(self):
        entry = entry_of(listener([DAMAGE, HEALS]), effect(11, 1093, (0, 3)))
        self.assertEqual({('A', 'final_dmg_in_percent', 0, 3, ()),
                          ('A', 'final_heal_in_percent', 0, 3, ())}, set(entry['lines']))

    def test_a_criterion_about_the_build_guards_the_line(self):
        entry = entry_of(listener([DAMAGE], 'GetLevel("caster") >= 100'),
                         effect(11, 1093, (10, 0)))
        self.assertEqual([('B', 'final_dmg_in_percent', 10, 0, (0,))], entry['lines'])

    def test_a_share_on_some_hits_is_the_line_of_those_hits(self):
        critical = 'IsTriggeringEffectCritical()'
        for criterion, key in ((critical, 'final_%s_critical_percent'),
                               ('not ' + critical, 'final_%s_normal_percent')):
            entry = entry_of(listener([DAMAGE, HEALS]), effect(11, 1093, (0, 2), criterion))
            self.assertEqual({('A', key % kind, 0, 2, ()) for kind in ('dmg', 'heal')},
                             set(entry['lines']))
        entry = entry_of(listener([DAMAGE], 'IsActivatedByElement(6)'),
                         effect(11, 1093, (-10, 0)))
        self.assertEqual([('A', 'final_dmg_light_percent', -10, 0, ())], entry['lines'])

    def test_the_other_tests_of_a_share_on_some_hits_still_guard_it(self):
        entry = entry_of(
            listener([DAMAGE], 'GetLevel("caster") >= 100'),
            effect(11, 1093, (10, 0), 'not HasState(7)\r\nand IsTriggeringEffectCritical()'))
        self.assertEqual([('B', 'final_dmg_critical_percent', 10, 0, (0,))], entry['lines'])

    def test_a_share_on_one_hit_or_another_state_of_the_fight_is_not_counted(self):
        for criterion in ('IsTriggeringEffectCritical() or HasState(7)',
                          'IsTriggeringEffectCritical() and HasState(7)',
                          'IsActivatedByElement(1)'):
            with self.subTest(criterion=criterion):
                entry = entry_of(listener([DAMAGE]), effect(11, 1093, (10, 0), criterion))
                self.assertEqual([], entry['lines'])
                self.assertEqual(1, len(entry['uncounted']))


def highest(element, *others):
    return 'not HasState(6500)\nand ' + ' and '.join(
        'GetCharac("DMG_%s_PERCENT") >= GetCharac("DMG_%s_PERCENT")' % (element, other)
        for other in others)


class AShareOnAnElementIsTheLineOfItsHitsTests(TestCase):
    def two_listeners(self, criterion, share=(0, 4)):
        effects = [effect(10, 330, armed=triggers([FIRE])), effect(11, 1093, (0, 4)),
                   effect(20, 330, armed=triggers([LIGHT])), effect(21, 1093, share, criterion)]
        return entry_of_two(effects)

    def test_the_share_on_light_of_the_best_element_is_part_of_the_line(self):
        entry = self.two_listeners(highest('FIRE', 'WATER', 'EARTH', 'AIR'))
        self.assertEqual([('A', 'final_dmg_fire_percent', 0, 4, ())], entry['lines'])
        self.assertEqual([], entry['uncounted'])

    def test_another_test_or_another_value_on_light_leaves_the_share_out(self):
        for criterion, share in ((highest('WATER', 'FIRE', 'EARTH', 'AIR'), (0, 4)),
                                 (highest('FIRE', 'WATER', 'EARTH'), (0, 4)),
                                 (highest('FIRE', 'WATER', 'EARTH', 'AIR'), (0, 2)),
                                 (highest('FIRE', 'WATER', 'EARTH', 'AIR') + ' and HasState(7)',
                                  (0, 4))):
            with self.subTest(criterion=criterion, share=share):
                entry = self.two_listeners(criterion, share)
                self.assertEqual([], entry['lines'])
                self.assertEqual(2, len(entry['uncounted']))


class AnEffectTheModelCannotReadIsNamedWithItsValueTests(TestCase):
    def named(self, *effects):
        entry = entry_of(*effects)
        self.assertEqual([], entry['lines'])
        self.assertEqual([1093], [action for _family, action, _why in entry['uncounted']])
        return entry['uncounted'][0][2]

    def test_a_share_on_the_damage_received(self):
        self.assertEqual('a1093: -20% on the damage or heals received', self.named(
            listener([DAMAGE], bytes_=RECEIVED), effect(11, 1093, (-20, 0))))

    def test_a_share_on_the_armor_given(self):
        self.assertEqual(
            'a1093: 30% on the damage, heals or armor of a trigger that is not modelled',
            self.named(listener([HEALS, ARMOR]), effect(11, 1093, (30, 0))))

    def test_a_share_under_no_trigger(self):
        self.assertEqual(
            'a1093: 2 x level% on the damage, heals or armor of a trigger that is not modelled',
            self.named(effect(10, 330, armed=triggers(start=[1028])), effect(11, 1093, (0, 2))))

    def test_a_share_that_asks_for_something_of_the_target(self):
        self.assertEqual(
            'a1093: 5 + 2 x level% on the damage or heals dealt, under a criterion about '
            'the target',
            self.named(listener([DAMAGE], 'GetCharac("ARMOR", "target") > 0'),
                       effect(11, 1093, (5, 2))))

    def test_a_share_the_fight_opens(self):
        self.assertIn('final_dmg_in_percent', self.named(
            effect(9, 330, armed=triggers(turn=[2180])), listener([DAMAGE]),
            effect(11, 1093, (-50, 0))))


class TheLiveStatesGiveWhatTheirDamageAndHealSharesSayTests(TestCase):
    def setUp(self):
        if block is None:
            self.skipTest('no wakfu_special_items.py; run '
                          'itemscraper/generate_wakfu_special_items.py')

    def test_theory_of_matter_takes_fifty_percent_of_the_damage_and_heals_once(self):
        found = {}
        for _family, key, fixed, per_level, _guards in block.STATES[THEORY_OF_MATTER]['lines']:
            found.setdefault(key, []).append((fixed, per_level))
        self.assertEqual({'ferocity': [(0, 50)], 'final_dmg_in_percent': [(-50, 0)],
                          'final_heal_in_percent': [(-50, 0)]}, found)

    def test_the_states_whose_share_depends_on_the_fight_name_it(self):
        for state in (5443, 6705, 6706, 6821):
            with self.subTest(state=block.STATES[state]['name']):
                self.assertIn(1093, [action for _family, action, _why
                                     in block.STATES[state]['uncounted']])

    def test_the_sublimations_of_one_element_give_their_share_there(self):
        for state, element in ((8518, 'fire'), (8519, 'water'), (8520, 'earth'), (8521, 'air')):
            with self.subTest(element=element):
                self.assertEqual([('A', 'final_dmg_%s_percent' % element, 0, 4, ())],
                                 block.STATES[state]['lines'])
                self.assertEqual(1, len(block.STATES[state]['uncounted']))
