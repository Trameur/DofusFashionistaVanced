# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)

from django.test import SimpleTestCase

from chardata.text_build_import import read_items
from fashionistapulp.structure import get_structure


class AnExoAmongNotesTests(SimpleTestCase):

    def test_the_mp_is_on_gelano_in_either_order(self):
        structure = get_structure('dofus3')
        ring, = read_items('Gelano', 'dofus3', 'fr')['item_ids']
        mp = structure.get_stat_by_key('mp').id
        for line in ('Gelano (exo PM) (niv. 60)', 'Gelano exo PM 350k', 'Gelano exo PM',
                     'Gelano lvl 60 [PM exo]', 'Gelano +1 PM - 2,5M', 'Gelano (exo PM) 1 000 kamas',
                     'Gelano exo PM (niv. 60) 1.200.000 kamas', 'Gelano 350k exo PM'):
            with self.subTest(line=line):
                read = read_items(line, 'dofus3', 'fr')
                self.assertEqual(({ring: {mp: 1}}, []), (read['overrides'], read['ignored']))

    def test_the_range_note_keeps_its_long_name_before_a_price(self):
        ring, = read_items('Gelano', 'dofus3', 'fr')['item_ids']
        stat = get_structure('dofus3').get_stat_by_key('range')
        for note in ('portée', 'alcance', 'Reichweite'):
            read = read_items('Gelano +1 %s 350k' % note, 'dofus3', 'fr')
            self.assertEqual(({ring: {stat.id: 1}}, []), (read['overrides'], read['ignored']))

    def test_a_price_level_or_natural_ap_alone_gives_no_exo(self):
        for line in ('Gelano +1 PA 350k', 'Gelano (niv. 60)', 'Gelano - 2,5M', 'Gelano 1,000 kamas'):
            read = read_items(line, 'dofus3', 'fr')
            self.assertEqual((['Gelano'], {}, []), ([one['name'] for one in read['matched']],
                                                    read['overrides'], read['ignored']))

    def test_a_piece_keeps_the_last_of_two_exos_and_reports_the_line(self):
        ring, = read_items('Gelano', 'dofus3', 'fr')['item_ids']
        stat = get_structure('dofus3').get_stat_by_key('range')
        read = read_items('Gelano exo PM exo PO 350k', 'dofus3', 'fr')
        self.assertEqual(({ring: {stat.id: 1}}, ['Gelano exo PM exo PO 350k']),
                         (read['overrides'], read['ignored']))

    def test_a_name_with_x_still_takes_a_level(self):
        read = read_items('Axel lvl 60', 'dofus3', 'en')
        self.assertEqual(['Axel'], [piece['name'] for piece in read['matched']])

    def test_a_number_and_unit_in_the_name_are_kept(self):
        read = read_items('Scrit (+17 Danos)', 'touch', 'pt')
        self.assertEqual(['Scrit (+17 Danos)'], [piece['name'] for piece in read['matched']])
        self.assertEqual(({}, []), (read['overrides'], read['ignored']))
