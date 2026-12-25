# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A pasted build keeps its weapon, both its rings, the rolls and runes of each piece, and its own class and version."""

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase

from chardata.build_import import _can_be_worn_twice
from chardata.fashionista_link_import import parse_link
from chardata.lock_forbid import get_stat_overrides
from chardata.models import Char
from chardata.solution import get_solution
from chardata.text_build_import import read_items
from chardata.version_compat import CLASSES_NOT_IN_VERSION
from fashionistapulp.structure import get_structure, set_current_game_version

DOFUS = ['Emerald Dofus', 'Crimson Dofus', 'Ochre Dofus', 'Turquoise Dofus', 'Ivory Dofus', 'Ebony Dofus',
         'Vulbis Dofus']
GEAR = ['Gobball Headgear', 'Gobball Cape', 'Gobball Amulet', 'Gobball Belt', 'Gobball Boots', 'Gobball Shield',
        'Gelano', 'Ring of Satisfaction', 'Ivory and Crimson Dragoturkey', 'Axel']


def _rings(version, twice):
    structure = get_structure(version)
    return [structure.get_item_name_in_language(item, 'en') for item in structure.types[200]['Ring']
            if not item.removed and not getattr(item, 'classes', ())
            and _can_be_worn_twice(structure, item, 'Ring', version) == twice]


def _names(read):
    return [piece['name'] for piece in read['matched']]


def _rolls(read):
    return {piece['name']: [(roll['key'], roll['value']) for roll in piece['rolls']] for piece in read['matched']}


class EachPieceKeepsWhatIsWrittenUnderItTests(SimpleTestCase):

    def test_a_seventh_dofus_leaves_the_weapon_in(self):
        read = read_items('\n'.join(['Cra 200'] + DOFUS + GEAR), 'dofus3', 'en')
        self.assertEqual(DOFUS[:6] + GEAR, _names(read))
        self.assertEqual((['Vulbis Dofus'], False), (read['left_out'], read['lines_cut']))

    def test_the_rolls_under_an_unread_piece_are_not_given_to_the_piece_above(self):
        for line in ('Hat: ???', 'Hat: Zzqxv Blorp', 'Helmet: Zzqxv Blorp', 'Ring: Zzqxv Blorp'):
            with self.subTest(line=line):
                read = read_items('Gelano\n%s\n+1 MP' % line, 'dofus3', 'en')
                self.assertEqual({'Gelano': []}, _rolls(read))
                self.assertIn('+1 MP', read['ignored'])
                self.assertEqual(1, read['orphan_rolls'])

    def test_a_line_on_the_piece_itself_does_not_end_it(self):
        for line in ('Ring', 'Ring: Level 60', 'Zzqxv Blorp'):
            with self.subTest(line=line):
                self.assertEqual({'Gelano': [('mp', 1)]},
                                 _rolls(read_items('Gelano\n%s\n+1 MP' % line, 'dofus3', 'en')))

    def test_each_piece_of_a_line_keeps_its_rune(self):
        pieces = ('Gobball Headgear | TRA +4 Water Damage', 'Gobball Boots | TRA +4 Water Damage')
        for version in ('dofus3', 'beta'):
            with self.subTest(version=version):
                apart = read_items('\n'.join(pieces), version, 'en')
                together = read_items(' | '.join(pieces), version, 'en')
                self.assertEqual(2, len(together['transcendences']))
                self.assertEqual((apart['transcendences'], []),
                                 (together['transcendences'], together['ignored']))

    def test_a_minus_sign_of_a_web_page_is_a_minus(self):
        self.assertEqual({'Gelano': [('ap', -1)]}, _rolls(read_items('Gelano\n\u22121 AP', 'dofus3', 'en')))

    def test_a_thousands_separator_is_part_of_the_number(self):
        for points in ('Vitality 1,000', 'Vitality 1.000', '1,000 Vitality'):
            with self.subTest(points=points):
                read = read_items('Gelano\nPoints: %s, Strength 50' % points, 'dofus3', 'en')
                self.assertEqual(({'Vitality': 1000, 'Strength': 50}, []), (read['base_points'], read['ignored']))

    def test_a_build_name_that_ends_like_a_header_stays_a_name(self):
        for name in ('Old - Iop lvl 100', 'Old - best lvl 100'):
            with self.subTest(name=name):
                read = read_items('%s - Cra lvl 200 - Retro\nGelano' % name, 'dofus3', 'en')
                self.assertEqual((name, 'Cra', 200, 'retro'), (
                    read['name'], read['char_class'], read['char_level'], read['stated_version']))


class ALinkWithoutARealNumberIsNoBuildTests(SimpleTestCase):

    def test_the_address_is_read_without_an_error(self):
        for path in ('solution/%C2%B2/', 'export/dofusbook/%C2%B2/', 'solution/' + '9' * 5000):
            with self.subTest(path=path[:30]):
                self.assertEqual(('home',), parse_link('https://dofusfashionista.gg/' + path))


class TheCreatedBuildTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.client.force_login(User.objects.create_user('import-slots'))

    def post(self, version, text, **fields):
        set_current_game_version(version)
        return self.client.post('%s/import/text/' % ('' if version == 'dofus3' else '/' + version),
                                dict(fields, text=text), HTTP_ACCEPT_LANGUAGE='en')

    def rings(self, version, text):
        self.assertEqual(302, self.post(version, text, confirm='1', char_class='Cra', level='200').status_code)
        char = Char.objects.get()
        solution = get_solution(char)
        char.delete()
        return [item.name for item in solution.items['Ring'] if getattr(item, 'item_added', False)]

    def test_a_ring_given_twice_is_worn_twice_where_the_game_allows_it(self):
        for version, twice, worn in (('dofus3', True, 2), ('touch', True, 2), ('dofus3', False, 1),
                                     ('retro', False, 1)):
            ring = _rings(version, twice)[0]
            for text in ('[%s] [%s]', 'Ring 1: %s\nRing 2: %s', 'My build - Cra lvl 200\nRing: %s\nRing: %s'):
                with self.subTest(version=version, twice=twice, text=text):
                    self.assertEqual(worn, len(self.rings(version, text % (ring, ring))))

    def test_a_second_copy_never_takes_the_slot_of_another_ring(self):
        ring, other = _rings('dofus3', True)[:2]
        self.assertEqual(2, len(set(self.rings('dofus3', '[%s] [%s] [%s]' % (ring, ring, other)))))

    def test_a_full_build_keeps_the_two_distinct_rings(self):
        ring, other = _rings('dofus3', True)[:2]
        rings = ['Ring: ' + name for name in (ring, ring, other)]
        text = '\n'.join(['Pebbles - Cra lvl 200'] + DOFUS[:6] + GEAR[:6] + rings + GEAR[8:])
        self.assertEqual([ring], read_items(text, 'dofus3', 'en')['left_out'])
        self.assertCountEqual([ring, other], self.rings('dofus3', text))

    def test_two_different_rolls_are_announced_and_the_first_applies_to_both_rings(self):
        ring = _rings('dofus3', True)[0]
        text = 'Pebbles - Cra lvl 200\nRing: %s\n+13 Vitality\nRing: %s\n+27 Vitality' % (ring, ring)
        warning = 'Your rolls differ, so both copies will use the first copy’s rolls.'
        page = self.post('dofus3', text)
        self.assertContains(page, warning, count=1)
        self.assertEqual([[13], [13]], [[roll['value'] for roll in piece['rolls']]
                                       for piece in page.context['matched']])
        self.assertNotContains(self.post('dofus3', text.replace('+27', '+13')), warning)
        self.assertEqual(302, self.post('dofus3', text, confirm='1', char_class='Cra', level='200').status_code)
        char = Char.objects.get()
        worn = [item.id for item in get_solution(char).items['Ring'] if item.item_added]
        item_id = page.context['matched'][0]['id']
        self.assertEqual([item_id, item_id], worn)
        self.assertEqual({item_id: {get_structure('dofus3').get_stat_by_key('vit').id: 13}},
                         get_stat_overrides(char))

    def test_the_same_line_twice_is_one_ring(self):
        ring = _rings('dofus3', True)[0]
        self.assertEqual(1, len(self.rings('dofus3', '%s\n%s' % (ring, ring))))

    def test_the_seventh_dofus_is_named_and_the_weapon_worn(self):
        text = '\n'.join(['Cra 200'] + DOFUS + GEAR)
        page = self.post('dofus3', text)
        self.assertContains(page, 'No slot is left for these pieces, so they are left out: Vulbis Dofus')
        self.assertNotContains(page, 'lines were read')
        self.post('dofus3', text, confirm='1', char_class='Cra', level='200')
        solution = get_solution(Char.objects.order_by('-id').first())
        self.assertEqual(['Axel'], [item.name for item in solution.items['Weapon']])

    def test_a_class_the_version_lacks_is_left_to_the_player(self):
        for version in ('retro', 'dofus2'):
            for char_class in sorted(CLASSES_NOT_IN_VERSION[version]):
                with self.subTest(version=version, char_class=char_class):
                    text = 'Test - %s lvl 200\nGelano' % char_class
                    self.assertEqual('', self.post(version, text).context['char_class'])
                    page = self.post(version, text, confirm='1', char_class=char_class, level='200')
                    self.assertContains(page, 'Choose a class before bringing this build in.')
        self.assertEqual(0, Char.objects.count())
