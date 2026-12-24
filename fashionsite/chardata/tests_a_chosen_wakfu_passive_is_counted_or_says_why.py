import os

from django.test import SimpleTestCase

from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_spells_data as spells
from chardata.wakfu_spells_view import NOT_COUNTED, passive_effects
from fashionistapulp import wakfu_sublimations

CARNAGE = 5144
MEDICINE = 5146
TOTALS = {'ap': 12, 'mp': 6, 'wp': 6, 'dmg_in_percent': 500}


class AChosenWakfuPassiveIsCountedOrSaysWhyTests(SimpleTestCase):
    def setUp(self):
        if not os.path.exists(data.database_path()):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')
        self.block = wakfu_sublimations.load()
        if self.block is None:
            self.skipTest('no passive block; run generate_wakfu_special_items.py')
        self.index = spells.index('en')

    def shown(self, ident, class_id=None):
        breed = self.block.PASSIVES[ident]['breed']
        added, (context,) = passive_effects(
            (ident,), TOTALS, 245, breed if breed > 0 else 8, self.index)
        return added, context

    def test_a_passive_with_flat_lines_changes_the_totals_and_names_them(self):
        added, context = self.shown(MEDICINE)
        self.assertEqual({'final_dmg_in_percent': -15, 'final_heal_in_percent': 30,
                          'armor_given_percent': 25},
                         {key: value for key, value in added.items() if value})
        self.assertEqual(3, len(context['counted']))
        self.assertEqual([], context['not_counted'])

    def test_a_passive_counted_in_part_names_its_lines_and_says_what_the_fight_settles(self):
        added, context = self.shown(CARNAGE)
        self.assertEqual({'final_dmg_in_percent': 15, 'final_heal_in_percent': -30},
                         {key: value for key, value in added.items() if value})
        self.assertEqual(['+15% damage inflicted', '-30% healing performed'], context['counted'])
        self.assertEqual([str(NOT_COUNTED['E'])], context['not_counted'])

    def test_each_family_no_total_holds_gives_its_reason(self):
        for family, ident in (('E', 1537), ('F', 6488), ('G', 4798), ('H', 4796), ('I', 2062),
                              ('J', 628)):
            added, context = self.shown(ident)
            self.assertEqual({}, {key: value for key, value in added.items() if value}, ident)
            self.assertEqual([], context['counted'], ident)
            self.assertIn(str(NOT_COUNTED[family]), context['not_counted'], ident)

    def test_every_passive_is_counted_or_gives_a_reason(self):
        silent = []
        for ident in self.block.PASSIVES:
            if ident not in self.index.spells:
                continue
            _added, context = self.shown(ident)
            if not (context['counted'] or context['not_counted'] or context['condition_missed']):
                silent.append(ident)
        self.assertEqual([], silent)

    def test_every_counted_line_names_its_stat(self):
        for language in ('en', 'fr', 'es', 'pt', 'de'):
            index = spells.index(language)
            for ident, entry in self.block.PASSIVES.items():
                breed = entry['breed'] if entry['breed'] > 0 else 8
                if ident not in index.spells:
                    continue
                _added, (context,) = passive_effects((ident,), TOTALS, 245, breed, index)
                for line in context['counted']:
                    self.assertRegex(line, r'^[+-][\d.]+%? \w', (language, ident))
