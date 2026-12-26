# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)

from types import SimpleNamespace

from django.test import SimpleTestCase

from chardata import dofusbook_export_view, dofusbook_import, roxx_norm
from fashionistapulp.structure import get_structure


class ASharedIdKeepsItsSlotTests(SimpleTestCase):

    def test_the_touch_link_wears_the_dragoturkey(self):
        link = 'https://touch.dofusbook.net/desktop/en/equipement/dofus-fashionista/objets?stuff=AQEfJgICAAAq'
        build = dofusbook_import.read_build(link)
        structure = get_structure('touch')
        mount = structure.get_item_by_id(build['item_ids'][0])
        self.assertEqual(('mounts', 42), (mount.ankama_type, mount.ankama_id))
        self.assertNotEqual(structure.get_item_by_name('Twiggy Sword').id, mount.id)

    def test_each_piece_uses_its_own_rolls_even_when_the_weapon_is_listed_first(self):
        structure = get_structure('touch')
        sword = structure.get_item_by_name('Twiggy Sword')
        mount = next(item for item in structure.get_items_list()
                     if item.ankama_id == sword.ankama_id and item.ankama_type == 'mounts')
        norm = roxx_norm.empty()
        slots = [None] * roxx_norm.SLOT_COUNT
        lines = {}
        for code, item in (('ar', sword), ('fa', mount)):
            slot = roxx_norm.SLOTS.index(code)
            norm['ids'][slot] = item.ankama_id
            slots[slot] = (item.ankama_id, item)
            lines[slot] = roxx_norm.default_rolls(item)
        pieces, left = dofusbook_export_view._norm_pieces(slots, lines, structure)
        self.assertEqual((norm['pieces'], []), (pieces, left))
        build = dofusbook_import.read_norm_link('touch.dofusbook.net', roxx_norm.encode(norm))
        self.assertEqual([sword.id, mount.id], build['item_ids'])

    def test_the_public_build_uses_the_same_mount_for_the_piece_and_its_rolls(self):
        payload = {'stuff': {'stuffItem': {'fa': 1, 'ar': 2}},
                   'items': [{'id': 1, 'official': 42}, {'id': 2, 'official': 42}],
                   'fmItems': {'fa': {'vi': 120}}}
        ids, missing = dofusbook_import.map_items(payload, 'touch')
        self.assertEqual([], missing)
        self.assertNotEqual(ids[0], ids[1])
        self.assertEqual({ids[0]: [{'key': 'vit', 'value': 120}]},
                         dofusbook_import.item_rolls(payload, 'touch')[0])

    def test_another_pet_id_is_resolved_by_type_and_a_wrong_slot_is_reported(self):
        weapon, pet = (SimpleNamespace(ankama_id=9876, type=kind) for kind in ('Weapon', 'Pet'))
        structure = SimpleNamespace(items_dict_ankama={9876: weapon},
                                    get_type_name_by_id=lambda kind: kind,
                                    get_items_list=lambda: [weapon, pet])
        norm = roxx_norm.empty()
        for code in ('ar', 'ch', 'fa'):
            norm['ids'][roxx_norm.SLOTS.index(code)] = 9876
        found, missing, ids = dofusbook_import._norm_items(norm, structure)
        self.assertEqual(([weapon, pet], ['9876'], [9876]),
                         ([item for _slot, item in found], missing, ids))
