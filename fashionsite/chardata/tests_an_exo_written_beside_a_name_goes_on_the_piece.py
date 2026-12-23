# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
""""(exo PA)" or "+1 PM" beside a pasted name is read as that piece's exo, or said to be unread."""

from django.test import TestCase

from chardata.text_build_import import read_items
from fashionistapulp.exo_options import takes_an_exo
from fashionistapulp.structure import get_structure


class ExoBesideANameTests(TestCase):

    def _piece(self, version, with_stat=None):
        structure = get_structure(version)
        wanted = structure.get_stat_by_key(with_stat).id if with_stat else None
        three = {structure.get_stat_by_key(key).id for key in ('ap', 'mp', 'range')}
        for item in structure.types[200]['Hat']:
            held = {stat_id for stat_id, _value in item.stats}
            name = structure.get_item_name_in_language(item, 'fr')
            if name and not item.removed and '(' not in name and takes_an_exo(structure, item) and (
                    wanted in held if wanted else not held & three):
                return item, name
        raise AssertionError('no hat in %s' % version)

    def _exo(self, text, version, item, key):
        read = read_items(text, version, 'fr')
        self.assertEqual([item.id], read['item_ids'])
        stat = get_structure(version).get_stat_by_key(key)
        return read['overrides'].get(item.id, {}).get(stat.id), read['ignored']

    def test_the_exo_is_a_roll_of_the_piece(self):
        for version in ('dofus3', 'dofus2', 'touch', 'retro'):
            item, name = self._piece(version)
            for written, key in (('- Coiffe : %s (exo PA)', 'ap'), ('%s exo PM', 'mp'),
                                 ('%s [PO exo]', 'range'), ('%s +1 PM', 'mp')):
                with self.subTest(version=version, written=written):
                    self.assertEqual((1, []), self._exo(written % name, version, item, key))

    def test_an_exo_on_a_stat_the_piece_has_is_listed_as_unread(self):
        item, name = self._piece('dofus3', 'ap')
        line = '%s (exo PA)' % name
        self.assertEqual((None, [line]), self._exo(line, 'dofus3', item, 'ap'))

    def test_the_own_ap_of_a_piece_repeated_beside_its_name_is_no_exo(self):
        item, name = self._piece('dofus3', 'ap')
        self.assertEqual((None, []), self._exo('%s +1 PA' % name, 'dofus3', item, 'ap'))

    def test_the_mp_of_a_gelano_is_an_exo_and_its_ap_is_its_own(self):
        self.assertEqual({}, read_items('Gelano +1 PA', 'dofus3', 'fr')['overrides'])
        read = read_items('Gelano exo PM', 'dofus3', 'fr')
        mp = get_structure('dofus3').get_stat_by_key('mp').id
        self.assertEqual([{mp: 1}], list(read['overrides'].values()))

    def test_a_piece_no_smithmagic_works_on_takes_no_exo_and_its_line_is_listed_as_unread(self):
        for version, kind in (('dofus3', 'Dofus'), ('beta', 'Dofus'), ('dofus2', 'Dofus'), ('touch', 'Dofus'),
                              ('retro', 'Dofus'), ('retro', 'Shield'), ('dofus3', 'Pet')):
            structure = get_structure(version)
            po = structure.get_stat_by_key('range').id
            item, name = next(
                (item, name) for item in structure.types[200][kind]
                for name in [structure.get_item_name_in_language(item, 'fr')]
                if name and '(' not in name and not item.removed and po not in dict(item.stats)
                and read_items(name, version, 'fr')['item_ids'] == [item.id])
            for written in ('%s +1 PO', '%s (exo PO)'):
                with self.subTest(version=version, kind=kind, written=written):
                    self.assertEqual((None, [written % name]),
                                     self._exo(written % name, version, item, 'range'))

    def test_the_exo_written_below_the_name_is_kept_once(self):
        item, name = self._piece('dofus3')
        self.assertEqual((1, []), self._exo('%s (exo PA)\n+1 PA' % name, 'dofus3', item, 'ap'))
