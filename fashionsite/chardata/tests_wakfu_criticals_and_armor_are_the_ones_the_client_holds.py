import os

from django.test import SimpleTestCase

from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_spells_data as spells
from chardata.wakfu_spells_view import Sheet, _condition_name, _rows_by_spell
from fashionistapulp import wakfu_turn


class WakfuCriticalsAndArmorAreTheOnesTheClientHoldsTests(SimpleTestCase):
    def setUp(self):
        if not os.path.exists(data.database_path()):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')
        self.index = spells.index('en')

    def rows(self, class_id, level, family):
        return {spell.id: spell.rows
                for spell in getattr(spells.figures(class_id, level), family)}

    def test_every_row_of_a_class_page_has_a_critical_figure(self):
        for class_id, _name in self.index.classes:
            for level in (50, 125, 245):
                for ident, (rows, _notes) in _rows_by_spell(
                        class_id, level, Sheet(), self.index).items():
                    for row in rows:
                        self.assertIsInstance(row['critical'], int, (class_id, level, ident))

    def test_an_armor_row_takes_the_critical_row_of_its_pair(self):
        found = {}
        for class_id, _name in self.index.classes:
            for ident, rows in self.rows(class_id, 245, 'armor').items():
                found.setdefault(ident, set()).update((row.base, row.critical) for row in rows)
        self.assertIn((26, 32), found[5030])
        self.assertIn((42, 52), found[8648])

    def test_six_roses_shows_the_armor_of_its_text(self):
        for level, expected in ((50, (13, 17)), (125, (22, 28)), (245, (37, 46))):
            row = next(rows[0] for class_id, _name in self.index.classes
                       for ident, rows in self.rows(class_id, level, 'armor').items()
                       if ident == 4713)
            self.assertEqual(expected, (row.base, row.critical))

    def test_a_critical_kept_beside_the_hit_is_not_rounded_twice(self):
        found = {}
        for class_id, _name in self.index.classes:
            for level in (50, 125):
                for ident, rows in self.rows(class_id, level, 'damage').items():
                    found[ident, level] = {row.critical for row in rows}
        self.assertIn(29, found[1542, 50])
        self.assertIn(19, found[623, 125])

    def test_a_negated_condition_is_not_negated_twice(self):
        self.assertEqual('through a portal',
                         _condition_name('not ' + wakfu_turn.NOT + 'portal', '', self.index))
        self.assertEqual('not: through a portal',
                         _condition_name(wakfu_turn.NOT + 'portal', '', self.index))
