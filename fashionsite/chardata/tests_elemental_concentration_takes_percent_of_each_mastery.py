import collections

from django.test import SimpleTestCase

from fashionistapulp import wakfu_sublimations

LEVEL = 245
ELEMENTAL_CONCENTRATION = 5449
MASTERIES = ('dmg_in_percent',) + tuple(
    'dmg_%s_percent' % name for name in ('fire', 'water', 'earth', 'air'))


class ElementalConcentrationTakesPercentOfEachMasteryTests(SimpleTestCase):
    """The state's text: 30% generic mastery lost, then 30% more off the elements that are not
    the best one."""

    def setUp(self):
        block = wakfu_sublimations.load()
        if block is None:
            self.skipTest('generate_wakfu_special_items.py has not been run')
        self.worn = [(wakfu_sublimations.SUBLIMATION, ident)
                     for ident, (state, *_rest) in block.SUBLIMATIONS.items()
                     if state == ELEMENTAL_CONCENTRATION]
        self.assertEqual(1, len(self.worn))

    def shown(self, generic, **elements):
        """What each element is worth in the fight, generic mastery included."""
        sheet = collections.Counter(dmg_in_percent=generic)
        sheet.update({'dmg_%s_percent' % name: value for name, value in elements.items()})
        added, _reports = wakfu_sublimations.fight_lines(self.worn, sheet, LEVEL, None)
        after = {key: sheet[key] + added.get(key, 0) for key in MASTERIES}
        return {name: after['dmg_in_percent'] + after['dmg_%s_percent' % name]
                for name in ('fire', 'water', 'earth', 'air')}

    def test_the_best_element_keeps_its_mastery_and_the_others_lose_a_share(self):
        self.assertEqual({'fire': 3000, 'water': 1400, 'earth': 1050, 'air': 700},
                         self.shown(1000, fire=2000, water=1000, earth=500))

    def test_the_loss_follows_the_mastery(self):
        self.assertEqual({'fire': 300, 'water': 140, 'earth': 105, 'air': 70},
                         self.shown(100, fire=200, water=100, earth=50))

    def test_a_character_without_mastery_loses_nothing(self):
        self.assertEqual({'fire': 0, 'water': 0, 'earth': 0, 'air': 0}, self.shown(0))
