# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Shipping a run with --merge replaces the cells it tuned, keeps every other one, and says which run they came from."""
import json
import os
import tempfile
from unittest import mock

from django.core.management import call_command
from django.test import SimpleTestCase

from chardata import weight_tuning as tuning


def _cell(source):
    return {'status': 'shipped', 'ratios': {'pow': {'value': 1.0, 'source': source}}}


BASE = {
    'header': {'run_sha1': 'a' * 40, 'data_version': '3.7.8.7', 'game_data_sha1': 'b' * 40,
               'repository_head': 'c' * 40, 'created': '2026-10-12', 'engine_digest': 'old'},
    'cells': {'Cra': {'agi': {'glasscannon': {'200': _cell('tune/old')}}},
              'Iop': {'str': {'glasscannon': {'200': _cell('tune/old')}}},
              'Bellaphone': {'cha': {'plain': {'200': _cell('tune/older')}}}},
}
RUN = {
    'header': {'run_sha1': 'd' * 40, 'data_version': '3.8.2.5', 'engine_digest': 'new'},
    'cells': {'Bellaphone': {'cha': {'glasscannon': {'200': _cell('tune/new')}}}},
}


class AMergedShipReplacesOnlyTheTunedCellsTests(SimpleTestCase):

    def test_the_other_classes_keep_their_cells(self):
        merged = tuning.merge_table(BASE, RUN)
        self.assertEqual(BASE['cells']['Cra'], merged['cells']['Cra'])
        self.assertEqual(BASE['cells']['Iop'], merged['cells']['Iop'])

    def test_the_tuned_class_keeps_the_scenarios_and_elements_the_run_left_alone(self):
        merged = tuning.merge_table(BASE, RUN)
        self.assertEqual({'cha': {'plain': {'200': _cell('tune/older')}, 'glasscannon': {'200': _cell('tune/new')}}},
                         merged['cells']['Bellaphone'])

    def test_a_cell_tuned_again_is_replaced(self):
        again = tuning.merge_table(tuning.merge_table(BASE, RUN), {
            'header': {}, 'cells': {'Bellaphone': {'cha': {'glasscannon': {'200': _cell('tune/third')}}}}})
        self.assertEqual({'plain': {'200': _cell('tune/older')}, 'glasscannon': {'200': _cell('tune/third')}},
                         again['cells']['Bellaphone']['cha'])

    def test_the_header_is_the_run_one_and_names_the_run_of_the_kept_classes(self):
        merged = tuning.merge_table(BASE, RUN)
        self.assertEqual('new', merged['header']['engine_digest'])
        self.assertEqual('3.8.2.5', merged['header']['data_version'])
        self.assertEqual([{'classes': ['Bellaphone', 'Cra', 'Iop'], 'run_sha1': 'a' * 40, 'data_version': '3.7.8.7',
                           'game_data_sha1': 'b' * 40, 'repository_head': 'c' * 40, 'created': '2026-10-12'}],
                         merged['header']['earlier_runs'])

    def test_a_second_merge_names_every_run_whose_classes_keep_a_cell(self):
        once = tuning.merge_table(BASE, RUN)
        again = tuning.merge_table(once, {'header': {'run_sha1': 'e' * 40},
                                          'cells': {'Iop': {'agi': {'plain': {'200': _cell('tune/third')}}}}})
        self.assertEqual([['Bellaphone', 'Cra', 'Iop'], ['Bellaphone']], [run['classes'] for run in again['header']['earlier_runs']])
        self.assertEqual('a' * 40, again['header']['earlier_runs'][0]['run_sha1'])
        self.assertEqual('d' * 40, again['header']['earlier_runs'][1]['run_sha1'])

    def test_a_merge_leaves_the_base_untouched(self):
        before = json.dumps(BASE, sort_keys=True)
        tuning.merge_table(BASE, RUN)
        self.assertEqual(before, json.dumps(BASE, sort_keys=True))


class TheShipCommandMergesOnRequestTests(SimpleTestCase):

    def _ship(self, merge):
        with tempfile.TemporaryDirectory() as folder:
            run = os.path.join(folder, 'run')
            os.makedirs(os.path.join(run, 'cells'))
            tables = os.path.join(folder, 'tables')
            os.makedirs(tables)
            with open(os.path.join(tables, 'dofus3.json'), 'w', encoding='utf-8') as handle:
                json.dump(BASE, handle)
            with mock.patch('chardata.management.commands.tune_weights.DIRECTORY', tables), \
                    mock.patch.object(tuning, 'ship_table', return_value=json.loads(json.dumps(RUN))):
                args = ['tune_weights', '--version', 'dofus3', '--out', os.path.join(folder, 'out'), '--ship', run]
                call_command(*(args + ['--merge'] if merge else args), stdout=open(os.devnull, 'w'))
            with open(os.path.join(tables, 'dofus3.json'), encoding='utf-8') as handle:
                return json.load(handle)

    def test_merge_keeps_the_other_classes(self):
        self.assertEqual({'Cra', 'Iop', 'Bellaphone'}, set(self._ship(merge=True)['cells']))

    def test_a_plain_ship_still_writes_the_run_alone(self):
        self.assertEqual({'Bellaphone'}, set(self._ship(merge=False)['cells']))
