# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from django.test import TestCase

from chardata.tests_only_a_complete_equipment_dump_replaces_the_previous_one import DumpFixture, hat


class CatalogueCountsTests(DumpFixture, TestCase):

    def test_ten_percent_is_allowed_but_a_larger_loss_leaves_the_dump_untouched(self):
        pieces = [hat(ankama_id=i, name_en='Hat %d' % i, name_fr='Coiffe %d' % i,
                      or_branch_count=2, classes=['Iop']) for i in range(1, 11)]
        sets = [{'ankama_id': 27, 'name_en': 'Dawn', 'equipment_ids': [1]}]
        self.build(pieces, sets)
        previous = self.dump.read_bytes()
        self.build(pieces, sets)
        self.assertEqual(previous, self.dump.read_bytes())
        for rows, groups in (([], []), (pieces[:1], sets), (pieces[:8], sets), (pieces, []),
                             ([dict(row, classes=[]) for row in pieces], sets),
                             ([dict(row, name_fr=None) for row in pieces], sets)):
            with self.subTest(size=len(rows), sets=bool(groups)):
                self.build(rows, groups, fails=True)
                self.assertEqual(previous, self.dump.read_bytes())
        db = self.build(pieces[:9], sets)
        self.assertEqual(9, db.execute('SELECT COUNT(*) FROM items').fetchone()[0])
