# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import json
import pickle
import subprocess
import sys
from unittest import TestCase

from chardata.tests_only_a_complete_equipment_dump_replaces_the_previous_one import SCRAPERS, DumpFixture, hat


def special(text):
    return {'type': {'name': '-special spell-', 'is_active': False}, 'formatted': text,
            'ignore_int_min': True, 'ignore_int_max': True}


class ItemSpellDescriptionsTests(DumpFixture, TestCase):
    def test_each_language_keeps_its_own_order_without_repeating_a_description(self):
        for lang in ('en', 'fr', 'es', 'pt', 'de'):
            texts = ['First', 'First', 'Second'] if lang == 'en' else ['Two', 'One', 'Two']
            piece = {'ankama_id': 123, 'type': {'name': 'Hat'}, 'name': 'Hat', 'level': 10,
                     'effects': [special(text) for text in texts]}
            path = self.work / ('all_equipment_%s.json' % lang)
            path.write_text(json.dumps({'items': [piece]}), encoding='utf-8')
        done = subprocess.run([sys.executable, '-I', 'get_equipments2.py', '--work-dir', str(self.work)],
                              cwd=SCRAPERS, capture_output=True, text=True, timeout=60)
        self.assertEqual(0, done.returncode, done.stderr)
        item, = json.loads((self.work / 'transformed_equipment.json').read_text(encoding='utf-8'))
        self.assertEqual('First\nSecond', item['special_spell_en'])
        self.assertEqual('Two\nOne', item['special_spell_fr'])

    def test_a_language_with_text_does_not_need_an_english_description(self):
        db = self.build([hat(special_spell_fr='Two\nOne')])
        language, line = db.execute('SELECT language, line FROM extra_lines').fetchone()
        self.assertEqual(('fr', ['Two', 'One']), (language, pickle.loads(line)))
