# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A "+1 PO" line under a pasted name is an exo on a piece smithmagic works on, and a refused roll on any other."""

from django.test import SimpleTestCase

from chardata.text_build_import import read_items
from fashionistapulp.exo_options import takes_an_exo
from fashionistapulp.game_versions import version_keys
from fashionistapulp.structure import get_structure

KINDS = ('Hat', 'Cloak', 'Amulet', 'Ring', 'Belt', 'Boots', 'Weapon', 'Shield', 'Pet', 'Dofus')
LINES = {'ap': '+1 PA', 'mp': '+1 PM', 'range': '+1 PO'}


def _bare(version, kind, forgeable):
    """(piece, French name) without AP, MP or range that a pasted name alone finds, or None."""
    structure = get_structure(version)
    three = {structure.get_stat_by_key(key).id for key in LINES}
    for item in structure.types[200][kind]:
        name = structure.get_item_name_in_language(item, 'fr')
        if (name and '(' not in name and not item.removed and not three & set(dict(item.stats))
                and takes_an_exo(structure, item) == forgeable
                and read_items(name, version, 'fr')['item_ids'] == [item.id]):
            return item, name
    return None


class ExoLineUnderANameTests(SimpleTestCase):

    def _versions(self):
        return [version for version in version_keys() if not version.startswith('wakfu')]

    def _read(self, name, key, version):
        read = read_items('%s\n%s' % (name, LINES[key]), version, 'fr')
        return read['overrides'], [(roll['key'], roll['value']) for roll in read['refused_rolls']]

    def test_a_piece_no_smithmagic_works_on_refuses_the_line_and_says_so(self):
        for version in self._versions():
            for kind in ('Pet', 'Dofus') + (('Shield',) if version.startswith('retro') else ()):
                _item, name = _bare(version, kind, False)
                for key in LINES:
                    with self.subTest(version=version, name=name, key=key):
                        self.assertEqual(({}, [(key, 1)]), self._read(name, key, version))

    def test_a_piece_smithmagic_works_on_takes_the_exo(self):
        for version in self._versions():
            structure = get_structure(version)
            kinds = [kind for kind in KINDS if _bare(version, kind, True)]
            self.assertLessEqual({'Hat', 'Cloak', 'Amulet', 'Ring', 'Belt', 'Boots', 'Weapon'}, set(kinds))
            for kind in kinds:
                item, name = _bare(version, kind, True)
                for key in LINES:
                    with self.subTest(version=version, name=name, key=key):
                        self.assertEqual(({item.id: {structure.get_stat_by_key(key).id: 1}}, []),
                                         self._read(name, key, version))

    def test_a_gelano_takes_its_mp_beside_or_under_its_name(self):
        for version in self._versions():
            mp = get_structure(version).get_stat_by_key('mp').id
            for text in ('Gelano exo PM', 'Gelano\n+1 PM'):
                with self.subTest(version=version, text=text):
                    read = read_items(text, version, 'fr')
                    self.assertEqual(([{mp: 1}], []), (list(read['overrides'].values()), read['ignored']))

    def test_a_range_roll_written_by_our_own_export_stays_on_its_piece(self):
        for version in ('dofus3', 'touch', 'retro'):
            item, name = _bare(version, 'Dofus', False)
            po = get_structure(version).get_stat_by_key('range').id
            with self.subTest(version=version):
                read = read_items('Mon build - Iop niv. 200\n%s\n+1 PO' % name, version, 'fr')
                self.assertEqual({item.id: {po: 1}}, read['overrides'])
