import contextlib
import os
import re

from django.test import SimpleTestCase

from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_spells_data as spells
from chardata.wakfu_spells_view import DAMAGE_NAMES, Sheet, _rows_by_spell

GROUPED = re.compile(r'(?<=\d) (?=\d{3}(?!\d))')


def _numbers(text):
    text = spells.clean(text)
    return {int(one) for held in (text, GROUPED.sub('', text)) for one in re.findall(r'\d+', held)}


class WakfuSpellsWithNoMasteryDealTheGamesOwnFiguresTests(SimpleTestCase):
    """The game's figures are read from the database here, apart from the page's own readers."""

    def setUp(self):
        if not os.path.exists(data.database_path()):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')
        self.index = spells.index('fr')
        with contextlib.closing(data.connect()) as conn:
            self.texts = {spell: (_numbers(normal), _numbers(critical))
                          for spell, normal, critical in conn.execute(
                "SELECT spell, normal, critical FROM spell_text WHERE language = 'fr'")}

    def test_every_damage_row_at_the_top_level_shows_its_base_and_critical_value(self):
        checked = 0
        for class_id, _name in self.index.classes:
            sheet = Sheet()
            for spell in spells.figures(class_id, spells.TOP_LEVEL).damage:
                for row in spell.rows:
                    self.assertEqual((row.base, row.critical), sheet.damage(spell, row),
                                     (class_id, spell.id, row))
                    checked += 1
        self.assertGreater(checked, 300)

    def test_every_sure_damage_figure_is_in_the_encyclopedia_text_of_its_spell(self):
        damage_names = {str(name) for name in DAMAGE_NAMES.values()}
        checked, missing = 0, []
        for class_id, _name in self.index.classes:
            for ident, (rows, _notes) in _rows_by_spell(
                    class_id, spells.TOP_LEVEL, Sheet(), self.index).items():
                if ident not in self.texts:
                    continue
                normal, critical = self.texts[ident]
                for row in rows:
                    if row['conditional'] or row['name'] not in damage_names:
                        continue
                    checked += 1
                    if row['normal'] not in normal or row['critical'] not in critical:
                        missing.append((class_id, ident, row['normal'], row['critical']))
        self.assertEqual([], missing)
        self.assertGreater(checked, 200)

    def test_every_unmarked_heal_or_armor_figure_is_in_the_text(self):
        missing = []
        for class_id, _name in self.index.classes:
            for ident, (rows, _notes) in _rows_by_spell(
                    class_id, spells.TOP_LEVEL, Sheet(), self.index).items():
                for row in rows:
                    if (not row['conditional'] and ident in self.texts
                            and row['normal'] not in self.texts[ident][0]):
                        missing.append((class_id, ident, row['name'], row['normal']))
        self.assertEqual([], missing)

    def test_a_mastery_raises_the_hit_by_its_percent(self):
        spell = next(one for one in spells.figures(8, spells.TOP_LEVEL).damage if one.id == 4788)
        row = spell.rows[0]
        normal, critical = Sheet({'dmg_in_percent': 100}, 'melee').damage(spell, row)
        self.assertEqual((2 * row.base, 2 * row.critical), (normal, critical))
