# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from contextlib import redirect_stdout
import io
import sys
from unittest import TestCase

from chardata.tests_only_a_complete_equipment_dump_replaces_the_previous_one import SCRAPERS, DumpFixture, hat

sys.path.insert(0, str(SCRAPERS))
import item_criteria as criteria  # noqa: E402
import update_audit as audit  # noqa: E402


class EquipmentAlternativeTests(DumpFixture, TestCase):
    def test_both_bounds_and_the_other_stat_belong_to_the_same_branch(self):
        gates = criteria.stat_conditions(criteria.parse('(CP=11&CS>20)|CM<6'))
        db = self.build([hat(conditions=gates)])
        self.assertEqual([(0, 'AP', 0, 11), (0, 'AP', 1, 11), (0, 'Strength', 0, 21), (1, 'MP', 1, 5)],
                         list(db.execute('SELECT branch, name, is_max, value FROM item_or_conditions c '
                                         'JOIN stats s ON c.stat=s.id ORDER BY c.rowid')))

    def test_the_reader_and_audit_name_only_the_mixed_alternatives(self):
        examples = {123: 'PG=1|CS>300', 124: 'CV>10&((PG=1&CS>300)|CM<6)',
                    7156: 'CI>150&CV>150&(PG=2|PG=5)'}
        output = io.StringIO()
        with redirect_stdout(output):
            for number, text in examples.items():
                criteria.read(text, number)
        db = self.build([hat(ankama_id=number, criteria=text) for number, text in examples.items()])
        inventory = audit.empty_snapshot('retro')
        inventory['mixed_alternatives'] = audit.mixed_alternatives(db)
        warnings = audit.compare(inventory, inventory)['warnings']
        self.assertIn('warning', output.getvalue().lower())
        for report in (output.getvalue(), str(warnings)):
            for number in (123, 124):
                self.assertIn(str(number), report)
                self.assertIn(examples[number], report)
            self.assertNotIn('7156', report)
