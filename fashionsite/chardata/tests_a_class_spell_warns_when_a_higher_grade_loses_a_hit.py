# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import io
from contextlib import redirect_stdout

from django.test import SimpleTestCase

from chardata.tests import itemscraper_module


def _hit(element, value, order=1):
    return {'effect_id': (100, 97, 99, 96, 98)[element], 'effect_element': element,
            'effect_metadata': {'category': 2}, 'dice': {'min': value, 'max': value},
            'order': order, 'triggers': 'I', 'target_mask': 'A'}


class ClassSpellGradeTests(SimpleTestCase):

    def setUp(self):
        reader = itemscraper_module('get_spells')
        self.transformer = object.__new__(reader.SpellTransformer)
        self.transformer.variant_lookup = {}
        self.output = io.StringIO()

    def test_only_the_lost_hit_is_reported_after_the_other_hit_changes_order(self):
        for critical in (False, True):
            with self.subTest(critical=critical):
                key = 'critical_effects' if critical else 'effects'
                levels = [{'spell_id': 123, 'spell_breed': 1, 'grade': 1, 'min_player_level': 10,
                           key: [_hit(2, 10), _hit(3, 5, order=2)]},
                          {'spell_id': 123, 'spell_breed': 1, 'grade': 2, 'min_player_level': 50,
                           key: [_hit(2, 20, order=3)]}]
                output = io.StringIO()
                with redirect_stdout(output):
                    rows = self.transformer._collect_damage_rows(levels, critical)
                self.assertEqual([['10', '20'], ['5', '5']], [row['ranges'] for row in rows])
                self.assertEqual(1, output.getvalue().count('Warning'))
                self.assertIn('spell 123 grade 2', output.getvalue())
                self.assertIn('critical WATER' if critical else 'normal WATER', output.getvalue())

    def test_the_nine_ebony_variants_keep_five_hits_of_sixteen_without_a_warning(self):
        levels = [{'spell_id': 18645, 'grade': grade, 'min_player_level': 1,
                   'effects': [_hit(element, 16)]}
                  for grade, element in enumerate((0, 1, 2, 3, 4, 1, 2, 3, 4), 1)]
        with redirect_stdout(self.output):
            rows = self.transformer._collect_damage_rows(levels, False)
        self.assertEqual({'NEUTRAL', 'EARTH', 'FIRE', 'WATER', 'AIR'}, {row['element'] for row in rows})
        self.assertEqual(['16'] * 5, [row['ranges'][-1] for row in rows])
        self.assertEqual('', self.output.getvalue())
