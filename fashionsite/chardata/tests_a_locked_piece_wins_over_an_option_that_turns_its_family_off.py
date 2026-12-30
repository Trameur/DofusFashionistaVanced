# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A locked piece is worn even when an option turns its family off, and the rest of the family stays out."""

from django.test import SimpleTestCase

from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.model import Model, ModelInput
from fashionistapulp.structure import set_current_game_version

OPTIONS = {'ap_exo': False, 'mp_exo': False, 'range_exo': False,
           'dofus': True, 'trophies': True, 'dragoturkey': True,
           'seemyool': True, 'rhineetle': True, 'prysmaradite': True,
           'shields': True}

FAMILIES = (
    ('trophies', False, 'dofus1', lambda item, kind: 'Trophy' in item.flags),
    ('dofus', False, 'dofus1', lambda item, kind: kind == 'Dofus'),
    ('dofus', 'cawwot', 'dofus1', lambda item, kind: kind == 'Dofus' and item.name != 'Cawwot Dofus'),
    ('dofus', 'lightset', 'dofus1', lambda item, kind: kind == 'Dofus' and (
        item.weird_conditions['light_set'] or item.weird_conditions.get('sets_equipped'))),
    ('prysmaradite', False, 'dofus1', lambda item, kind: item.weird_conditions['prysmaradite']),
    ('shields', False, 'shield', lambda item, kind: kind == 'Shield'),
    ('dragoturkey', False, 'pet', lambda item, kind: kind == 'Pet' and 'Dragoturkey' in item.name),
    ('seemyool', False, 'pet', lambda item, kind: kind == 'Pet' and 'Seemyool' in item.name),
    ('rhineetle', False, 'pet', lambda item, kind: kind == 'Pet' and 'Rhineetle' in item.name),
)


class ALockedPieceWinsOverAnOptionThatTurnsItsFamilyOffTests(SimpleTestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        self.base = {name: 0 for name, _key in STATS_NAMES}
        self.base.update({'AP': 7, 'MP': 3, 'Summon': 1, 'Prospecting': 100, 'Pods': 1000})

    def solved(self, model, options, locked, forbidden=()):
        model.setup(ModelInput(200, self.base, {}, dict(locked), list(forbidden), {'vit': 1, 'str': 3},
                               dict(OPTIONS, **options), 'Iop', 995))
        model.run(1)
        if model.get_solved_status() != 'Optimal':
            return None
        return set(model.get_result_minimal().item_per_slot.values())

    def test_the_locked_piece_is_worn_alone_of_its_family(self):
        model = Model()
        for option, value, slot, belongs in FAMILIES:
            with self.subTest(option=option, value=value):
                family = [item for item in model.items_list
                          if belongs(item, model.structure.get_type_name_by_id(item.type))
                          and item.level <= 200 and not item.min_stats_to_equip and not item.max_stats_to_equip
                          and not item.or_conditions]
                self.assertTrue(family)
                piece = family[0]
                worn = self.solved(model, {option: value}, {slot: piece.id})
                self.assertIsNotNone(worn)
                self.assertEqual({piece.id}, worn & {item.id for item in family})
                self.assertFalse((self.solved(model, {option: value}, {}) or set())
                                 & {item.id for item in family})

    def test_a_forbidden_piece_stays_forbidden(self):
        model = Model()
        trophy = next(item for item in model.items_list if 'Trophy' in item.flags)
        self.assertIsNone(self.solved(model, {'trophies': False}, {'dofus1': trophy.id}, [trophy.id]))
