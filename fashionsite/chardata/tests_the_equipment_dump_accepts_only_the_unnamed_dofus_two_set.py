from django.test import TestCase

from chardata.tests_only_a_complete_equipment_dump_replaces_the_previous_one import DumpFixture, hat


class UnnamedSetTests(DumpFixture, TestCase):
    def test_only_the_empty_string_on_the_known_set_is_allowed(self):
        group = {'ankama_id': 934, 'name_en': '', 'equipment_ids': [123]}
        self.build([hat()], [group], fails=True)
        self.dump = self.work / 'item_db_dumped_dofus2.dump'
        db = self.build([hat()], [group])
        self.assertEqual([(934, '')], list(db.execute('SELECT ankama_id, name FROM sets')))
        for other in (dict(group, ankama_id=935), dict(group, name_en=None), dict(group, name_en=' ')):
            self.assertIn('transformed_sets.json', self.build([hat()], [other], fails=True))
        error = self.build([hat(ankama_id=934, name_en='')], fails=True)
        self.assertIn('transformed_equipment.json', error)
