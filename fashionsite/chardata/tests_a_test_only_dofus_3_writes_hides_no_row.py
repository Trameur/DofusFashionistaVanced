# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A test only Dofus 3 3.8.4.9 writes on a row does not set the row apart, which the Beta lands without it."""
from django.test import SimpleTestCase

from chardata.tests_every_class_spell_effect_is_damage_defensive_or_reported import (_effect, _generator,
                                                                                    _level)


def _apart(mask):
    generator = _generator()
    level = _level([_effect('heal', 5, 6, mask)])
    walk = generator.Walk({}, generator.kinds_by_wording('dofus3'), {'ankama_id': 1, 'levels': [level]},
                          level, 'self', (), ()).run(level, 'effects')
    return [(row['kind'], row.get('apart')) for row in walk.rows]


class ATestOnlyDofus3WritesTest(SimpleTestCase):

    def test_the_row_lands_as_it_does_without_the_test(self):
        for mask in ('a', 'a,imp', 'a,*imp'):
            with self.subTest(mask=mask):
                self.assertEqual([('heal', None)], _apart(mask))
        self.assertEqual([('heal', 'ally')], _apart('g,imp'))

    def test_a_token_nobody_has_compared_still_sets_the_row_apart(self):
        self.assertEqual([('heal', 'condition')], _apart('a,impx'))
