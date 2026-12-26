# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from django.test import SimpleTestCase

from chardata.tests import itemscraper_module


class GivenSpellStateTests(SimpleTestCase):

    def test_neither_side_of_a_caster_or_target_state_is_an_unconditional_hit(self):
        reader = itemscraper_module('store_given_spells')
        hit = {'effect_id': 99, 'effect_metadata': {'category': 2, 'element_id': 2},
               'triggers': 'I', 'dice': {'min': 5, 'max': 6}}
        for prefix in ('', '*'):
            with self.subTest(prefix=prefix):
                pair = [dict(hit, target_mask='A, %s%s807' % (prefix, flag)) for flag in 'Ee']
                level = {'grade': 1, 'effects': pair, 'critical_effects': pair}
                entry = reader.read_grade({'ankama_id': 123, 'levels': [level]}, 1)
                self.assertEqual(([], ['99']), (entry['rows'], entry['unread']))
