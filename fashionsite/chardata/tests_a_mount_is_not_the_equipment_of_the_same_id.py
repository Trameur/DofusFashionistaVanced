"""The mounts of a version sit in a table of their own, with ids that equipment uses too."""
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from django.test import SimpleTestCase, TestCase

from chardata.item_sources import attach_acquisition, get_source_ankama_ids
from fashionistapulp.structure import get_structure

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'itemscraper'))
import client_items  # noqa: E402
import mount_pages  # noqa: E402
import release_items  # noqa: E402


def _bonus(name, low, high, ignore_high=False):
    return {'int_minimum': low, 'int_maximum': high, 'ignore_int_min': False, 'ignore_int_max': ignore_high,
            'type': {'name': name}}


class AMountPageIsReadWithItsOwnIdsTests(SimpleTestCase):

    def test_a_bonus_written_from_level_0_keeps_its_level_100_amount(self):
        self.assertEqual([300, None, 'Vitality'], mount_pages.grown_up(_bonus('Vitality', 0, 300)))
        self.assertEqual([400, None, 'Vitality'], mount_pages.grown_up(_bonus('Vitality', 400, 0, ignore_high=True)))

    def test_the_equipment_of_the_same_id_is_kept_and_a_repeated_mount_is_not(self):
        names = mount_pages.names_by_id([{'ankama_id': 44, 'name': 'Golden and Indigo Dragoturkey'}])
        self.assertFalse(mount_pages.is_the_mount({'ankama_id': 44, 'name': 'Twiggy Sword'}, names))
        self.assertTrue(mount_pages.is_the_mount({'ankama_id': 44, 'name': 'Golden and Indigo Dragoturkey'}, names))
        self.assertFalse(mount_pages.is_the_mount({'ankama_id': 45, 'name': 'Twiggy Sword'}, names))

    def test_a_wild_mount_is_left_out(self):
        self.assertEqual(['Golden Seemyool'], [mount['name'] for mount in mount_pages.ridden(
            [{'name': 'Wild Golden Seemyool'}, {'name': 'Golden Seemyool'}])])

    def test_the_client_table_gives_the_same_page_as_the_item_source(self):
        texts = {'1': 'Hat', '5': '#1{~1~2 to }#2 Vitality', '8': 'Ebony Dragoturkey', '9': 'Dragoturkey'}
        raw = {name: [] for name in ('item_types', 'spells', 'items', 'item_sets', 'recipes')}
        raw.update(effects=[{'id': 125, 'descriptionId': 5}], mount_family=[{'id': 1, 'nameId': 9}],
                   mounts=[{'id': 3, 'familyId': 1, 'nameId': 8,
                            'effects': [{'effectId': 125, 'diceNum': 0, 'diceSide': 300, 'value': 0}]}])
        with tempfile.TemporaryDirectory() as folder:
            for name, rows in raw.items():
                (Path(folder) / (name + '.json')).write_text(json.dumps(rows), encoding='utf-8')
            for lang in client_items.LANGUAGES:
                (Path(folder) / (lang + '.json')).write_text(json.dumps({'texts': texts}), encoding='utf-8')
            mapped = client_items.map_release(Path(folder))
        pages = release_items.rebuild([], [], [], 'https://source/dofus2/img/item', ['mounts'], languages=['en'],
                                      mounts=mapped['MAPPED_MOUNTS.json'])
        [mount] = pages['mounts', 'en']['mounts']
        self.assertEqual((3, 'Ebony Dragoturkey', 'Dragoturkey'),
                         (mount['ankama_id'], mount['name'], mount['family_name']))
        self.assertEqual({'icon': 'https://source/dofus2/img/mount/3.png',
                          'sd': 'https://source/dofus2/img/mount/3-200.png'}, mount['image_urls'])
        self.assertEqual([[300, None, 'Vitality']], [mount_pages.grown_up(effect) for effect in mount['effects']])


def shared_mounts(version):
    structure = get_structure(version)
    return structure, [item for item in structure.get_items_list() if item.ankama_type == 'mounts'
                       and structure.get_item_by_ankama_id(item.ankama_id) is not item]


class AMountSharingAnIdIsNotTheEquipmentOfThatIdTests(TestCase):
    """Mount 42 of Touch, and the Twiggy Sword, which is 42 too."""

    version, shared = 'touch', 11
    mount, sword = '42-golden-and-ebony-dragoturkey', '42-twiggy-sword'

    def test_it_has_no_weapon(self):
        structure, mounts = shared_mounts(self.version)
        self.assertEqual(self.shared, len(mounts))
        self.assertEqual([], [mount.name for mount in mounts if structure.get_weapon_for_item(mount)])
        self.assertIsNotNone(structure.get_weapon_for_item(structure.get_item_by_name('Twiggy Sword')))

    def test_it_does_not_take_the_recipe_or_the_drop_of_that_equipment(self):
        sources = get_source_ankama_ids(self.version)
        shown = [SimpleNamespace(ankama_id=mount.ankama_id, ankama_type='mounts')
                 for mount in shared_mounts(self.version)[1]
                 if mount.ankama_id in sources['craftable'] | sources['droppable']]
        attach_acquisition(shown, self.version)
        self.assertTrue(shown)
        self.assertEqual({(False, None, '')}, {(item.craftable, item.best_drop_rate, item.acquisition_text)
                                               for item in shown})

    def test_its_page_shows_no_weapon_line_and_no_build_button(self):
        for path, weapon, button in (('mounts/' + self.mount, False, False),
                                     ('mounts/3-ebony-dragoturkey', False, True),
                                     ('equipment/' + self.sword, True, True)):
            page = self.client.get('/%s/encyclopedia/item/%s/' % (self.version, path))
            with self.subTest(path=path):
                self.assertEqual(200, page.status_code)
                self.assertEqual(weapon, 'Weapon details' in page.content.decode('utf-8'))
                self.assertEqual(button, 'id="encyclopedia-build-around"' in page.content.decode('utf-8'))
