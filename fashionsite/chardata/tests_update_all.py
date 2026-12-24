# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import copy
import contextlib
from datetime import datetime
import errno
import io
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import tempfile
import threading
import time
from types import SimpleNamespace
from unittest import TestCase, mock, skipUnless
import urllib.error

import update_all as updater
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'itemscraper'))
import update_audit as audit
import get_equipments
import release_items


class UpdateLauncherTests(TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(updater, 'ROOT', self.root).start()
        mock.patch.object(updater, 'REPORTS', self.root / '.update-reports').start()
        mock.patch.object(updater, 'FROM_CLIENT', set()).start()
        mock.patch.object(audit, 'ROOT', self.root).start()
        mock.patch.object(audit, 'DATA', self.root / 'fashionistapulp/fashionistapulp').start()
        mock.patch.object(audit, 'STATIC', self.root / 'fashionsite/chardata/static').start()
        (self.root / 'fashionista_version.py').write_text('FASHIONISTA_VERSION = "3.6.9.0"\n', encoding='utf-8')

    VERSION_FILE = ('FASHIONISTA_TOUCH_VERSION = "1.74"\nFASHIONISTA_RETRO_VERSION = "1.49"\n'
                    'FASHIONISTA_VERSION = "3.6.11.15"\nFASHIONISTA_BETA_VERSION = "3.7.0.0"\n'
                    'FASHIONISTA_DOFUS2_VERSION = "2.73.3.13"\n'
                    'WATCHED_RETRO_ASSET_DIGEST = "old"\nWATCHED_RETRO_ASSET_COUNT = 10\nLOCAL_EDIT = True\n')
    TARGETS = {'dofus3': '3.6.12.16', 'beta': '3.7.1.1', 'dofus2': '2.73.3.14'}

    def settings(self):
        settings = self.root / 'fashionsite/fashionsite/settings_test.py'
        settings.parent.mkdir(parents=True, exist_ok=True)
        settings.write_text('', encoding='utf-8')

    def args(self):
        return SimpleNamespace(running_file=self.root / 'RUNNING.md', step_timeout=60)

    def database(self, key, *ids):
        path = audit.database_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True)
        with audit.writable(path) as connection:
            connection.execute('CREATE TABLE items(id INTEGER)')
            connection.executemany('INSERT INTO items VALUES (?)', [(item,) for item in ids])
        return path

    def item_ids(self, key):
        with audit.readonly(audit.database_path(key)) as connection:
            return [row[0] for row in connection.execute('SELECT id FROM items ORDER BY id')]

    def image(self, relative, colour='red'):
        from PIL import Image
        path = audit.STATIC / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new('RGB', (2, 2), colour).save(path)
        return path

    def versions_run(self, keys):
        self.settings()
        (self.root / 'fashionista_version.py').write_text(self.VERSION_FILE, encoding='utf-8')
        audit.DATA.mkdir(parents=True, exist_ok=True)
        for key in keys:
            self.database(key, 1, 2)
            (audit.DATA / ('dofus_constants_%s.py' % key)).write_text('OLD = True\n', encoding='utf-8')
        rows = [{'key': key, 'current': updater.read_metadata()[updater.METADATA[key]],
                 'available': self.TARGETS[key], 'source': {'version': self.TARGETS[key]}} for key in keys]
        return rows, {row['key']: row for row in rows}

    def fake_import(self, command):
        job = updater.read_json(Path(command[-1]))
        key = job['key']
        with audit.writable(audit.database_path(key)) as connection:
            connection.execute('INSERT INTO items VALUES (99)')
        (audit.DATA / ('dofus_constants_%s.py' % key)).write_text('NEW = True\n', encoding='utf-8')
        translations = self.root / 'fashionsite/chardata/dynamic_translations.py'
        translations.parent.mkdir(parents=True, exist_ok=True)
        with translations.open('a', encoding='utf-8') as handle:
            handle.write('# %s\n' % key)
        return key

    def execute(self, rows, keys, images, run, by_key, snapshot=None):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), \
                mock.patch.object(updater, 'check_configuration'), \
                mock.patch.object(updater, 'probe', side_effect=lambda key: by_key[key]), \
                mock.patch.object(updater, 'run_command', side_effect=run), \
                mock.patch.object(updater, 'RETRY_DELAY', 0), \
                mock.patch.object(audit, 'snapshot', return_value=snapshot or {}), \
                mock.patch.object(audit, 'compare', return_value={'errors': [], 'warnings': []}):
            code = updater.execute(rows, keys, images, self.args())
        report_dir = next(updater.REPORTS.glob('2*'))
        recap = (report_dir / 'RECAP.md').read_text(encoding='utf-8')
        return code, updater.read_json(report_dir / 'report.json'), recap, output.getvalue()

    def test_an_unavailable_source_cannot_be_selected_and_wakfu_is_explicit(self):
        rows = [{'key': key, 'error': 'offline' if key == 'beta' else None, 'changed': True}
                for key in updater.VERSIONS]
        self.assertEqual(['dofus3', 'dofus2', 'touch', 'retro', 'touchbeta', 'retrobeta'],
                         updater.selection('all', rows))
        self.assertEqual(['touch', 'wakfu'], updater.selection('4,6', rows))
        self.assertEqual([], updater.selection('', rows))
        with self.assertRaises(ValueError):
            updater.selection('beta', rows)
        with self.assertRaises(ValueError):
            updater.selection('99', rows)

    def test_the_importable_version_uses_the_matching_api_and_archive(self):
        assets = [{'name': name + '.json'} for name in ('spells', 'effects', 'breeds', 'monsters', 'subareas', 'mounts', 'item_sets', 'recipes', 'en', 'fr', 'es', 'pt', 'de')]
        catalog = {'games': {'dofus': {'platforms': {'windows': {'dofus3': '6.0_3.6.11.0'}}}}}
        absent = urllib.error.HTTPError('url', 404, 'Not Found', {}, None)
        with mock.patch.object(updater, 'fetch_json', side_effect=[
                {'version': '3.6.10.0'}, absent, {'tag_name': '3.6.10.0', 'assets': assets}]) as fetch:
            row = updater.probe('dofus3', catalog)
        self.assertEqual('3.6.10.0', row['available'])
        self.assertTrue(row['warnings'])
        self.assertTrue(fetch.call_args_list[2].args[0].endswith('/releases/tags/3.6.10.0'))

    def test_an_incomplete_archive_is_not_importable(self):
        catalog = {'games': {'dofus': {'platforms': {'windows': {'dofus3': '6.0_3.6.10.0'}}}}}
        with mock.patch.object(updater, 'fetch_json', side_effect=[{'version': '3.6.10.0'}, catalog, {'assets': []}]):
            with self.assertRaisesRegex(ValueError, 'Incomplete archive'):
                updater.probe('dofus3')

    DATA_FILES = ('spells.json', 'effects.json', 'breeds.json', 'monsters.json', 'subareas.json', 'mounts.json', 'item_sets.json',
                  'recipes.json',
                  'en.json', 'fr.json', 'es.json', 'pt.json', 'de.json')
    ITEM_FILES = ('MAPPED_ITEMS.json', 'MAPPED_SETS.json', 'MAPPED_RECIPES.json')

    def release(self, *names, draft=False):
        return {'draft': draft, 'assets': [{'name': name} for name in names]}

    def dofusdude_probe(self, key, served, client, releases, local=None):
        channel = {'dofus3': 'dofus3', 'beta': 'beta', 'dofus2': 'main'}[key]
        catalog = {'games': {'dofus': {'platforms': {'windows': {channel: '6.0_' + client}}}}}
        if local:
            (self.root / 'fashionista_version.py').write_text(
                '%s = "%s"\n' % (updater.METADATA[key], local), encoding='utf-8')
        self.fetched_releases = []
        def fetch(url):
            if url == updater.APIS[key] + 'meta/version':
                return {'version': served, 'update_stamp': 'stamp'}
            if url == updater.CYTRUS:
                return catalog
            repo, tag = re.fullmatch(r'https://api\.github\.com/repos/dofusdude/([\w-]+)/releases/tags/(.+)', url).groups()
            self.assertEqual(updater.REPOS[key], repo)
            self.fetched_releases.append(tag)
            if tag not in releases:
                raise urllib.error.HTTPError(url, 404, 'Not Found', {}, None)
            return dict(releases[tag], tag_name=tag)
        with mock.patch.object(updater, 'fetch_json', side_effect=fetch):
            return updater.probe(key)

    def test_a_dofus3_or_beta_release_without_the_subareas_or_the_mounts_is_incomplete_but_dofus2_does_not_need_them(self):
        for missing in ('subareas.json', 'mounts.json', 'item_sets.json'):
            without = tuple(name for name in self.DATA_FILES if name != missing)
            for key in ('dofus3', 'beta'):
                with self.subTest(key=key, missing=missing):
                    with self.assertRaisesRegex(ValueError, 'Incomplete archive'):
                        self.dofusdude_probe(key, '3.7.4.4', '3.7.4.4', {'3.7.4.4': self.release(*without)})
            with self.subTest(key='dofus2', missing=missing):
                row = self.dofusdude_probe('dofus2', '2.73.3.14', '2.73.3.14', {'2.73.3.14': self.release(*without)})
                self.assertIsNone(row['error'])
                self.assertEqual('2.73.3.14', row['available'])

    def test_the_target_is_the_client_version_when_its_release_is_complete(self):
        for key in ('dofus3', 'beta'):
            with self.subTest(key=key):
                row = self.dofusdude_probe(key, '3.7.1.0', '3.7.4.4', {
                    '3.7.1.0': self.release(*self.DATA_FILES, *self.ITEM_FILES),
                    '3.7.4.4': self.release(*self.DATA_FILES, *self.ITEM_FILES)})
                self.assertIsNone(row['error'])
                self.assertEqual(('3.7.4.4', '3.7.4.4'), (row['available'], row['official']))
                self.assertEqual({'version': '3.7.4.4', 'archive': '3.7.4.4'}, row['source'])
                self.assertEqual('release files', row['items'])
                self.assertTrue(row['changed'])

    def test_the_api_stays_the_item_source_when_it_serves_the_client_version(self):
        row = self.dofusdude_probe('dofus3', '3.7.4.4', '3.7.4.4', {'3.7.4.4': self.release(*self.DATA_FILES)})
        self.assertEqual('3.7.4.4', row['available'])
        self.assertEqual({'version': '3.7.4.4', 'archive': '3.7.4.4', 'update_stamp': 'stamp'}, row['source'])
        self.assertEqual('dofusdude API', row['items'])
        self.assertEqual([], row['warnings'])

    def test_a_lagging_api_is_reported_with_both_numbers(self):
        row = self.dofusdude_probe('dofus3', '3.7.1.0', '3.7.4.4', {
            '3.7.1.0': self.release(*self.DATA_FILES), '3.7.4.4': self.release(*self.DATA_FILES, *self.ITEM_FILES)})
        self.assertEqual(1, len(row['warnings']))
        warning = row['warnings'][0]
        self.assertIn('API still serves 3.7.1.0', warning)
        self.assertIn('Ankama client is 3.7.4.4', warning)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            updater.show_versions([row])
        self.assertIn('To check: ' + warning, output.getvalue())
        self.assertIn('Importable data: 3.7.4.4 | Ankama client: 3.7.4.4 | items: release files', output.getvalue())
        report = updater.report_markdown({'status': updater.IMPORTED, 'directory': 'report',
                                          'versions': [dict(row, images=False)]})
        self.assertIn('- Items from: release files', report)
        self.assertIn('- To check: ' + warning, report)

    def test_an_incomplete_release_falls_back_to_the_api_version(self):
        cases = {'no release': {},
                 'no item files': {'3.7.4.4': self.release(*self.DATA_FILES)},
                 'draft': {'3.7.4.4': self.release(*self.DATA_FILES, *self.ITEM_FILES, draft=True)}}
        for case, client_release in cases.items():
            with self.subTest(case=case):
                row = self.dofusdude_probe('dofus3', '3.7.1.0', '3.7.4.4',
                                           {**client_release, '3.7.1.0': self.release(*self.DATA_FILES)})
                self.assertEqual('3.7.1.0', row['available'])
                self.assertEqual({'version': '3.7.1.0', 'archive': '3.7.1.0', 'update_stamp': 'stamp'}, row['source'])
                self.assertEqual('dofusdude API', row['items'])
                self.assertEqual(1, len(row['warnings']))
                self.assertIn('Ankama client is 3.7.4.4', row['warnings'][0])
                self.assertIn('importing 3.7.1.0', row['warnings'][0])

    def test_a_version_imported_from_its_release_files_is_then_no_change(self):
        for key in ('dofus3', 'beta'):
            with self.subTest(key=key):
                row = self.dofusdude_probe(key, '3.7.1.0', '3.7.4.4', {
                    '3.7.1.0': self.release(*self.DATA_FILES),
                    '3.7.4.4': self.release(*self.DATA_FILES, *self.ITEM_FILES)}, local='3.7.4.4')
                self.assertIsNone(row['error'])
                self.assertFalse(row['changed'])
                self.assertEqual(('3.7.4.4', '3.7.4.4'), (row['current'], row['available']))
                self.assertEqual('release files', row['items'])

    def test_a_client_waiting_for_its_release_over_an_older_api_is_no_change(self):
        row = self.dofusdude_probe('dofus3', '3.7.1.0', '3.7.5.0', {
            '3.7.1.0': self.release(*self.DATA_FILES),
            '3.7.4.4': self.release(*self.DATA_FILES, *self.ITEM_FILES)}, local='3.7.4.4')
        self.assertIsNone(row['error'])
        self.assertFalse(row['changed'])
        self.assertEqual('3.7.4.4', row['available'])
        self.assertEqual({'version': '3.7.4.4', 'archive': '3.7.4.4'}, row['source'])
        self.assertEqual(1, len(row['warnings']))
        for number in ('3.7.5.0', '3.7.1.0', '3.7.4.4'):
            self.assertIn(number, row['warnings'][0])
        self.assertIn('no change', row['warnings'][0])
        self.assertEqual([], updater.selection('changed', [row]))
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            updater.show_versions([row])
        self.assertIn('No change found', output.getvalue())

    def test_a_client_version_imported_from_the_game_files_before_its_release_is_no_change(self):
        for key in ('dofus3', 'beta'):
            with self.subTest(key=key):
                row = self.dofusdude_probe(key, '3.7.1.0', '3.7.5.0', {
                    '3.7.1.0': self.release(*self.DATA_FILES)}, local='3.7.5.0')
                self.assertIsNone(row['error'])
                self.assertFalse(row['changed'])
                self.assertEqual('3.7.5.0', row['available'])
                self.assertEqual({'version': '3.7.5.0', 'archive': None}, row['source'])
                self.assertEqual('game files', row['items'])
                self.assertIn('the local 3.7.5.0 came from the game files', row['warnings'][-1])

    def test_a_client_past_a_game_files_import_without_any_release_still_fails(self):
        with self.assertRaises(urllib.error.HTTPError):
            self.dofusdude_probe('beta', '3.7.1.0', '3.7.6.0', {
                '3.7.1.0': self.release(*self.DATA_FILES)}, local='3.7.5.0')

    def test_an_api_newer_than_the_client_is_imported_with_a_warning(self):
        row = self.dofusdude_probe('dofus3', '3.7.5.0', '3.7.4.4', {
            '3.7.5.0': self.release(*self.DATA_FILES),
            '3.7.4.4': self.release(*self.DATA_FILES, *self.ITEM_FILES)}, local='3.7.1.0')
        self.assertIsNone(row['error'])
        self.assertTrue(row['changed'])
        self.assertEqual('3.7.5.0', row['available'])
        self.assertEqual('dofusdude API', row['items'])
        self.assertEqual(['The dofusdude API serves 3.7.5.0, newer than the Ankama client 3.7.4.4.'], row['warnings'])
        self.assertEqual(['3.7.5.0'], self.fetched_releases)

    def test_a_local_version_newer_than_the_client_and_the_api_is_refused(self):
        with self.assertRaisesRegex(ValueError, r'3\.7\.4\.4 < 3\.7\.5\.0; downgrade refused'):
            self.dofusdude_probe('dofus3', '3.7.1.0', '3.7.4.4', {
                '3.7.1.0': self.release(*self.DATA_FILES),
                '3.7.4.4': self.release(*self.DATA_FILES, *self.ITEM_FILES)}, local='3.7.5.0')

    def test_dofus2_imports_what_its_api_serves_even_with_a_newer_complete_release(self):
        row = self.dofusdude_probe('dofus2', '2.73.3.14', '2.73.3.15', {
            '2.73.3.14': self.release(*self.DATA_FILES, *self.ITEM_FILES),
            '2.73.3.15': self.release(*self.DATA_FILES, *self.ITEM_FILES)}, local='2.73.3.13')
        self.assertIsNone(row['error'])
        self.assertEqual('2.73.3.14', row['available'])
        self.assertNotIn('items', row)
        self.assertEqual(['2.73.3.14'], self.fetched_releases)

    def test_the_dofus2_pipeline_reads_its_items_from_the_api_without_a_tag(self):
        import update_data_dofus2
        commands = {}
        def run_step(label, command, cwd=None):
            commands[label] = [str(part) for part in command]
            return True, []
        with mock.patch.object(update_data_dofus2, 'run_step', side_effect=run_step), \
                mock.patch.object(update_data_dofus2, 'set_dofus2_version', side_effect=lambda version: version), \
                mock.patch.object(update_data_dofus2.sys, 'argv', ['pipeline', '--version', '2.73.3.14', '--community-sources', '--skip-images']), \
                contextlib.redirect_stdout(io.StringIO()):
            update_data_dofus2.main()
        download = commands['items/download']
        self.assertIn('get_equipments.py', download[1])
        self.assertIn(updater.APIS['dofus2'], download)
        self.assertNotIn('--tag', download)
        self.assertNotIn('--repo', download)

    IMAGES = 'https://api.dofusdu.de/dofus3beta/v1/img/item'
    MAPPED_ITEMS = [
        {'ankama_id': 20, 'name': {'fr': 'Bois', 'en': 'Wood'}, 'description': {'fr': 'Du bois'},
         'type': {'name': {'fr': 'Bois'}, 'itemTypeId': 15, 'superTypeId': 9, 'categoryId': 2},
         'level': 10, 'iconId': 2002, 'pods': 1, 'conditions': None, 'effects': None},
        {'ankama_id': 30, 'name': {'fr': 'Dragodinde Amande'}, 'description': {'fr': ''},
         'type': {'name': {'fr': 'Dragodinde'}, 'itemTypeId': 247, 'superTypeId': 12, 'categoryId': 0},
         'level': 60, 'iconId': 3003, 'pods': 0, 'conditions': None, 'hasParentSet': False,
         'effects': [{'min': 1, 'max': 0, 'type': {'fr': 'PM'}, 'element_id': 8, 'is_meta': False,
                      'active': True, 'min_max_irrelevant': -1, 'templated': {'fr': '1 PM'}}]},
        {'ankama_id': 10, 'name': {'fr': 'Épée Test'}, 'description': {'fr': 'Une épée'},
         'type': {'name': {'fr': 'Épée'}, 'itemTypeId': 6, 'superTypeId': 2, 'categoryId': 0},
         'level': 50, 'iconId': 1001, 'pods': 5, 'hasParentSet': True,
         'parentSet': {'id': 5, 'name': {'fr': 'Panoplie Test'}},
         'criticalHitProbability': 5, 'criticalHitBonus': 10, 'maxCastPerTurn': 1, 'apCost': 4,
         'minRange': 1, 'range': 1,
         'conditions': {'is_operand': False, 'relation': 'and', 'children': [
             {'is_operand': True, 'value': {'operator': '>', 'value': 100, 'element_id': 7,
                                            'templated': {'fr': 'Force > 100'}}}]},
         'effects': [{'min': 10, 'max': 20, 'type': {'fr': 'Dommages Neutre'}, 'element_id': 100,
                      'is_meta': False, 'active': True, 'min_max_irrelevant': 0,
                      'templated': {'fr': '10 à 20 dommages Neutre'}}]},
    ]
    MAPPED_SETS = [{'ankama_id': 5, 'name': {'fr': 'Panoplie Test'}, 'items': [10], 'level': 50,
                    'contains_cosmetics': False, 'contains_cosmetics_only': False,
                    'effects': {'2': [{'min': 30, 'max': 0, 'type': {'fr': 'Force'}, 'element_id': 7,
                                       'is_meta': False, 'active': False, 'min_max_irrelevant': -1,
                                       'templated': {'fr': '30 Force'}}]}}]
    MAPPED_RECIPES = [{'result_id': 10, 'entries': [{'item_id': 20, 'quantity': 3}]}]

    def test_the_release_files_rebuild_the_api_item_pages(self):
        pages = release_items.rebuild(self.MAPPED_ITEMS, self.MAPPED_SETS, self.MAPPED_RECIPES, self.IMAGES,
                                      ['equipment', 'resources', 'mounts', 'sets'], languages=['fr'])
        self.assertEqual({'first': None, 'prev': None, 'next': None, 'last': None},
                         pages['equipment', 'fr']['_links'])
        equipment = pages['equipment', 'fr']['items']
        self.assertEqual([10, 30], [row['ankama_id'] for row in equipment])
        self.assertEqual({
            'ankama_id': 10, 'name': 'Épée Test', 'type': {'name': 'Épée', 'id': 6}, 'level': 50,
            'image_urls': {'icon': self.IMAGES + '/1001-64.png', 'sd': self.IMAGES + '/1001-128.png'},
            'description': 'Une épée',
            'recipe': [{'item_ankama_id': 20, 'item_subtype': 'resources', 'quantity': 3}],
            'conditions': {'is_operand': False, 'relation': 'and', 'children': [
                {'condition': {'operator': '>', 'int_value': 100, 'element': {'name': 'Force > 100', 'id': 7}},
                 'is_operand': True}]},
            'effects': [{'int_minimum': 10, 'int_maximum': 20,
                         'type': {'name': 'Dommages Neutre', 'id': 100, 'is_meta': False, 'is_active': True},
                         'ignore_int_min': False, 'ignore_int_max': False,
                         'formatted': '10 à 20 dommages Neutre'}],
            'is_weapon': True, 'pods': 5, 'parent_set': {'id': 5, 'name': 'Panoplie Test'},
            'critical_hit_probability': 5, 'critical_hit_bonus': 10, 'max_cast_per_turn': 1,
            'ap_cost': 4, 'range': {'min': 1, 'max': 1}}, equipment[0])
        self.assertEqual(['ankama_id', 'name', 'type', 'level', 'image_urls', 'description', 'recipe',
                          'conditions', 'effects', 'is_weapon', 'pods', 'parent_set', 'critical_hit_probability',
                          'critical_hit_bonus', 'max_cast_per_turn', 'ap_cost', 'range'], list(equipment[0]))
        self.assertEqual({'ankama_id': 20, 'name': 'Bois', 'type': {'name': 'Bois', 'id': 15}, 'level': 10,
                          'image_urls': {'icon': self.IMAGES + '/2002-64.png', 'sd': self.IMAGES + '/2002-128.png'},
                          'description': 'Du bois', 'pods': 1}, pages['resources', 'fr']['items'][0])
        self.assertEqual([{'ankama_id': 30, 'name': 'Dragodinde Amande',
                           'family': {'ankama_id': 247, 'name': 'Dragodinde'},
                           'image_urls': {'icon': self.IMAGES + '/3003-64.png', 'sd': self.IMAGES + '/3003-128.png'},
                           'effects': [{'int_minimum': 1, 'int_maximum': 0,
                                        'type': {'name': 'PM', 'id': 8, 'is_meta': False, 'is_active': True},
                                        'ignore_int_min': False, 'ignore_int_max': True, 'formatted': '1 PM'}]}],
                         pages['mounts', 'fr']['mounts'])
        self.assertEqual([{'ankama_id': 5, 'name': 'Panoplie Test', 'items': 1, 'level': 50,
                           'contains_cosmetics': False, 'contains_cosmetics_only': False,
                           'effects': {'2': [{'int_minimum': 30, 'int_maximum': 0,
                                              'type': {'name': 'Force', 'id': 7, 'is_meta': False,
                                                       'is_active': False},
                                              'ignore_int_min': False, 'ignore_int_max': True,
                                              'formatted': '30 Force'}]},
                           'equipment_ids': [10]}], pages['sets', 'fr']['sets'])

    def mapped_item(self, ankama_id, category, item_type, **fields):
        return dict({'ankama_id': ankama_id, 'name': {'fr': 'Objet %d' % ankama_id}, 'description': {'fr': ''},
                     'type': {'name': {'fr': 'Type %d' % item_type}, 'itemTypeId': item_type, 'superTypeId': 9,
                              'categoryId': category},
                     'level': 1, 'iconId': ankama_id, 'pods': 1, 'conditions': None, 'effects': None}, **fields)

    def mapped_effect(self, minimum, maximum, irrelevant, meta=False):
        return {'min': minimum, 'max': maximum, 'type': {'fr': 'Effet'}, 'element_id': 1, 'is_meta': meta,
                'active': True, 'min_max_irrelevant': irrelevant, 'templated': {'fr': 'Effet'}}

    def test_the_release_conversion_keeps_the_api_shape_of_rare_rows(self):
        items = [
            self.mapped_item(10, 0, 1, conditions={'is_operand': False, 'relation': 'and', 'children': None},
                             effects=[self.mapped_effect(5, 0, -2), self.mapped_effect(0, 0, 0, meta=True)]),
            self.mapped_item(40, 0, 1), self.mapped_item(50, 1, 12),
            self.mapped_item(60, 0, 242), self.mapped_item(70, 0, 245), self.mapped_item(80, 0, 246),
        ]
        recipes = [{'result_id': 10, 'entries': [{'item_id': 40, 'quantity': 1}, {'item_id': 50, 'quantity': 2}]}]
        sets = [{'ankama_id': 5, 'name': {'fr': 'Panoplie'}, 'items': [10, 40], 'level': 1,
                 'contains_cosmetics': False, 'contains_cosmetics_only': False,
                 'effects': {'2': None, '3': [self.mapped_effect(1, 0, -1)]}}]
        pages = release_items.rebuild(items, sets, recipes, self.IMAGES, ['equipment', 'mounts', 'sets'],
                                      languages=['fr'])
        equipment = {row['ankama_id']: row for row in pages['equipment', 'fr']['items']}
        self.assertEqual([10, 40, 60, 70, 80], sorted(equipment))
        weapon = equipment[10]
        self.assertEqual({'is_operand': False, 'relation': 'and'}, weapon['conditions'])
        self.assertEqual([(True, True, False), (True, True, True)],
                         [(row['ignore_int_min'], row['ignore_int_max'], row['type']['is_meta'])
                          for row in weapon['effects']])
        self.assertEqual([{'item_ankama_id': 40, 'item_subtype': 'equipment', 'quantity': 1},
                          {'item_ankama_id': 50, 'item_subtype': 'consumables', 'quantity': 2}], weapon['recipe'])
        self.assertEqual([(60, 242), (70, 245)], [(row['ankama_id'], row['family']['ankama_id'])
                                                  for row in pages['mounts', 'fr']['mounts']])
        tiers = pages['sets', 'fr']['sets'][0]['effects']
        self.assertEqual(['2', '3'], list(tiers))
        self.assertIsNone(tiers['2'])
        self.assertEqual([(False, True)], [(row['ignore_int_min'], row['ignore_int_max']) for row in tiers['3']])

    def test_an_unhandled_release_shape_stops_the_conversion(self):
        quest = copy.deepcopy(self.MAPPED_ITEMS)
        quest[0]['type']['categoryId'] = 3
        hidden = copy.deepcopy(self.MAPPED_ITEMS)
        hidden[2]['type']['categoryId'] = 4
        cases = {'category 4 item': (hidden, self.MAPPED_RECIPES),
                 'quest ingredient': (quest, self.MAPPED_RECIPES),
                 'unknown ingredient': (self.MAPPED_ITEMS, [{'result_id': 10, 'entries': [{'item_id': 99, 'quantity': 1}]}]),
                 'duplicated item': (self.MAPPED_ITEMS + self.MAPPED_ITEMS[:1], self.MAPPED_RECIPES)}
        for case, (items, recipes) in cases.items():
            with self.subTest(case=case):
                with self.assertRaisesRegex(release_items.UnhandledShape, 'wait for the dofusdude API'):
                    release_items.rebuild(items, self.MAPPED_SETS, recipes, self.IMAGES,
                                          ['equipment', 'quest_items', 'resources'], languages=['fr'])

    def item_download(self, served, *arguments, failing=None, listed=release_items.ASSETS):
        work = self.root / 'items'
        api_calls = []
        answers = iter([served] if isinstance(served, str) else served)
        latest = []
        def download(repo, tag, dest_root, filters=None, skip_existing=True, list_only=False):
            self.assertEqual(sorted(release_items.ASSETS), sorted(filters))
            self.assertFalse(skip_existing)
            folder = dest_root / tag
            folder.mkdir(parents=True, exist_ok=True)
            for name, rows in zip(release_items.ASSETS, (self.MAPPED_ITEMS, self.MAPPED_SETS, self.MAPPED_RECIPES)):
                if name in listed:
                    (folder / name).write_text(json.dumps(rows), encoding='utf-8')
            api_calls.append(('release', repo, tag))
            return list(listed)
        def get(url, timeout):
            api_calls.append(url)
            if url.endswith('/meta/version'):
                latest[:] = [next(answers, latest[0] if latest else None)]
                body = {'version': latest[0]}
            else:
                body = {'items': []}
            status = 500 if failing and url.endswith(failing) else 200
            return mock.Mock(status_code=status, json=lambda: body, raise_for_status=lambda: None)
        output = io.StringIO()
        with mock.patch.object(get_equipments, 'RAW_DIR', self.root / 'raw'), \
                mock.patch.object(get_equipments, 'download_assets', side_effect=download), \
                mock.patch.object(get_equipments.requests, 'get', side_effect=get), \
                contextlib.redirect_stdout(output):
            get_equipments.main(['--api-url', 'https://api.dofusdu.de/dofus3beta/v1/', '--work-dir', str(work),
                                 '--skip-endpoints', 'mounts', *arguments])
        return work, api_calls, output.getvalue()

    def test_the_item_download_reads_the_release_when_the_api_lags(self):
        work, calls, output = self.item_download('3.7.1.0', '--tag', '3.7.4.4', '--repo', 'dofusdude/dofus3-beta')
        self.assertEqual(['https://api.dofusdu.de/dofus3beta/v1/meta/version',
                          ('release', 'dofusdude/dofus3-beta', '3.7.4.4')], calls)
        self.assertIn('Warning: the dofusdude API serves 3.7.1.0, not 3.7.4.4', output)
        self.assertEqual(30, len(list(work.glob('all_*.json'))))
        self.assertFalse((work / 'all_mounts_fr.json').exists())
        equipment = json.loads((work / 'all_equipment_fr.json').read_text(encoding='utf-8'))
        self.assertEqual([10, 30], [row['ankama_id'] for row in equipment['items']])
        self.assertEqual(self.IMAGES + '/1001-64.png', equipment['items'][0]['image_urls']['icon'])
        sets = json.loads((work / 'all_sets_en.json').read_text(encoding='utf-8'))
        self.assertEqual([5], [row['ankama_id'] for row in sets['sets']])

    def test_item_files_left_by_another_repository_are_not_read_for_a_release_without_them(self):
        other = self.root / 'raw/3.7.4.4'
        other.mkdir(parents=True)
        for name in release_items.ASSETS:
            (other / name).write_text('[]', encoding='utf-8')
        for listed in ((), ('MAPPED_ITEMS.json', 'MAPPED_SETS.json')):
            with self.subTest(listed=listed):
                with self.assertRaises(SystemExit) as stopped:
                    self.item_download('3.7.1.0', '--tag', '3.7.4.4', listed=listed)
                self.assertIn('lacks', stopped.exception.code)
                self.assertIn('MAPPED_RECIPES.json', stopped.exception.code)
                self.assertEqual([], list((self.root / 'items').glob('all_*.json')))

    def test_the_item_download_reads_the_api_when_it_serves_the_tag(self):
        work, calls, output = self.item_download('3.7.4.4', '--tag', '3.7.4.4')
        self.assertEqual('https://api.dofusdu.de/dofus3beta/v1/meta/version', calls[0])
        self.assertEqual('https://api.dofusdu.de/dofus3beta/v1/meta/version', calls[-1])
        self.assertEqual(32, len(calls))
        self.assertNotIn('release', [call[0] for call in calls if isinstance(call, tuple)])
        self.assertIn('https://api.dofusdu.de/dofus3beta/v1/fr/items/equipment/all', calls)
        self.assertEqual(30, len(list(work.glob('all_*.json'))))

    def test_a_page_the_api_refuses_ends_the_item_download_with_an_error_code(self):
        for arguments in (('--tag', '3.7.4.4'), ()):
            with self.subTest(arguments=arguments):
                with self.assertRaises(SystemExit) as stopped:
                    self.item_download('3.7.4.4', *arguments, failing='/fr/items/resources/all')
                self.assertIsInstance(stopped.exception.code, str)
                self.assertIn('Failed to retrieve resources data for fr', stopped.exception.code)
                self.assertIn('Status code: 500', stopped.exception.code)

    def test_an_api_that_changes_version_during_the_item_download_fails_it(self):
        with self.assertRaises(SystemExit) as stopped:
            self.item_download(['3.7.4.4', '3.7.5.0'], '--tag', '3.7.4.4')
        self.assertIsInstance(stopped.exception.code, str)
        self.assertIn('moved from 3.7.4.4 to 3.7.5.0', stopped.exception.code)

    def test_both_dofus3_pipelines_pass_one_tag_to_items_data_and_spells(self):
        import update_data
        import update_data_beta
        for module, setter in ((update_data, 'set_version'), (update_data_beta, 'set_beta_version')):
            with self.subTest(pipeline=module.__name__):
                commands = {}
                def run_step(label, command, cwd=None):
                    commands[label] = [str(part) for part in command]
                    return True, []
                with mock.patch.object(module, 'run_step', side_effect=run_step), \
                        mock.patch.object(module, setter, side_effect=lambda version: version), \
                        mock.patch.object(module.sys, 'argv', ['pipeline', '--version', '3.7.4.4', '--community-sources', '--skip-images']), \
                        contextlib.redirect_stdout(io.StringIO()):
                    module.main()
                downloads = [commands[label] for label in ('items/download', 'data/download', 'spells/download')]
                for command in downloads:
                    self.assertEqual('3.7.4.4', command[command.index('--tag') + 1])
                self.assertEqual({'3.7.4.4'}, {command[command.index('--tag') + 1]
                                               for command in commands.values() if '--tag' in command})
                repos = {command[command.index('--repo') + 1] if '--repo' in command else None
                         for command in downloads}
                self.assertEqual(1, len(repos))
                if module is update_data:
                    for label in ('spells/constants', 'spells/variants', 'spells/reference', 'items/dracorunes'):
                        self.assertIn('--tag', commands[label], label)
                else:
                    self.assertIn('spells/constants', commands)

    def test_the_bomb_table_is_read_from_the_tag_the_pipeline_passes(self):
        from chardata.tests import itemscraper_module
        damage = itemscraper_module('generate_damage_spells')
        self.assertEqual('3.7.4.4', damage.parse_args(['--tag', '3.7.4.4']).tag)
        self.assertIsNone(damage.parse_args([]).tag)
        seen = []
        def load(path):
            seen.append(Path(path))
            return {'7': {'explodSpellId': 70}}
        with mock.patch.object(damage.Path, 'exists', return_value=True), \
                mock.patch.object(damage, '_load_datacenter_table', side_effect=load):
            table = damage._bomb_spells('dofus3', '9.9.9.9')
        self.assertEqual({7: 70}, table)
        self.assertEqual(['raw', '9.9.9.9', 'bomb_spells.json'], list(seen[0].parts[-3:]))

    def mapped_dir(self, *names):
        folder = self.root / 'mapped'
        folder.mkdir(exist_ok=True)
        for name, rows in zip(release_items.ASSETS, (self.MAPPED_ITEMS, self.MAPPED_SETS, self.MAPPED_RECIPES)):
            if name in names:
                (folder / name).write_text(json.dumps(rows), encoding='utf-8')
        return folder

    def test_a_mapped_dir_rebuilds_the_item_pages_with_nothing_downloaded(self):
        mapped = self.mapped_dir(*release_items.ASSETS)
        work, calls, output = self.item_download('3.7.1.0', '--mapped-dir', str(mapped))
        self.assertEqual([], calls)
        self.assertEqual(30, len(list(work.glob('all_*.json'))))
        equipment = json.loads((work / 'all_equipment_fr.json').read_text(encoding='utf-8'))
        expected = release_items.rebuild(self.MAPPED_ITEMS, self.MAPPED_SETS, self.MAPPED_RECIPES, self.IMAGES,
                                         ['equipment'], languages=['fr'])['equipment', 'fr']
        self.assertEqual(expected['items'], equipment['items'])
        sets = json.loads((work / 'all_sets_fr.json').read_text(encoding='utf-8'))
        self.assertEqual([5], [row['ankama_id'] for row in sets['sets']])

    def test_a_mapped_dir_without_one_of_its_files_writes_no_page(self):
        for kept in (('MAPPED_ITEMS.json', 'MAPPED_SETS.json'), ()):
            with self.subTest(kept=kept):
                mapped = self.mapped_dir(*kept)
                with self.assertRaises(SystemExit) as stopped:
                    self.item_download('3.7.1.0', '--mapped-dir', str(mapped))
                self.assertIn('MAPPED_RECIPES.json', stopped.exception.code)
                self.assertEqual([], list((self.root / 'items').glob('all_*.json')))

    BETA_STAMP = ('FASHIONISTA_BETA_VERSION = "%s"\n'
                  'PATCH_TIMELINE = {\n    \'beta\': [\n        (\'2026-09-17\', \'3.7\'),%s\n    ],\n}\n')

    def beta_stamp(self, version='3.7.3.3', timeline=''):
        path = self.root / 'fashionista_version.py'
        path.write_text(self.BETA_STAMP % (version, timeline), encoding='utf-8')
        return path

    def test_a_new_beta_patch_moves_the_one_stamp_and_notes_the_patch_once(self):
        import update_data_beta
        for timeline in ('', "\n        ('2026-11-20', '3.8'),"):
            with self.subTest(timeline=timeline):
                path = self.beta_stamp('3.7.3.3', timeline)
                with mock.patch.object(update_data_beta, 'ROOT', self.root), contextlib.redirect_stdout(io.StringIO()):
                    update_data_beta.set_beta_version('3.8.1.2')
                content = path.read_text(encoding='utf-8')
                self.assertIn('FASHIONISTA_BETA_VERSION = "3.8.1.2"', content)
                self.assertNotIn('ITEMS_VERSION', content)
                self.assertEqual(1, content.count("'3.8'),"))

    def local_beta_import(self, *extra):
        import update_data_beta
        raw = self.root / 'itemscraper' / 'raw' / '3.8.1.2'
        raw.mkdir(parents=True)
        for name in update_data_beta.LOCAL_RAW_FILES:
            (raw / name).write_text('[]', encoding='utf-8')
        commands = []
        def run_step(label, command, cwd=None):
            commands.append((label, [str(part) for part in command]))
            return True, []
        argv = ['pipeline', '--version', '3.8.1.2', '--local-raw', str(raw),
                '--local-mapped', str(self.root / 'mapped'), *extra]
        with mock.patch.object(update_data_beta, 'run_step', side_effect=run_step), \
                mock.patch.object(update_data_beta, 'ITEMSCRAPER', self.root / 'itemscraper'), \
                mock.patch.object(update_data_beta, 'set_beta_version', side_effect=lambda v: v), \
                mock.patch.object(update_data_beta.sys, 'argv', argv), \
                contextlib.redirect_stdout(io.StringIO()):
            update_data_beta.main()
        return raw, commands

    def test_a_local_beta_import_downloads_nothing_and_reads_its_extraction(self):
        raw, commands = self.local_beta_import('--local-icons', str(self.root / 'icons'))
        labels = [label for label, _ in commands]
        steps = dict(commands)
        self.assertFalse([label for label in labels if label in ('data/download', 'spells/download')])
        download = steps['items/download']
        self.assertEqual(str((self.root / 'mapped').resolve()), download[download.index('--mapped-dir') + 1])
        self.assertNotIn('--tag', download)
        for label in ('items/transform', 'items/weapon-conversions', 'spells/tooltips'):
            with self.subTest(step=label):
                self.assertEqual(str(raw), steps[label][steps[label].index('--raw-dir') + 1])
        self.assertEqual(str(raw), steps['items/dracorunes'][2])
        images = steps['item-images']
        self.assertEqual(str((self.root / 'icons').resolve()), images[images.index('--local-icons') + 1])
        for label in ('mount-looks', 'monster-subareas'):
            with self.subTest(step=label):
                self.assertEqual('3.8.1.2', steps[label][steps[label].index('--tag') + 1])
        self.assertFalse([label for label in labels if label in ('resource-icons', 'monster-images')])

    def test_a_local_beta_import_reads_the_map_and_icons_stored_with_its_extraction(self):
        import update_data_beta
        raw = self.root / 'itemscraper' / 'raw' / '3.8.1.2'
        (raw / 'img' / 'item').mkdir(parents=True)
        for name in update_data_beta.LOCAL_RAW_FILES + release_items.ASSETS:
            (raw / name).write_text('[]', encoding='utf-8')
        commands = []
        def run_step(label, command, cwd=None):
            commands.append((label, [str(part) for part in command]))
            return True, []
        argv = ['pipeline', '--version', '3.8.1.2', '--local-raw', str(raw)]
        with mock.patch.object(update_data_beta, 'run_step', side_effect=run_step),                 mock.patch.object(update_data_beta, 'ITEMSCRAPER', self.root / 'itemscraper'),                 mock.patch.object(update_data_beta, 'set_beta_version', side_effect=lambda v: v),                 mock.patch.object(update_data_beta.sys, 'argv', argv),                 contextlib.redirect_stdout(io.StringIO()):
            update_data_beta.main()
        steps = dict(commands)
        download = steps['items/download']
        self.assertEqual(str(raw.resolve()), download[download.index('--mapped-dir') + 1])
        images = steps['item-images']
        self.assertEqual(str((raw / 'img' / 'item').resolve()), images[images.index('--local-icons') + 1])

    def test_a_local_beta_import_without_its_map_stops_before_the_first_step(self):
        import update_data_beta
        raw = self.root / 'itemscraper' / 'raw' / '3.8.1.2'
        raw.mkdir(parents=True)
        for name in update_data_beta.LOCAL_RAW_FILES + release_items.ASSETS[1:]:
            (raw / name).write_text('[]', encoding='utf-8')
        argv = ['pipeline', '--version', '3.8.1.2', '--local-raw', str(raw)]
        errors = io.StringIO()
        with mock.patch.object(update_data_beta, 'run_step') as run_step, \
                mock.patch.object(update_data_beta, 'ITEMSCRAPER', self.root / 'itemscraper'), \
                mock.patch.object(update_data_beta, 'set_beta_version', side_effect=lambda v: v) as stamp, \
                mock.patch.object(update_data_beta.sys, 'argv', argv), \
                contextlib.redirect_stderr(errors), self.assertRaises(SystemExit):
            update_data_beta.main()
        self.assertIn(release_items.ASSETS[0], errors.getvalue())
        run_step.assert_not_called()
        stamp.assert_not_called()

    def test_a_local_beta_import_runs_the_whole_spell_chain_from_the_tag(self):
        raw, commands = self.local_beta_import()
        labels = [label for label, _ in commands]
        steps = dict(commands)
        for label in ('spells/transform', 'spells/variants', 'spells/reference', 'spells/states',
                      'spells/modifiers', 'spells/summons', 'monster-grades', 'monster-spells', 'stats/starting'):
            with self.subTest(step=label):
                self.assertEqual('3.8.1.2', steps[label][steps[label].index('--tag') + 1])
        duplicates = steps['spells/duplicates']
        self.assertEqual(str(raw.parent), duplicates[duplicates.index('--raw-root') + 1])
        self.assertIn('spells/constants', labels)
        self.assertLess(labels.index('spells/constants'), labels.index('spells/tooltips'))
        self.assertLess(labels.index('items/load-db'), labels.index('spells/tooltips'))

    def test_a_local_beta_import_restores_only_after_every_store_step(self):
        _, commands = self.local_beta_import()
        labels = [label for label, _ in commands]
        steps = dict(commands)
        self.assertLess(labels.index('items/keep-save'), labels.index('items/load-db'))
        stores = [label for label in labels if label.startswith(('spells/', 'drops/', 'monster-', 'craftjobs/',
                                                                  'items/obtainment', 'item-skins', 'mount-looks'))]
        self.assertTrue(stores)
        self.assertLess(max(labels.index(label) for label in stores), labels.index('items/keep-restore'))
        self.assertLess(labels.index('items/keep-restore'), labels.index('items/corrections'))
        self.assertEqual(steps['items/keep-save'][-1], steps['items/keep-restore'][-1])

    def test_the_beta_spell_icons_follow_the_beta_book_and_prune_nothing(self):
        _, commands = self.local_beta_import()
        images = [(label, command) for label, command in commands if label.startswith('spell-images')]
        self.assertEqual(['damage', 'class'], [command[command.index('--scope') + 1] for _, command in images])
        for label, command in images:
            with self.subTest(step=label):
                self.assertEqual('beta', command[command.index('--game-version') + 1])
                self.assertNotIn('--prune', command)

    def test_the_default_elements_and_golden_presets_follow_the_new_data(self):
        _, commands = self.local_beta_import()
        labels = [label for label, _ in commands]
        steps = dict(commands)
        defaults = steps['elements/defaults']
        self.assertIn('store_default_elements', defaults)
        self.assertEqual('beta', defaults[defaults.index('--game-version') + 1])
        self.assertLess(labels.index('spells/constants'), labels.index('elements/defaults'))
        self.assertLess(labels.index('items/corrections'), labels.index('elements/defaults'))
        if 'presets/golden' in steps:
            self.assertLess(labels.index('elements/defaults'), labels.index('presets/golden'))
            self.assertIn('chardata.tests_every_preset_keeps_its_weights_and_minimums', steps['presets/golden'])

    def test_a_local_extraction_outside_the_raw_folder_of_its_version_is_refused(self):
        import update_data_beta
        raw = self.root / 'elsewhere'
        raw.mkdir()
        errors = io.StringIO()
        argv = ['pipeline', '--version', '3.8.1.2', '--local-raw', str(raw), '--local-mapped', str(self.root)]
        with mock.patch.object(update_data_beta, 'run_step') as run_step, \
                mock.patch.object(update_data_beta, 'ITEMSCRAPER', self.root / 'itemscraper'), \
                mock.patch.object(update_data_beta.sys, 'argv', argv), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(errors):
            with self.assertRaises(SystemExit):
                update_data_beta.main()
        run_step.assert_not_called()
        self.assertIn('the spell steps read the raw folder of --version', errors.getvalue())

    def local_release(self, tag='3.8.2.5', skip=()):
        import update_data
        folder = self.root / 'local_releases' / tag
        folder.mkdir(parents=True)
        for name in update_data.LOCAL_RAW_FILES:
            if name not in skip:
                (folder / name).write_text('[]', encoding='utf-8')
        return folder

    def local_release_probe(self, folder, client='3.8.2.5', local='3.7.14.18'):
        (self.root / 'fashionista_version.py').write_text('FASHIONISTA_VERSION = "%s"\n' % local, encoding='utf-8')
        catalog = {'games': {'dofus': {'platforms': {'windows': {'dofus3': '6.0_' + client}}}}}
        fetched = []
        def fetch(url):
            fetched.append(url)
            return catalog
        with mock.patch.dict(updater.LOCAL_RELEASES, {'dofus3': folder}), \
                mock.patch.object(updater, 'fetch_json', side_effect=fetch):
            return updater.probe('dofus3'), fetched

    def test_a_local_release_of_the_client_version_is_the_source_and_dofusdude_is_not_asked(self):
        folder = self.local_release()
        row, fetched = self.local_release_probe(folder)
        self.assertEqual([updater.CYTRUS], fetched)
        self.assertEqual(('3.8.2.5', '3.8.2.5'), (row['available'], row['official']))
        self.assertEqual({'version': '3.8.2.5', 'archive': None, 'local_release': str(folder)}, row['source'])
        self.assertEqual('local release files', row['items'])
        self.assertTrue(row['changed'])
        self.assertIn(str(folder), row['warnings'][0])

    def test_the_local_release_files_cover_the_item_map(self):
        import update_data
        self.assertLessEqual(set(release_items.ASSETS), set(update_data.LOCAL_RAW_FILES))

    def test_a_local_release_of_another_version_or_missing_a_file_is_refused(self):
        cases = {'other version': (self.local_release('3.8.2.4'), 'not the Ankama client version 3.8.2.5'),
                 'missing file': (self.local_release(skip=('MAPPED_SETS.json',)), 'MAPPED_SETS.json')}
        for case, (folder, message) in cases.items():
            with self.subTest(case=case):
                with self.assertRaisesRegex(ValueError, message):
                    self.local_release_probe(folder)
        with self.assertRaisesRegex(ValueError, 'downgrade refused'):
            self.local_release_probe(self.local_release('3.8.2.6'), client='3.8.2.6', local='3.8.3.0')

    def test_a_staged_local_release_is_copied_into_the_raw_folder_of_its_version(self):
        import update_data
        folder = self.local_release()
        raw = updater.stage_local_release(str(folder), '3.8.2.5')
        self.assertEqual(self.root / 'itemscraper' / 'raw' / '3.8.2.5', raw)
        self.assertEqual(sorted(update_data.LOCAL_RAW_FILES), sorted(path.name for path in raw.iterdir()))
        self.assertEqual(raw, updater.stage_local_release(str(raw), '3.8.2.5'))

    def test_the_worker_hands_the_staged_local_release_to_the_dofus3_pipeline(self):
        folder = self.local_release()
        job = self.root / 'dofus3-job.json'
        updater.write_json(job, {'key': 'dofus3', 'available': '3.8.2.5', 'images': True, 'timeout': 60,
                                 'source': {'version': '3.8.2.5', 'archive': None, 'local_release': str(folder)}})
        seen = []
        pipeline = SimpleNamespace(__file__='update_data.py', main=lambda: seen.append(list(sys.argv)))
        with mock.patch.object(updater.importlib, 'import_module', return_value=pipeline), \
                mock.patch.object(sys, 'argv', list(sys.argv)):
            updater.worker(job)
        raw = self.root / 'itemscraper' / 'raw' / '3.8.2.5'
        self.assertEqual(['update_data.py', '--version', '3.8.2.5', '--local-raw', str(raw)], seen[0])
        self.assertTrue((raw / 'MAPPED_ITEMS.json').is_file())

    def test_a_local_dofus3_import_downloads_nothing_and_reads_its_extraction(self):
        import update_data
        raw = updater.stage_local_release(str(self.local_release()), '3.8.2.5')
        commands = []
        def run_step(label, command, cwd=None):
            commands.append((label, [str(part) for part in command]))
            return True, []
        argv = ['pipeline', '--version', '3.8.2.5', '--local-raw', str(raw)]
        with mock.patch.object(update_data, 'run_step', side_effect=run_step), \
                mock.patch.object(update_data, 'ITEMSCRAPER', self.root / 'itemscraper'), \
                mock.patch.object(update_data, 'TEST_SETTINGS', self.root / 'no_settings.py'), \
                mock.patch.object(update_data, 'set_version', side_effect=lambda v: v), \
                mock.patch.object(update_data.sys, 'argv', argv), \
                contextlib.redirect_stdout(io.StringIO()):
            update_data.main()
        steps = dict(commands)
        self.assertFalse([label for label, _ in commands if label in ('data/download', 'spells/download')])
        download = steps['items/download']
        self.assertEqual(str(raw.resolve()), download[download.index('--mapped-dir') + 1])
        self.assertNotIn('--tag', download)
        transform = steps['items/transform']
        self.assertEqual(str(raw), transform[transform.index('--raw-dir') + 1])
        for label in ('spells/transform', 'spells/reference', 'spells/summons', 'items/dracorunes', 'monster-spells'):
            with self.subTest(step=label):
                self.assertEqual('3.8.2.5', steps[label][steps[label].index('--tag') + 1])

    def test_a_local_dofus3_import_outside_its_raw_folder_or_incomplete_stops_before_the_first_step(self):
        import update_data
        incomplete = self.root / 'itemscraper' / 'raw' / '3.8.2.5'
        incomplete.mkdir(parents=True)
        cases = {'outside': (self.local_release(), 'the spell steps read the raw folder of --version'),
                 'incomplete': (incomplete, 'lacks items.json')}
        for case, (raw, message) in cases.items():
            with self.subTest(case=case):
                errors = io.StringIO()
                argv = ['pipeline', '--version', '3.8.2.5', '--local-raw', str(raw)]
                with mock.patch.object(update_data, 'run_step') as run_step, \
                        mock.patch.object(update_data, 'ITEMSCRAPER', self.root / 'itemscraper'), \
                        mock.patch.object(update_data, 'set_version') as stamp, \
                        mock.patch.object(update_data.sys, 'argv', argv), \
                        contextlib.redirect_stderr(errors), self.assertRaises(SystemExit):
                    update_data.main()
                run_step.assert_not_called()
                stamp.assert_not_called()
                self.assertIn(message, errors.getvalue())

    def test_retro_probe_loads_the_flat_itemscraper_modules(self):
        manifest = {key: '123' for key in ('items', 'itemstats', 'itemsets', 'crafts', 'classes', 'effects', 'spells')}
        metadata = {'FASHIONISTA_RETRO_VERSION': '1.49', 'WATCHED_RETRO_BUILD': 'old',
                    'WATCHED_RETRO_ASSET_DIGEST': 'old',
                    'WATCHED_RETRO_LANG': {key: 'old' for key in manifest}}
        catalog = {'games': {'retro': {'platforms': {'windows': {'main': 'retro_1.49.5.5656.445'}}}}}
        with mock.patch.object(updater, 'read_metadata', return_value=metadata), \
                mock.patch('cytrus_cdn.download_manifest', return_value=b'manifest'), \
                mock.patch('download_retro_langs.lang_root', return_value=self.LANG_ROOT), \
                mock.patch('download_retro_langs.fetch_manifest', return_value=manifest), \
                mock.patch('check_game_versions.retro_asset_entries', return_value=[{'name': 'clip.swf'}]), \
                mock.patch('check_game_versions.retro_asset_digest', return_value='digest'):
            row = updater.probe('retro', catalog)
        self.assertEqual('1.49.5', row['available'])
        self.assertEqual('1.49.5.5656.445', row['source']['build'])
        self.assertTrue(row['changed'])

    LANG_ROOT = 'https://dofusretro.cdn.ankama.com/static-data/612/lang'

    def retro_probe(self, watched_root, live_root, state=None):
        manifest = {key: '1399' for key in ('items', 'itemstats', 'itemsets', 'crafts', 'classes', 'effects', 'spells')}
        metadata = {'FASHIONISTA_RETRO_VERSION': '1.49.5', 'WATCHED_RETRO_BUILD': '1.49.5.5656.445',
                    'WATCHED_RETRO_ASSET_DIGEST': 'digest', 'WATCHED_RETRO_LANG_ROOT': watched_root,
                    'WATCHED_RETRO_LANG': dict(manifest)}
        catalog = {'games': {'retro': {'platforms': {'windows': {'main': '6.0_1.49.5.5656.445'}}}}}
        with mock.patch.object(updater, 'read_metadata', return_value=metadata), \
                mock.patch.object(updater, 'read_json', return_value=state or {}), \
                mock.patch('cytrus_cdn.download_manifest', return_value=b'manifest') as download, \
                mock.patch('download_retro_langs.lang_root', return_value=live_root) as root, \
                mock.patch('download_retro_langs.fetch_manifest', return_value=manifest) as fetch, \
                mock.patch('check_game_versions.retro_asset_entries', return_value={'clip.swf': 'a 1'}) as assets, \
                mock.patch('check_game_versions.retro_asset_digest', return_value='digest'):
            row = updater.probe('retro', catalog)
        return row, download, root, fetch, assets

    def test_the_retro_probe_reads_the_lang_versions_under_the_root_its_client_names(self):
        row, download, root, fetch, assets = self.retro_probe(self.LANG_ROOT, self.LANG_ROOT)
        download.assert_called_once_with('retro', version='6.0_1.49.5.5656.445')
        root.assert_called_once_with(manifest=b'manifest')
        self.assertEqual({(lang, self.LANG_ROOT) for lang in ('fr', 'en', 'es', 'pt', 'de')},
                         {call.args for call in fetch.call_args_list})
        assets.assert_called_once_with(manifest=b'manifest')
        self.assertEqual(self.LANG_ROOT, row['source']['lang_root'])
        self.assertFalse(row['changed'])

    def test_a_moved_retro_lang_root_is_a_change_even_with_the_same_versions(self):
        row = self.retro_probe(self.LANG_ROOT, 'https://dofusretro.cdn.ankama.com/static-data/613/lang')[0]
        self.assertTrue(row['changed'])

    def test_an_older_retro_build_or_lang_root_of_the_same_version_is_refused(self):
        older_root = 'https://dofusretro.cdn.ankama.com/static-data/611/lang'
        with self.assertRaisesRegex(ValueError, 'older than the last import, 1.49.5.5656.445'):
            self.retro_probe(self.LANG_ROOT, older_root)
        newer_build = {'retro': {'source': {'build': '1.49.5.5657.1', 'lang_root': self.LANG_ROOT}}}
        with self.assertRaisesRegex(ValueError, 'older than the last import, 1.49.5.5657.1'):
            self.retro_probe(self.LANG_ROOT, self.LANG_ROOT, newer_build)

    def saved_source_before_the_lang_root(self):
        old_root_versions = {key: '1301' for key in ('items', 'itemstats', 'itemsets', 'crafts', 'classes', 'effects',
                                                     'spells')}
        return {'retro': {'source': {'build': '1.49.5.5656.445',
                                     'languages': {lang: dict(old_root_versions) for lang in ('fr', 'en', 'es', 'pt', 'de')},
                                     'image_digest': 'digest', 'image_count': 1}}}

    def test_a_saved_retro_source_without_its_lang_root_is_not_a_change(self):
        row = self.retro_probe(self.LANG_ROOT, self.LANG_ROOT, self.saved_source_before_the_lang_root())[0]
        self.assertFalse(row['changed'])

    def test_a_saved_retro_source_without_its_lang_root_still_sees_a_moved_root(self):
        row = self.retro_probe(self.LANG_ROOT, 'https://dofusretro.cdn.ankama.com/static-data/613/lang',
                               self.saved_source_before_the_lang_root())[0]
        self.assertTrue(row['changed'])

    def test_touch_reads_the_build_shown_by_the_official_client(self):
        script = b'window.appInfo={version:"3.14.2"};window.buildVersion="1.74.5";assets="3.3.6_hash";'
        with mock.patch.object(updater.urllib.request, 'urlopen', return_value=io.BytesIO(script)):
            self.assertEqual('1.74.5', updater.touch_build_version())

    def test_a_missing_or_ambiguous_touch_build_is_not_guessed(self):
        for script in (b'<html>Unavailable</html>', b'window.appInfo={version:"3.14.2"}',
                       b'window.buildVersion="1.74.5";window.buildVersion="1.74.6";',
                       b'window.buildVersion="1.74.5-beta";'):
            with self.subTest(script=script), mock.patch.object(
                    updater.urllib.request, 'urlopen', return_value=io.BytesIO(script)):
                with self.assertRaisesRegex(ValueError, 'Touch build'):
                    updater.touch_build_version()

    def test_retro_shortens_only_a_valid_build(self):
        for raw in ('1.49.5', '1.49.5.5656.445-401e092', '6.0_1.49.5.5656.445-401e092'):
            self.assertEqual('1.49.5', updater.retro_game_version(raw))
        for raw in ('1.49', 'unknown', '1.49.5trailing'):
            with self.assertRaises(ValueError):
                updater.retro_game_version(raw)

    def touch_probe(self, build='1.74.5', previous=None, current='1.74.5', assets='3.3.6_hash'):
        config = {'assetsUrl': 'https://dofustouch.cdn.ankama.com/assets/' + assets,
                  'serverLanguages': ['fr', 'en'], 'dataUrl': 'https://example.invalid'}
        metadata = {'FASHIONISTA_TOUCH_VERSION': current, 'WATCHED_TOUCH_ASSETS': '3.3.6_hash'}
        state = {'touch': {'source': previous}} if previous else {}
        with mock.patch.object(updater, 'fetch_json', return_value=config), \
                mock.patch.object(updater, 'touch_build_version', return_value=build), \
                mock.patch.object(updater, 'read_metadata', return_value=metadata), \
                mock.patch.object(updater, 'read_json', return_value=state):
            return updater.probe('touch')

    def test_touch_build_and_resources_move_independently(self):
        previous = self.touch_probe()['source']
        self.assertFalse(self.touch_probe(previous=previous)['changed'])
        self.assertTrue(self.touch_probe(build='1.74.6', previous=previous)['changed'])
        row = self.touch_probe(assets='3.3.7_hash', previous=previous)
        self.assertTrue(row['changed'])
        self.assertEqual('1.74.5', row['available'])

    def test_older_touch_assets_of_the_same_build_are_refused(self):
        with self.assertRaisesRegex(ValueError, 'older than the last import, 3.3.6_hash'):
            self.touch_probe(assets='3.3.5_hash')

    def test_old_touch_state_is_revalidated_without_inventing_a_local_build(self):
        previous = self.touch_probe()['source']
        del previous['build']
        row = self.touch_probe(previous=previous, current='1.74')
        self.assertEqual('1.74', row['current'])
        self.assertEqual('1.74.5', row['available'])
        self.assertTrue(row['changed'])
        with self.assertRaisesRegex(ValueError, 'downgrade refused'):
            self.touch_probe(current='1.74.6')

    def test_console_and_report_separate_touch_build_from_assets(self):
        row = dict(self.touch_probe(current='1.74'), images=False)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            updater.show_versions([row])
        report = updater.report_markdown({'status': updater.IMPORTED, 'directory': 'report', 'versions': [row]})
        for rendered in (output.getvalue(), report):
            self.assertIn('Game build available: 1.74.5', rendered)
            self.assertIn('CDN assets: 3.3.6_hash', rendered)
            self.assertNotIn('Importable data: 3.3.6', rendered)
        self.assertIn('4. Dofus Touch (local version: 1.74)', output.getvalue())
        self.assertIn('is not the game build', output.getvalue())
        self.assertNotIn('is not the game build', report)
        self.assertIn('## Dofus Touch: NOT STARTED', report)

    def test_each_game_label_is_written_after_its_import_and_kept_when_tests_fail(self):
        self.settings()
        version_file = self.root / 'fashionista_version.py'
        for key, version in (('dofus3', '3.6.12.16'), ('beta', '3.7.1.1'), ('dofus2', '2.73.3.14'),
                             ('touch', '1.74.5'), ('retro', '1.49.5')):
            for exit_code in (0, 1):
                with self.subTest(key=key, exit_code=exit_code):
                    version_file.write_text(self.VERSION_FILE, encoding='utf-8')
                    row = {'key': key, 'current': updater.read_metadata()[updater.METADATA[key]],
                           'available': version, 'source': {'build': version}}
                    reports = self.root / ('reports-%s-%s' % (key, exit_code))
                    def run(command, log, **kwargs):
                        log.write_text('ok', encoding='utf-8')
                        if log.stem in ('generation', 'weapons', 'django'):
                            self.assertEqual(log.stem != 'weapons', kwargs['django'])
                            self.assertEqual(version, updater.read_metadata()[updater.METADATA[key]])
                            self.assertIn(key, updater.read_json(reports / 'state.json'))
                        return {'exit_code': exit_code if log.stem == 'django' else 0,
                                'log': str(log), 'seconds': .1}
                    with mock.patch.object(updater, 'REPORTS', reports), \
                            mock.patch.object(updater, 'check_configuration'), \
                            mock.patch.object(updater, 'probe', return_value=row), \
                            mock.patch.object(updater, 'run_command', side_effect=run), \
                            mock.patch.object(audit, 'snapshot', return_value={}), \
                            mock.patch.object(audit, 'compare', return_value={'errors': [], 'warnings': []}), \
                            contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(2 * exit_code, updater.execute([row], [key], {key: False}, self.args()))
                    self.assertEqual(version, updater.read_metadata()[updater.METADATA[key]])
                    self.assertIn('LOCAL_EDIT = True', version_file.read_text(encoding='utf-8'))
                    self.assertIn(key, updater.read_json(reports / 'state.json'))

    def test_exclusive_work_is_refused_without_removing_someone_elses_marker(self):
        running = self.root / 'RUNNING.md'
        running.write_text('# Work\n## En cours\nother rebuild\n', encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError, 'already running'):
            with updater.exclusive(running):
                self.fail('lock accepted')
        self.assertIn('other rebuild', running.read_text(encoding='utf-8'))
        self.assertFalse((self.root / '.update-data.lock').exists())

    def test_our_marker_is_removed_even_after_an_error(self):
        running = self.root / 'RUNNING.md'
        running.write_text('## En cours\n(rien)\n', encoding='utf-8')
        with self.assertRaises(ValueError):
            with updater.exclusive(running):
                self.assertIn('update_all pid=', running.read_text(encoding='utf-8'))
                raise ValueError('failure')
        self.assertNotIn('update_all pid=', running.read_text(encoding='utf-8'))
        self.assertFalse((self.root / '.update-data.lock').exists())

    def test_a_second_launcher_does_not_remove_the_existing_lock(self):
        running = self.root / 'missing-running.md'
        with updater.exclusive(running):
            with self.assertRaises(FileExistsError):
                with updater.exclusive(running):
                    pass
            self.assertTrue((self.root / '.update-data.lock').exists())

    def test_a_separate_process_cannot_take_the_active_guard(self):
        script = """import sys
from pathlib import Path
import update_all as u
u.ROOT = Path(sys.argv[1])
try:
    with u.update_guard():
        raise SystemExit(2)
except FileExistsError:
    pass
"""
        with updater.update_guard():
            result = subprocess.run([sys.executable, '-c', script, str(self.root)],
                                    cwd=Path(updater.__file__).parent, capture_output=True, timeout=15)
        self.assertEqual(0, result.returncode, result.stderr)

    def test_forced_process_exit_releases_the_guard_and_allows_marker_recovery(self):
        script = """import os, sys
from pathlib import Path
import update_all as u
u.ROOT = Path(sys.argv[1])
with u.exclusive(u.ROOT / 'RUNNING.md'):
    os._exit(0)
"""
        running = self.root / 'RUNNING.md'
        running.write_text('## En cours\n\n(rien)\n', encoding='utf-8')
        result = subprocess.run([sys.executable, '-c', script, str(self.root)],
                                cwd=Path(updater.__file__).parent, capture_output=True, timeout=15)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue((self.root / '.update-data.lock').exists())
        processes = [{'pid': os.getpid(), 'parent': 0, 'name': 'python', 'command': 'tests'}]
        with mock.patch.object(updater, 'process_snapshot', return_value=processes), \
                contextlib.redirect_stdout(io.StringIO()):
            with updater.exclusive(running):
                self.assertIn('pid=%d' % os.getpid(), running.read_text(encoding='utf-8'))
        self.assertFalse((self.root / '.update-data.lock').exists())
        self.assertNotIn('update_all pid=', running.read_text(encoding='utf-8'))

    def test_an_orphaned_running_marker_is_recovered_without_a_lock_file(self):
        running = self.root / 'RUNNING.md'
        running.write_text('## En cours\n\nupdate_all pid=999999 2026-09-22T20:52:15\n', encoding='utf-8')
        processes = [{'pid': os.getpid(), 'parent': 0, 'name': 'python', 'command': 'tests'}]
        with mock.patch.object(updater, 'process_snapshot', return_value=processes), \
                contextlib.redirect_stdout(io.StringIO()):
            with updater.exclusive(running):
                self.assertNotIn('999999', running.read_text(encoding='utf-8'))
        self.assertNotIn('update_all pid=', running.read_text(encoding='utf-8'))

    def test_a_dead_launcher_marker_is_recovered_but_other_work_is_preserved(self):
        marker = 'update_all pid=999999 2026-09-22T20:52:15+02:00'
        lock = self.root / '.update-data.lock'
        running = self.root / 'RUNNING.md'
        own = {'pid': os.getpid(), 'parent': 0, 'name': 'python', 'command': 'tests'}
        for other in ('', '\nother rebuild'):
            with self.subTest(other=other):
                lock.write_text(marker, encoding='utf-8')
                running.write_text('## En cours\n' + marker + other + '\n', encoding='utf-8')
                with mock.patch.object(updater, 'process_snapshot', return_value=[own]), \
                        contextlib.redirect_stdout(io.StringIO()):
                    if other:
                        with self.assertRaisesRegex(RuntimeError, 'other rebuild'):
                            with updater.exclusive(running):
                                self.fail('other work ignored')
                        self.assertIn('other rebuild', running.read_text(encoding='utf-8'))
                    else:
                        with updater.exclusive(running):
                            self.assertIn('pid=%s' % os.getpid(), lock.read_text(encoding='utf-8'))
                self.assertNotIn(marker, running.read_text(encoding='utf-8'))
                self.assertFalse(lock.exists())

    def test_active_or_unverifiable_processes_keep_the_old_lock(self):
        marker = 'update_all pid=999999 2026-09-22T20:52:15+02:00'
        lock = self.root / '.update-data.lock'
        running = self.root / 'RUNNING.md'
        own = {'pid': os.getpid(), 'parent': 0, 'name': 'python', 'command': 'tests'}
        for process in (
                {'pid': 999999, 'parent': 1, 'name': 'python', 'command': 'update_all.py'},
                {'pid': 12, 'parent': 999999, 'name': 'python', 'command': 'update_all.py --worker job.json'},
                {'pid': 13, 'parent': 1, 'name': 'python', 'command': 'update_data_touch.py'},
                None):
            with self.subTest(process=process):
                lock.write_text(marker, encoding='utf-8')
                running.write_text('## En cours\n' + marker + '\n', encoding='utf-8')
                with mock.patch.object(updater, 'process_snapshot', return_value=[own, process] if process else []):
                    with self.assertRaises(RuntimeError):
                        with updater.exclusive(running):
                            self.fail('active lock accepted')
                self.assertEqual(marker, lock.read_text(encoding='utf-8'))
                self.assertIn(marker, running.read_text(encoding='utf-8'))

    def test_a_python_program_unrelated_to_the_repository_does_not_keep_the_lock(self):
        marker = 'update_all pid=999999 2026-09-22T20:52:15+02:00'
        lock = self.root / '.update-data.lock'
        running = self.root / 'RUNNING.md'
        own = {'pid': os.getpid(), 'parent': 0, 'name': 'python', 'command': 'tests'}
        for process in (
                {'pid': 12, 'parent': 999999, 'name': 'python', 'command': 'python -m pylsp'},
                {'pid': 14, 'parent': 1, 'name': 'python', 'command': ''}):
            with self.subTest(process=process):
                lock.write_text(marker, encoding='utf-8')
                running.write_text('## En cours\n' + marker + '\n', encoding='utf-8')
                with mock.patch.object(updater, 'process_snapshot', return_value=[own, process]), \
                        contextlib.redirect_stdout(io.StringIO()):
                    with updater.exclusive(running):
                        pass
                self.assertFalse(lock.exists())

    def test_only_a_worker_started_after_the_dead_launcher_keeps_the_lock(self):
        stamp = '2026-09-22T20:52:15+02:00'
        marker = 'update_all pid=999999 ' + stamp
        written = datetime.fromisoformat(stamp).timestamp()
        lock = self.root / '.update-data.lock'
        running = self.root / 'RUNNING.md'
        own = {'pid': os.getpid(), 'parent': 0, 'name': 'python', 'command': 'tests'}
        for started, kept in ((written - 3600, False), (written + 60, True), (None, True)):
            process = {'pid': 12, 'parent': 11, 'name': 'python.exe', 'started': started,
                       'command': 'python -c "from multiprocessing.spawn import spawn_main; spawn_main(parent_pid=11)"'}
            with self.subTest(started=started):
                lock.write_text(marker, encoding='utf-8')
                running.write_text('## En cours\n' + marker + '\n', encoding='utf-8')
                with mock.patch.object(updater, 'process_snapshot', return_value=[own, process]), \
                        contextlib.redirect_stdout(io.StringIO()):
                    if kept:
                        with self.assertRaisesRegex(RuntimeError, 'pid 12'):
                            with updater.exclusive(running):
                                self.fail('lock taken')
                    else:
                        with updater.exclusive(running):
                            pass
                self.assertEqual(kept, lock.exists())

    @skipUnless(os.name == 'nt', 'reads the Windows process list')
    def test_the_process_list_says_when_this_test_started(self):
        rows = {row['pid']: row for row in updater.process_snapshot()}
        self.assertLessEqual(abs(rows[os.getpid()]['started'] - time.time()), 86400)

    def test_worker_passes_the_target_version_without_changing_the_site_label(self):
        for key, setter in (('dofus3', 'set_version'), ('beta', 'set_beta_version'), ('dofus2', 'set_dofus2_version')):
            with self.subTest(key=key):
                module = SimpleNamespace(__file__='legacy.py')
                write = mock.Mock()
                setattr(module, setter, write)
                def main():
                    version = module.__dict__[setter](updater.sys.argv[2])
                    self.assertEqual('3.7.1.1', version)
                    module.run_step('spells/download', ['python', 'download_raw_data.py', version])
                module.main = main
                def run(command, log, *args, **kwargs):
                    self.assertIn('3.7.1.1', command)
                    log.write_text('ok', encoding='utf-8')
                    return {'exit_code': 0, 'log': str(log)}
                job = self.root / 'job.json'
                updater.write_json(job, {'key': key, 'images': False, 'available': '3.7.1.1', 'timeout': 60})
                with mock.patch.object(updater.importlib, 'import_module', return_value=module), \
                        mock.patch.object(updater, 'run_command', side_effect=run), \
                        mock.patch.object(updater.sys, 'argv', []), contextlib.redirect_stdout(io.StringIO()):
                    updater.worker(job)
                write.assert_not_called()

    def test_the_worker_hands_the_touch_pipeline_the_build_being_imported(self):
        for key, more in (('touch', []), ('touchbeta', ['--channel', 'early'])):
            with self.subTest(key=key):
                seen = []
                pipeline = SimpleNamespace(__file__='update_data_touch.py', main=lambda: seen.append(list(sys.argv)))
                job = self.root / 'job.json'
                updater.write_json(job, {'key': key, 'images': True, 'available': '9.8.7', 'timeout': 60})
                with mock.patch.object(updater.importlib, 'import_module', return_value=pipeline), \
                        mock.patch.object(sys, 'argv', list(sys.argv)):
                    updater.worker(job)
                self.assertEqual([['update_data_touch.py', '--version', '9.8.7', *more]], seen)

    def test_backup_restores_local_edits_and_removes_new_output(self):
        data = audit.DATA
        data.mkdir(parents=True)
        constants = data / 'dofus_constants.py'
        constants.write_text('LOCAL_CHANGE = True\n', encoding='utf-8')
        database = audit.database_path('touch')
        with audit.writable(database) as conn:
            conn.execute('CREATE TABLE items(id INTEGER)')
            conn.execute('INSERT INTO items VALUES (1)')
        saved = self.root / 'backup'
        manifest = audit.backup_runtime(['touch'], False, saved)
        constants.write_text('BROKEN = True\n', encoding='utf-8')
        with audit.writable(database) as conn:
            conn.execute('DELETE FROM items')
        reference = self.root / 'fashionsite/chardata/spell_reference/touch.json'
        reference.parent.mkdir(parents=True)
        reference.write_text('{}', encoding='utf-8')
        audit.restore_runtime(manifest, saved)
        self.assertEqual('LOCAL_CHANGE = True\n', constants.read_text(encoding='utf-8'))
        with audit.readonly(database) as conn:
            self.assertEqual([(1,)], conn.execute('SELECT * FROM items').fetchall())
        self.assertFalse(reference.exists())

    def test_bad_backup_is_rejected_before_any_restoration(self):
        saved = self.root / 'backup'
        manifest = audit.backup_runtime([], False, saved)
        (saved / 'fashionista_version.py').write_text('damaged', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Corrupted backup'):
            audit.restore_runtime(manifest, saved)

    def test_restoration_does_not_rewrite_unchanged_images(self):
        directory = audit.STATIC / 'chardata/items'
        directory.mkdir(parents=True)
        changed = directory / 'changed.png'
        unchanged = directory / 'unchanged.png'
        changed.write_bytes(b'old')
        unchanged.write_bytes(b'same')
        saved = self.root / 'backup'
        manifest = audit.backup_runtime([], True, saved)
        changed.write_bytes(b'new')
        with mock.patch.object(audit, 'replace_file', wraps=audit.replace_file) as replace:
            audit.restore_runtime(manifest, saved)
        self.assertEqual(b'old', changed.read_bytes())
        self.assertEqual([changed], [call.args[1] for call in replace.call_args_list])

    def test_a_download_that_prints_failure_but_exits_zero_stops_the_pipeline(self):
        calls = []
        module = SimpleNamespace(__file__='legacy.py')
        def main():
            module.run_step('items/download', ['python', 'download.py'])
            calls.append('would rebuild')
        module.main = main
        def run(command, log, *args, **kwargs):
            log.write_text('Failed to retrieve equipment data for fr.\nFinished\n', encoding='utf-8')
            return {'exit_code': 0, 'log': str(log)}
        job = self.root / 'job.json'
        updater.write_json(job, {'key': 'dofus3', 'images': False, 'available': '3.6.10.0', 'timeout': 60})
        with mock.patch.object(updater.importlib, 'import_module', return_value=module), mock.patch.object(updater, 'run_command', side_effect=run), mock.patch.object(updater.sys, 'argv', []), \
                mock.patch.object(updater, 'RETRY_DELAY', 0), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, 'Step failed'):
                updater.worker(job)
        self.assertEqual([], calls)
        self.assertEqual(1, updater.read_json(self.root / 'dofus3-steps.json')[0]['exit_code'])
        self.assertIn('Failed to retrieve', updater.read_json(self.root / 'dofus3-steps.json')[0]['error'])

    def test_without_images_skips_retro_artwork_and_touch_spell_icons(self):
        for version in ('touch', 'retro'):
            module = SimpleNamespace(__file__='legacy.py')
            def main():
                module.run_step('monsters/artworks', ['python', 'artwork.py'])
                module.run_step('spells/build', ['python', 'get_spells_touch.py'])
            module.main = main
            commands = []
            def run(command, log, *args, **kwargs):
                commands.append(command)
                log.write_text('ok\n', encoding='utf-8')
                return {'exit_code': 0, 'log': str(log)}
            job = self.root / 'job.json'
            updater.write_json(job, {'key': version, 'images': False, 'available': 'tag', 'timeout': 60})
            with mock.patch.object(updater.importlib, 'import_module', return_value=module), \
                    mock.patch.object(updater, 'run_command', side_effect=run), \
                    mock.patch.object(updater.sys, 'argv', []), contextlib.redirect_stdout(io.StringIO()):
                updater.worker(job)
            self.assertEqual(1, len(commands))
            if version == 'touch':
                self.assertIn('--skip-images', commands[0])

    def run_worker(self, key, label, command, run, available='3.6.10.0'):
        module = SimpleNamespace(__file__='legacy.py')
        def main():
            module.run_step(label, command)
        module.main = main
        job = self.root / 'job.json'
        updater.write_json(job, {'key': key, 'images': False, 'available': available, 'timeout': 60})
        output = io.StringIO()
        with mock.patch.object(updater.importlib, 'import_module', return_value=module), \
                mock.patch.object(updater, 'run_command', side_effect=run), \
                mock.patch.object(updater.sys, 'argv', []), \
                mock.patch.object(updater.time, 'sleep') as sleep, contextlib.redirect_stdout(output):
            try:
                updater.worker(job)
            except RuntimeError as exc:
                return sleep, output.getvalue(), exc
        return sleep, output.getvalue(), None

    WATCHED_FILE = ('FASHIONISTA_TOUCH_VERSION = "1.74"\nFASHIONISTA_RETRO_VERSION = "1.49"\n'
                    'WATCHED_RETRO_BUILD = "1.49.3.1"\nWATCHED_TOUCH_ASSETS = "3.3.5_old"\n'
                    'WATCHED_RETRO_LANG_ROOT = "https://dofusretro.cdn.ankama.com/lang"\n'
                    "WATCHED_RETRO_LANG = {\n    'items': '1260',\n    'spells': '1254',\n}\n"
                    'WATCHED_RETRO_ASSET_DIGEST = "old"\nWATCHED_RETRO_ASSET_COUNT = 10\n')

    def test_an_import_names_its_source_for_the_version_watch(self):
        path = self.root / 'fashionista_version.py'
        path.write_text(self.WATCHED_FILE, encoding='utf-8')
        touch = {'key': 'touch', 'available': '1.74.5', 'images': False,
                 'source': {'build': '1.74.5', 'assets': '3.3.6_new'}}
        retro = {'key': 'retro', 'available': '1.49.5', 'images': True,
                 'source': {'build': '1.49.5.2', 'languages': {'fr': {'items': '1261', 'spells': '1254'}},
                            'image_digest': 'new', 'image_count': 12}}
        with contextlib.redirect_stdout(io.StringIO()):
            updater.set_game_versions([touch, retro])
        metadata = updater.read_metadata()
        self.assertEqual('3.3.6_new', metadata['WATCHED_TOUCH_ASSETS'])
        self.assertEqual('1.49.5.2', metadata['WATCHED_RETRO_BUILD'])
        self.assertEqual({'items': '1261', 'spells': '1254'}, metadata['WATCHED_RETRO_LANG'])
        self.assertEqual(('new', 12), (metadata['WATCHED_RETRO_ASSET_DIGEST'],
                                       metadata['WATCHED_RETRO_ASSET_COUNT']))
        restored = updater.transplant_label(path.read_text(encoding='utf-8'), self.WATCHED_FILE, 'retro')
        path.write_text(restored, encoding='utf-8')
        metadata = updater.read_metadata()
        self.assertEqual(('1.49', '1.49.3.1', 'old'), (metadata['FASHIONISTA_RETRO_VERSION'],
                                                       metadata['WATCHED_RETRO_BUILD'],
                                                       metadata['WATCHED_RETRO_ASSET_DIGEST']))
        self.assertEqual('3.3.6_new', metadata['WATCHED_TOUCH_ASSETS'])

    def test_a_retro_import_records_the_lang_root_it_read(self):
        path = self.root / 'fashionista_version.py'
        path.write_text(self.WATCHED_FILE, encoding='utf-8')
        retro = {'key': 'retro', 'available': '1.49.5', 'images': False,
                 'source': {'build': '1.49.5.2', 'lang_root': self.LANG_ROOT,
                            'languages': {'fr': {'items': '1399', 'spells': '1393'}}}}
        with contextlib.redirect_stdout(io.StringIO()):
            updater.set_game_versions([retro])
        metadata = updater.read_metadata()
        self.assertEqual(self.LANG_ROOT, metadata['WATCHED_RETRO_LANG_ROOT'])
        self.assertEqual({'items': '1399', 'spells': '1393'}, metadata['WATCHED_RETRO_LANG'])
        restored = updater.transplant_label(path.read_text(encoding='utf-8'), self.WATCHED_FILE, 'retro')
        path.write_text(restored, encoding='utf-8')
        self.assertEqual('https://dofusretro.cdn.ankama.com/lang', updater.read_metadata()['WATCHED_RETRO_LANG_ROOT'])

    def test_the_retro_worker_hands_the_probed_lang_root_to_every_step(self):
        module = SimpleNamespace(__file__='legacy.py')
        def main():
            module.run_step('lang/download-fr', ['python', 'download_retro_langs.py'])
        module.main = main
        seen = []
        def run(command, log, *args, **kwargs):
            seen.append(os.environ.get('RETRO_LANG_ROOT'))
            log.write_text('ok', encoding='utf-8')
            return {'exit_code': 0, 'log': str(log)}
        job = self.root / 'job.json'
        updater.write_json(job, {'key': 'retro', 'images': False, 'available': '1.49.5', 'timeout': 60,
                                 'source': {'lang_root': self.LANG_ROOT}})
        with mock.patch.dict(os.environ, {}), \
                mock.patch.object(updater.importlib, 'import_module', return_value=module), \
                mock.patch.object(updater, 'run_command', side_effect=run), \
                mock.patch.object(updater.sys, 'argv', []), contextlib.redirect_stdout(io.StringIO()):
            updater.worker(job)
        self.assertEqual([self.LANG_ROOT], seen)

    def test_retro_images_left_alone_keep_the_watched_render_digest(self):
        path = self.root / 'fashionista_version.py'
        path.write_text(self.WATCHED_FILE, encoding='utf-8')
        retro = {'key': 'retro', 'available': '1.49.5', 'images': False,
                 'source': {'build': '1.49.5.2', 'image_digest': 'new', 'image_count': 12}}
        with contextlib.redirect_stdout(io.StringIO()):
            updater.set_game_versions([retro])
        self.assertEqual('old', updater.read_metadata()['WATCHED_RETRO_ASSET_DIGEST'])

    def test_the_real_version_file_holds_every_watched_constant(self):
        import fashionista_version
        for names in updater.WATCHED.values():
            for name in names:
                self.assertTrue(hasattr(fashionista_version, name), name)

    def test_a_step_that_failed_twice_is_not_listed_as_saved_by_its_retry(self):
        retried = {'step': 'item-images', 'exit_code': 0, 'retried': {'error': 'x', 'log': 'l'}}
        failed = {'step': 'items/dump', 'exit_code': 1, 'retried': {'error': 'x', 'log': 'l'}}
        row = {'key': 'wakfu', 'status': updater.RESTORED, 'steps': [retried, failed]}
        block = '\n'.join(updater.version_block(row))
        self.assertIn('on the second attempt: ' + updater.step_title('item-images'), block)
        self.assertNotIn(updater.step_title('items/dump'), block.split('on the second attempt')[1])

    def test_a_network_step_is_tried_again_once_after_20_seconds(self):
        calls = []
        def run(command, log, *args, **kwargs):
            calls.append(command)
            log.write_text('Failed to retrieve equipment data for fr.\n' if len(calls) == 1 else 'ok\n', encoding='utf-8')
            return {'exit_code': 0, 'log': str(log), 'seconds': .1}
        sleep, output, error = self.run_worker('dofus3', 'items/download', ['python', 'get_equipments.py'], run)
        self.assertIsNone(error)
        self.assertEqual(2, len(calls))
        sleep.assert_called_once_with(20)
        step = updater.read_json(self.root / 'dofus3-steps.json')[0]
        self.assertEqual(0, step['exit_code'])
        self.assertIn('Failed to retrieve', step['retried']['error'])
        self.assertIn('Failed to retrieve', Path(step['retried']['log']).read_text(encoding='utf-8'))
        self.assertIn('Second attempt', Path(step['log']).read_text(encoding='utf-8'))
        self.assertIn('trying again in 20 s', output)

    def test_a_local_step_or_a_timed_out_download_is_not_tried_again(self):
        for label, failure in (('items/transform', None), ('items/download', TimeoutError('Timed out'))):
            with self.subTest(label=label):
                calls = []
                def run(command, log, *args, **kwargs):
                    calls.append(command)
                    if failure:
                        raise failure
                    log.write_text('Traceback (most recent call last):\nValueError: bad\n', encoding='utf-8')
                    return {'exit_code': 1, 'log': str(log)}
                sleep, output, error = self.run_worker('dofus3', label, ['python', 'script.py'], run)
                self.assertRegex(str(error), 'Step failed')
                self.assertEqual(1, len(calls))
                sleep.assert_not_called()

    def test_wakfu_spells_are_harvested_for_the_build_being_imported(self):
        commands = []
        def run(command, log, *args, **kwargs):
            commands.append(command)
            log.write_text('ok\n', encoding='utf-8')
            return {'exit_code': 0, 'log': str(log)}
        self.run_worker('wakfu', 'data/spells fr', ['python', 'itemscraper/get_spells_wakfu.py', '--lang', 'fr'],
                        run, available='1.93.1.62')
        self.assertEqual(['--version', '1.93.1.62'], commands[0][-2:])

    def test_unknown_stats_are_reported_without_zero_count_noise(self):
        self.assertEqual(['Missing translation for New stat'], updater.log_notices([
            'Missing translation for New stat', '0 unresolved', 'No warnings', 'Missing translation for New stat']))

    def test_a_failed_pipeline_is_restored_before_releasing_the_lock(self):
        self.settings()
        version_file = self.root / 'fashionista_version.py'
        original = version_file.read_bytes()
        row = {'key': 'dofus3', 'current': '3.6.9.0', 'available': '3.6.10.0', 'source': {'version': '3.6.10.0'}}
        def run(command, log, **kwargs):
            version_file.write_text('FASHIONISTA_VERSION = "3.6.10.0"', encoding='utf-8')
            log.write_text('failed', encoding='utf-8')
            return {'exit_code': 1, 'log': str(log), 'seconds': .1}
        original_restore = audit.restore_runtime
        def restore(manifest, source, **kwargs):
            self.assertTrue((self.root / '.update-data.lock').exists())
            return original_restore(manifest, source, **kwargs)
        with mock.patch.object(audit, 'restore_runtime', side_effect=restore):
            code, report, recap, output = self.execute([row], ['dofus3'], {'dofus3': False}, run, {'dofus3': row})
        self.assertEqual(1, code)
        self.assertEqual(original, version_file.read_bytes())
        self.assertFalse((self.root / '.update-data.lock').exists())
        self.assertFalse((updater.REPORTS / 'state.json').exists())
        self.assertEqual('FAILED', report['status'])
        self.assertEqual('FAILED, RESTORED', report['versions'][0]['status'])
        self.assertEqual([], report['checks'])

    def test_a_failed_version_is_restored_and_the_next_versions_still_run(self):
        rows, by_key = self.versions_run(['dofus3', 'beta', 'dofus2'])
        imported = []
        def run(command, log, **kwargs):
            log.write_text('ok', encoding='utf-8')
            if '--worker' not in command:
                return {'exit_code': 0, 'log': str(log), 'seconds': .1}
            key = self.fake_import(command)
            imported.append(key)
            if key == 'beta':
                updater.write_json(log.parent / 'beta-steps.json', [
                    {'step': 'items/load-db', 'exit_code': 1, 'log': 'load.log', 'error': 'disk I/O error'}])
                return {'exit_code': 1, 'log': str(log)}
            return {'exit_code': 0, 'log': str(log)}
        code, report, recap, output = self.execute(rows, ['dofus3', 'beta', 'dofus2'],
                                                   dict.fromkeys(by_key, False), run, by_key)
        self.assertEqual(1, code)
        self.assertEqual(['dofus3', 'beta', 'dofus2'], imported)
        self.assertEqual(['IMPORTED', 'FAILED, RESTORED', 'IMPORTED'], [row['status'] for row in report['versions']])
        self.assertEqual('PARTLY IMPORTED', report['status'])
        self.assertEqual([1, 2, 99], self.item_ids('dofus3'))
        self.assertEqual([1, 2], self.item_ids('beta'))
        self.assertEqual([1, 2, 99], self.item_ids('dofus2'))
        self.assertEqual('OLD = True\n', (audit.DATA / 'dofus_constants_beta.py').read_text(encoding='utf-8'))
        metadata = updater.read_metadata()
        self.assertEqual(('3.6.12.16', '3.7.0.0', '2.73.3.14'), (metadata['FASHIONISTA_VERSION'],
                         metadata['FASHIONISTA_BETA_VERSION'], metadata['FASHIONISTA_DOFUS2_VERSION']))
        self.assertEqual(['dofus2', 'dofus3'], sorted(updater.read_json(updater.REPORTS / 'state.json')))
        self.assertIn('## Dofus 3 Beta: FAILED, RESTORED', recap)
        self.assertIn('Cause: Loading the database: disk I/O error', recap)
        self.assertIn('Dofus 3 Beta: FAILED, RESTORED\n  Cause: Loading the database: disk I/O error', output)
        self.assertTrue(recap.startswith('# PARTLY IMPORTED\n'))
        self.assertNotIn('Restore to finish', recap)

    def test_a_test_suite_failure_keeps_the_data_and_lists_the_failing_tests(self):
        rows, by_key = self.versions_run(['dofus3'])
        failures = ['FAIL: test_icons (chardata.tests.ItemDatabaseIntegrityTests.test_icons)',
                    'ERROR: test_shiny (chardata.tests_temporix.TheReviewOfTheModeTests.test_shiny)']
        def run(command, log, **kwargs):
            if '--worker' in command:
                self.fake_import(command)
            log.write_text('\n'.join(failures + ['FAILED (failures=1, errors=1)']) if log.stem == 'django' else 'ok',
                           encoding='utf-8')
            return {'exit_code': int(log.stem == 'django'), 'log': str(log), 'seconds': .1}
        code, report, recap, output = self.execute(rows, ['dofus3'], {'dofus3': False}, run, by_key)
        self.assertEqual(2, code)
        self.assertEqual('IMPORTED, TESTS TO REVIEW', report['status'])
        self.assertEqual([1, 2, 99], self.item_ids('dofus3'))
        self.assertEqual('3.6.12.16', updater.read_metadata()['FASHIONISTA_VERSION'])
        for failure in failures:
            self.assertIn(failure, recap)
        self.assertIn(str(next(updater.REPORTS.glob('2*')) / 'django.log'), recap)
        self.assertIn('To undo this update: `py update_all.py --restore "%s"`\n' % report['directory'], recap)
        self.assertNotIn('Next steps', recap)
        self.assertIn('Full Django suite: 2 failing tests (ItemDatabaseIntegrityTests.test_icons, '
                      'TheReviewOfTheModeTests.test_shiny)', output)

    def test_a_generation_failure_restores_only_the_version_it_names(self):
        rows, by_key = self.versions_run(['dofus3', 'beta'])
        checks = []
        def run(command, log, **kwargs):
            if '--worker' in command:
                self.fake_import(command)
            else:
                checks.append(log.stem)
            text = 'ok'
            if log.stem == 'generation':
                text = ("FAIL: test_each_dofus_version_can_generate_and_render_a_build (chardata.tests_update_generation."
                        "UpdateGenerationTests.test_each_dofus_version_can_generate_and_render_a_build) (version='dofus3')")
            log.write_text(text, encoding='utf-8')
            return {'exit_code': int(log.stem == 'generation'), 'log': str(log), 'seconds': .1}
        code, report, recap, output = self.execute(rows, ['dofus3', 'beta'], {'dofus3': False, 'beta': False},
                                                   run, by_key)
        self.assertEqual(1, code)
        self.assertEqual(['generation', 'generation-after-restore', 'weapons', 'django'], checks)
        self.assertEqual(['FAILED, RESTORED', 'IMPORTED'], [row['status'] for row in report['versions']])
        self.assertEqual([1, 2], self.item_ids('dofus3'))
        self.assertEqual([1, 2, 99], self.item_ids('beta'))
        self.assertEqual('OLD = True\n', (audit.DATA / 'dofus_constants_dofus3.py').read_text(encoding='utf-8'))
        self.assertEqual('NEW = True\n', (audit.DATA / 'dofus_constants_beta.py').read_text(encoding='utf-8'))
        metadata = updater.read_metadata()
        self.assertEqual(('3.6.11.15', '3.7.1.1'), (metadata['FASHIONISTA_VERSION'], metadata['FASHIONISTA_BETA_VERSION']))
        self.assertIn('LOCAL_EDIT = True', (self.root / 'fashionista_version.py').read_text(encoding='utf-8'))
        self.assertEqual(['beta'], list(updater.read_json(updater.REPORTS / 'state.json')))
        self.assertEqual(['fashionsite/chardata/dynamic_translations.py'], report['versions'][0]['kept_shared'])
        self.assertIn('Restored versions: Dofus 3', recap)
        self.assertIn('New check after the restore: OK', recap)
        self.assertIn('the site can no longer generate a build', recap)
        self.assertNotIn('generate a set', recap)
        self.assertEqual([], updater.checks_to_review(report))

    def test_two_versions_that_cannot_build_are_restored_last_first(self):
        rows, by_key = self.versions_run(['dofus3', 'beta'])
        translations = self.root / 'fashionsite/chardata/dynamic_translations.py'
        start = translations.read_text(encoding='utf-8') if translations.exists() else None
        def run(command, log, **kwargs):
            if '--worker' in command:
                self.fake_import(command)
            text = 'ok'
            if log.stem == 'generation':
                text = '\n'.join(
                    "FAIL: test_each_dofus_version_can_generate_and_render_a_build (chardata.tests_update_generation."
                    "UpdateGenerationTests.test_each_dofus_version_can_generate_and_render_a_build) (version='%s')"
                    % key for key in ('dofus3', 'beta'))
            log.write_text(text, encoding='utf-8')
            return {'exit_code': int(log.stem == 'generation'), 'log': str(log), 'seconds': .1}
        code, report, recap, output = self.execute(rows, ['dofus3', 'beta'], {'dofus3': False, 'beta': False},
                                                   run, by_key)
        self.assertEqual(['FAILED, RESTORED', 'FAILED, RESTORED'], [row['status'] for row in report['versions']])
        self.assertEqual([[], []], [row.get('kept_shared', []) for row in report['versions']])
        now = translations.read_text(encoding='utf-8') if translations.exists() else None
        self.assertEqual(start, now)
        self.assertIn('Build generation', output)

    def test_ctrl_c_restores_the_version_in_progress_and_stops(self):
        rows, by_key = self.versions_run(['dofus3', 'beta'])
        started = []
        def run(command, log, **kwargs):
            started.append(self.fake_import(command))
            raise KeyboardInterrupt
        code, report, recap, output = self.execute(rows, ['dofus3', 'beta'], {'dofus3': False, 'beta': False},
                                                   run, by_key)
        self.assertEqual(130, code)
        self.assertEqual(['dofus3'], started)
        self.assertEqual([1, 2], self.item_ids('dofus3'))
        self.assertEqual('INTERRUPTED', report['status'])
        self.assertEqual('FAILED, RESTORED', report['versions'][0]['status'])
        self.assertFalse((self.root / '.update-data.lock').exists())

    def test_a_failed_version_gets_its_images_back_and_loses_its_new_downloads(self):
        rows, by_key = self.versions_run(['dofus3'])
        lost = self.image('chardata/items/60x60/Old-60-60.png')
        updated = self.image('chardata/items/60x60/Kept-60-60.png')
        before = {'images': {'paths': {'item:1': 'chardata/items/60x60/Old-60-60.png'}, 'problems': {}}}
        def run(command, log, **kwargs):
            self.fake_import(command)
            lost.unlink()
            self.image('chardata/items/60x60/Kept-60-60.png', 'blue')
            os.utime(updated, ns=(time.time_ns() + 10 ** 9,) * 2)
            self.image('chardata/items/60x60/New-60-60.png', 'green')
            return {'exit_code': 1, 'log': str(log), 'error': 'download failed'}
        code, report, recap, output = self.execute(rows, ['dofus3'], {'dofus3': True}, run, by_key, before)
        self.assertEqual(1, code)
        self.assertEqual('FAILED, RESTORED', report['versions'][0]['status'])
        self.assertTrue(lost.is_file())
        self.assertIsNone(audit.image_problem(lost))
        self.assertFalse((audit.STATIC / 'chardata/items/60x60/New-60-60.png').exists())
        from PIL import Image
        with Image.open(updated) as image:
            self.assertEqual((255, 0, 0), image.getpixel((0, 0)))
        self.assertEqual(['fashionsite/chardata/static/chardata/items/60x60/Old-60-60.png'],
                         report['versions'][0]['images_restored'])
        self.assertEqual([], updater.read_json(next(updater.REPORTS.glob('2*')) / 'images-changed.json'))

    def pipeline_steps(self, steps):
        scraper = self.root / 'itemscraper'
        def worker(command, log):
            module = SimpleNamespace(__file__='pipeline.py')
            def main():
                for label, cwd, arguments in steps[updater.read_json(Path(command[-1]))['key']]:
                    module.run_step(label, ['python'] + arguments, scraper if cwd else None)
            module.main = main
            with mock.patch.object(updater.importlib, 'import_module', return_value=module), \
                    mock.patch.object(updater.sys, 'argv', []):
                try:
                    updater.worker(Path(command[-1]))
                except RuntimeError as exc:
                    return {'exit_code': 1, 'log': str(log), 'error': str(exc)}
            return {'exit_code': 0, 'log': str(log)}
        return worker

    def scraper_file(self, name, text):
        path = self.root / 'itemscraper' / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
        return path

    def test_a_failed_version_leaves_the_files_its_steps_wrote_as_they_were(self):
        rows, by_key = self.versions_run(['dofus3', 'beta'])
        shared = self.image('chardata/items/60x60/Shared-60-60.png')
        kept = self.image('chardata/items/60x60/Kept-60-60.png')
        files = {name: self.scraper_file(name, 'before ' + name) for name in (
            'transformed_spells.json', 'transformed_spells_beta.json', 'transformed_drops_beta.json',
            'beta/cache.json', 'extracted/a.json', 'surprise.json', 'raw/3.7.1.0/items.json')}
        updater.write_json(updater.REPORTS / updater.WRITTEN, {'beta': ['itemscraper/beta/cache.json']})
        writes = {
            'dofus3-spells': {'transformed_spells.json': 'dofus3 spells'},
            'dofus3-images': {'image': ('Shared', 'blue')},
            'beta-download': {'raw/3.7.1.1/en.json': 'new release',
                              'raw/3.7.1.0/items.json': 'redone raw/3.7.1.0/items.json'},
            'beta-spells': {'transformed_spells_beta.json': 'beta spells, longer'},
            'beta-drops': {'transformed_drops_beta.json': 'beta drops, longer', 'beta/cache.json': 'beta cache, longer',
                           'surprise.json': 'beta surprise, longer'},
            'beta-extract': {'extracted/a.json': 'beta extract, longer', 'extracted/new/b.json': 'created'},
            'beta-images': {'image': ('Shared', 'green'), 'new': ('New', 'green'), 'kept': ('Kept', 'yellow')},
        }
        steps = {
            'dofus3': [('spells/transform', None,
                        ['step:dofus3-spells', '--output', 'itemscraper/transformed_spells.json']),
                       ('item-images', 'itemscraper', ['step:dofus3-images'])],
            'beta': [('data/download', None, ['step:beta-download', '--tag', '3.7.1.1']),
                     ('spells/transform', None,
                      ['step:beta-spells', '--output', 'itemscraper/transformed_spells_beta.json']),
                     ('drops/transform', 'itemscraper', ['step:beta-drops', '--output=transformed_drops_beta.json']),
                     ('data/extract', None, ['step:beta-extract', '--dest', str(self.root / 'itemscraper/extracted')]),
                     ('item-images', 'itemscraper', ['step:beta-images']),
                     ('spells/states', None, ['step:fail'])],
        }
        worker = self.pipeline_steps(steps)
        clock = iter(range(time.time_ns() + 10 ** 9, time.time_ns() + 10 ** 11, 10 ** 9))
        def run(command, log, *args, **kwargs):
            log.write_text('ok', encoding='utf-8')
            if '--worker' in command:
                return worker(command, log)
            step = command[1].partition(':')[2] if command[1].startswith('step:') else None
            if step == 'fail':
                return {'exit_code': 1, 'log': str(log), 'error': 'no state name found'}
            for name, value in writes.get(step, {}).items():
                if isinstance(value, tuple):
                    path = self.image('chardata/items/60x60/%s-60-60.png' % value[0], value[1])
                else:
                    path = self.scraper_file(name, value)
                stamp = next(clock)
                os.utime(path, ns=(stamp, stamp))
            return {'exit_code': 0, 'log': str(log), 'seconds': .1}
        code, report, recap, output = self.execute(rows, ['dofus3', 'beta'], {'dofus3': True, 'beta': True},
                                                   run, by_key)
        self.assertEqual(['IMPORTED', 'FAILED, RESTORED'], [row['status'] for row in report['versions']])
        for name in ('transformed_spells_beta.json', 'transformed_drops_beta.json', 'beta/cache.json',
                     'extracted/a.json'):
            self.assertEqual('before ' + name, files[name].read_text(encoding='utf-8'), name)
        self.assertEqual('dofus3 spells', files['transformed_spells.json'].read_text(encoding='utf-8'))
        self.assertFalse((self.root / 'itemscraper/raw/3.7.1.1').exists())
        self.assertFalse((self.root / 'itemscraper/extracted/new').exists())
        self.assertFalse((audit.STATIC / 'chardata/items/60x60/New-60-60.png').exists())
        from PIL import Image
        for image, colour in ((shared, (0, 0, 255)), (kept, (255, 0, 0))):
            with Image.open(image) as opened:
                self.assertEqual(colour, opened.getpixel((0, 0)), image.name)
        self.assertEqual('beta surprise, longer', files['surprise.json'].read_text(encoding='utf-8'))
        self.assertEqual('redone raw/3.7.1.0/items.json', files['raw/3.7.1.0/items.json'].read_text(encoding='utf-8'))
        self.assertEqual(['itemscraper/surprise.json'], report['versions'][1]['written_without_copy'])
        self.assertIn('Written without a backup copy, left as they are (copied from the next run on): 1 '
                      '(itemscraper/surprise.json)', recap)
        self.assertIn('itemscraper/surprise.json', updater.read_json(updater.REPORTS / updater.WRITTEN)['beta'])
        self.assertEqual(['itemscraper/transformed_spells.json'],
                         updater.read_json(updater.REPORTS / updater.WRITTEN)['dofus3'])

    def test_a_locked_database_is_refused_before_any_import(self):
        rows, by_key = self.versions_run(['dofus3'])
        holder = sqlite3.connect(audit.database_path('dofus3'))
        self.addCleanup(holder.close)
        holder.execute('BEGIN EXCLUSIVE')
        run = mock.Mock()
        code, report, recap, output = self.execute(rows, ['dofus3'], {'dofus3': False}, run, by_key)
        self.assertEqual(1, code)
        run.assert_not_called()
        self.assertEqual([], report['versions'])
        self.assertIn('Database open in another program', output)
        self.assertIn(str(audit.database_path('dofus3')), recap)

    def test_an_idle_connection_counts_as_a_busy_database_on_windows(self):
        if os.name != 'nt':
            self.skipTest('Windows file sharing')
        path = self.database('dofus3', 1)
        self.assertFalse(updater.database_in_use(path))
        idle = sqlite3.connect(path)
        idle.execute('SELECT * FROM items').fetchall()
        self.assertTrue(updater.database_in_use(path))
        idle.close()
        self.assertFalse(updater.database_in_use(path))

    def test_restore_goes_past_a_locked_file_and_reports_it(self):
        names = ['fashionsite/chardata/spell_reference/touch.json', 'fashionsite/chardata/spell_states/touch.json',
                 'fashionista_version.py']
        for name in names:
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text('old ' + name, encoding='utf-8')
        saved = self.root / 'backup'
        manifest = audit.backup_runtime(['touch'], False, saved)
        for name in names:
            (self.root / name).write_text('new', encoding='utf-8')
        attempts = []
        replace = audit.replace_file
        pause = time.sleep
        def locked(source, destination, **kwargs):
            destination = Path(destination)
            attempts.append(destination)
            if destination.parent.name == 'spell_reference' or (
                    destination.parent.name == 'spell_states' and attempts.count(destination) < 3):
                raise PermissionError('locked')
            replace(source, destination, **kwargs)
        with mock.patch.object(audit, 'replace_file', side_effect=locked), \
                mock.patch.object(audit.time, 'sleep', side_effect=lambda seconds: pause(.05)):
            unrestored = audit.restore_runtime(manifest, saved, wait=1)
        self.assertEqual(['fashionsite/chardata/spell_reference/touch.json'], unrestored)
        self.assertEqual('new', (self.root / names[0]).read_text(encoding='utf-8'))
        for name in names[1:]:
            self.assertEqual('old ' + name, (self.root / name).read_text(encoding='utf-8'))
        self.assertEqual([], list(self.root.rglob('*.restore-tmp')))

    def test_the_restore_command_finishes_a_partial_restore(self):
        (self.root / 'fashionista_version.py').write_text(self.VERSION_FILE, encoding='utf-8')
        directory = updater.REPORTS / 'run'
        self.database('dofus3', 1, 2)
        self.database('beta', 1, 2)
        image = self.image('chardata/spells/Pression.png')
        updater.write_json(updater.REPORTS / 'state.json', {'dofus3': {'source': 'old'}})
        updater.write_json(directory / 'state-before.json', {'dofus3': {'source': 'old'}})
        audit.backup_runtime([], True, directory / 'images', shared=False)
        audit.backup_runtime(['dofus3'], False, directory / 'dofus3')
        with audit.writable(audit.database_path('dofus3')) as connection:
            connection.execute('INSERT INTO items VALUES (99)')
        (self.root / 'fashionista_version.py').write_text('FASHIONISTA_VERSION = "3.6.12.16"\n', encoding='utf-8')
        audit.backup_runtime(['beta'], False, directory / 'beta')
        with audit.writable(audit.database_path('beta')) as connection:
            connection.execute('INSERT INTO items VALUES (99)')
        self.image('chardata/spells/Pression.png', 'blue')
        self.image('chardata/spells/Added.png')
        updater.write_json(updater.REPORTS / 'state.json', {'dofus3': {'source': 'new', 'report': str(directory)},
                                                            'beta': {'source': 'new', 'report': str(directory)}})
        with mock.patch.object(audit, 'replace_file', side_effect=PermissionError('locked')):
            partial = audit.restore_runtime(updater.read_json(directory / 'beta/manifest.json'), directory / 'beta',
                                            wait=0)
        self.assertIn('fashionistapulp/fashionistapulp/items_beta.db', partial)
        with contextlib.redirect_stdout(io.StringIO()) as output:
            code = updater.main(['--restore', str(directory), '--running-file', str(self.root / 'RUNNING.md')])
        self.assertEqual(0, code, output.getvalue())
        self.assertEqual([1, 2], self.item_ids('dofus3'))
        self.assertEqual([1, 2], self.item_ids('beta'))
        self.assertEqual(self.VERSION_FILE, (self.root / 'fashionista_version.py').read_text(encoding='utf-8'))
        from PIL import Image
        with Image.open(image) as restored:
            self.assertEqual((255, 0, 0), restored.getpixel((0, 0)))
        self.assertFalse((audit.STATIC / 'chardata/spells/Added.png').exists())
        self.assertEqual({'dofus3': {'source': 'old'}}, updater.read_json(updater.REPORTS / 'state.json'))
        self.assertFalse((self.root / '.update-data.lock').exists())

    def test_a_moving_source_stops_before_any_pipeline_command(self):
        settings = self.root / 'fashionsite/fashionsite/settings_test.py'
        settings.parent.mkdir(parents=True)
        settings.write_text('', encoding='utf-8')
        row = {'key': 'dofus3', 'current': 'old', 'available': 'new', 'source': {'version': 'new'}}
        args = SimpleNamespace(running_file=self.root / 'RUNNING.md', step_timeout=60)
        with mock.patch.object(updater, 'check_configuration'), \
                mock.patch.object(updater, 'probe', return_value={'source': {'version': 'newer'}}), \
                mock.patch.object(updater, 'run_command') as run, mock.patch.object(audit, 'snapshot', return_value={}), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(1, updater.execute([row], ['dofus3'], {'dofus3': False}, args))
        run.assert_not_called()

    def test_a_dofusdb_command_is_refused_and_the_monster_artwork_is_kept(self):
        module = SimpleNamespace(__file__='legacy.py')
        def main():
            module.run_step('monster-images', ['python', 'download_monster_images.py'])
            module.run_step('mount-looks', ['python', 'store_dofusdb_mount_looks.py'])
        module.main = main
        job = self.root / 'job.json'
        updater.write_json(job, {'key': 'dofus3', 'images': True, 'available': '3.6.10.0', 'timeout': 60})
        with mock.patch.object(updater.importlib, 'import_module', return_value=module), \
                mock.patch.object(updater, 'run_command') as run, \
                mock.patch.object(updater.sys, 'argv', []), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, 'DofusDB step not allowed: mount-looks'):
                updater.worker(job)
        run.assert_not_called()
        steps = updater.read_json(self.root / 'dofus3-steps.json')
        self.assertEqual(1, len(steps))
        self.assertTrue(steps[0]['warning'] and steps[0]['kept'])

    def test_monster_grades_are_stored_from_the_dump_on_dofus3_and_beta(self):
        for key in ('dofus3', 'beta'):
            with self.subTest(key=key):
                command = ['python', 'store_monster_grades.py', '--game-version', key, '--tag', '3.7.2.2']
                module = SimpleNamespace(__file__='legacy.py')
                def main():
                    module.run_step('monster-grades', command)
                module.main = main
                commands = []
                def run(command, log, *args, **kwargs):
                    commands.append(command)
                    log.write_text('ok\n', encoding='utf-8')
                    return {'exit_code': 0, 'log': str(log), 'seconds': .1}
                job = self.root / key / 'job.json'
                job.parent.mkdir()
                updater.write_json(job, {'key': key, 'images': False, 'available': '3.7.2.2', 'timeout': 60})
                with mock.patch.object(updater.importlib, 'import_module', return_value=module), \
                        mock.patch.object(updater, 'run_command', side_effect=run), \
                        mock.patch.object(updater.sys, 'argv', []), contextlib.redirect_stdout(io.StringIO()):
                    updater.worker(job)
                self.assertEqual([command], commands)

    def test_monster_subareas_are_stored_from_the_dump_on_dofus3_and_beta(self):
        for key in ('dofus3', 'beta'):
            with self.subTest(key=key):
                command = ['python', 'store_monster_subareas.py', '--game-version', key, '--tag', '3.7.2.2']
                module = SimpleNamespace(__file__='legacy.py')
                def main():
                    module.run_step('monster-subareas', command)
                module.main = main
                commands = []
                def run(command, log, *args, **kwargs):
                    commands.append(command)
                    log.write_text('ok\n', encoding='utf-8')
                    return {'exit_code': 0, 'log': str(log), 'seconds': .1}
                job = self.root / key / 'job.json'
                job.parent.mkdir()
                updater.write_json(job, {'key': key, 'images': False, 'available': '3.7.2.2', 'timeout': 60})
                with mock.patch.object(updater.importlib, 'import_module', return_value=module), \
                        mock.patch.object(updater, 'run_command', side_effect=run), \
                        mock.patch.object(updater.sys, 'argv', []), contextlib.redirect_stdout(io.StringIO()):
                    updater.worker(job)
                self.assertEqual([command], commands)

    def test_mount_looks_are_stored_from_the_dump_on_dofus3_and_beta(self):
        for key in ('dofus3', 'beta'):
            with self.subTest(key=key):
                command = ['python', 'store_mount_looks.py', '--game-version', key, '--tag', '3.7.2.2']
                module = SimpleNamespace(__file__='legacy.py')
                def main():
                    module.run_step('mount-looks', command)
                module.main = main
                commands = []
                def run(command, log, *args, **kwargs):
                    commands.append(command)
                    log.write_text('ok\n', encoding='utf-8')
                    return {'exit_code': 0, 'log': str(log), 'seconds': .1}
                job = self.root / key / 'job.json'
                job.parent.mkdir()
                updater.write_json(job, {'key': key, 'images': False, 'available': '3.7.2.2', 'timeout': 60})
                with mock.patch.object(updater.importlib, 'import_module', return_value=module), \
                        mock.patch.object(updater, 'run_command', side_effect=run), \
                        mock.patch.object(updater.sys, 'argv', []), contextlib.redirect_stdout(io.StringIO()):
                    updater.worker(job)
                self.assertEqual([command], commands)
                steps = updater.read_json(self.root / key / ('%s-steps.json' % key))
                self.assertEqual(1, len(steps))
                self.assertFalse(steps[0].get('kept'))

    def test_both_pipelines_store_monster_subareas_from_the_dump_of_their_own_tag(self):
        import update_data
        import update_data_beta
        for module, setter, key in ((update_data, 'set_version', 'dofus3'), (update_data_beta, 'set_beta_version', 'beta')):
            with self.subTest(pipeline=module.__name__):
                commands = {}
                def run_step(label, command, cwd=None):
                    commands[label] = [str(part) for part in command]
                    return True, []
                with mock.patch.object(module, 'run_step', side_effect=run_step), \
                        mock.patch.object(module, setter, side_effect=lambda version: version), \
                        mock.patch.object(module.sys, 'argv', ['pipeline', '--version', '3.7.4.4', '--community-sources', '--skip-images']), \
                        contextlib.redirect_stdout(io.StringIO()):
                    module.main()
                download = commands['spells/download']
                filters = [download[index + 1] for index, part in enumerate(download) if part == '--filter']
                self.assertIn('subareas.json', filters)
                self.assertEqual(['store_monster_subareas.py', '--game-version', key, '--tag', '3.7.4.4'],
                                 [Path(commands['monster-subareas'][1]).name] + commands['monster-subareas'][2:])
                source = (Path(module.__file__)).read_text(encoding='utf-8')
                self.assertNotIn('dofusdb_monster_subareas', source)

    def test_both_pipelines_store_mount_looks_from_the_dump_of_their_own_tag(self):
        import update_data
        import update_data_beta
        for module, setter, key in ((update_data, 'set_version', 'dofus3'), (update_data_beta, 'set_beta_version', 'beta')):
            with self.subTest(pipeline=module.__name__):
                commands = {}
                order = []
                def run_step(label, command, cwd=None):
                    commands[label] = [str(part) for part in command]
                    order.append(label)
                    return True, []
                with mock.patch.object(module, 'run_step', side_effect=run_step), \
                        mock.patch.object(module, setter, side_effect=lambda version: version), \
                        mock.patch.object(module.sys, 'argv', ['pipeline', '--version', '3.7.4.4', '--community-sources', '--skip-images']), \
                        contextlib.redirect_stdout(io.StringIO()):
                    module.main()
                download = commands['data/download']
                filters = [download[index + 1] for index, part in enumerate(download) if part == '--filter']
                self.assertIn('mounts.json', filters)
                self.assertLess(order.index('data/download'), order.index('mount-looks'))
                self.assertEqual(['store_mount_looks.py', '--game-version', key, '--tag', '3.7.4.4'],
                                 [Path(commands['mount-looks'][1]).name] + commands['mount-looks'][2:])
                source = (Path(module.__file__)).read_text(encoding='utf-8')
                self.assertNotIn('dofusdb_mount_looks', source)

    def test_both_pipelines_store_monster_grades_from_their_own_tag(self):
        repo = Path(__file__).resolve().parents[2]
        for pipeline in ('update_data.py', 'update_data_beta.py'):
            with self.subTest(pipeline=pipeline):
                source = (repo / pipeline).read_text(encoding='utf-8')
                self.assertNotIn('dofusdb_monster_grades', source)
                step = re.search(r'step\("monster-grades", \[(.*?)\]', source, re.S)
                self.assertTrue(step, 'no monster-grades step in %s' % pipeline)
                self.assertIn('"store_monster_grades.py"', step.group(1))
                self.assertIn('"--tag", version', step.group(1))

    def test_pipeline_failure_names_the_step_and_cause_in_the_console(self):
        settings = self.root / 'fashionsite/fashionsite/settings_test.py'
        settings.parent.mkdir(parents=True)
        settings.write_text('', encoding='utf-8')
        row = {'key': 'dofus3', 'current': '3.6.11.15', 'available': '3.6.12.16', 'source': {}}
        args = SimpleNamespace(running_file=self.root / 'RUNNING.md', step_timeout=60)
        error = "ModuleNotFoundError: No module named 'fashionistapulp.fashionistapulp'"
        def run(command, log, **kwargs):
            updater.write_json(log.parent / 'dofus3-steps.json', [
                {'step': 'items/dump', 'exit_code': 1, 'log': 'dump.log', 'error': error}])
            return {'exit_code': 1, 'log': str(log)}
        output = io.StringIO()
        with contextlib.redirect_stdout(output), mock.patch.object(updater, 'check_configuration'), \
                mock.patch.object(updater, 'probe', return_value=row), \
                mock.patch.object(updater, 'run_command', side_effect=run), \
                mock.patch.object(audit, 'snapshot', return_value={}), \
                mock.patch.object(audit, 'compare', return_value={'errors': [], 'warnings': []}):
            self.assertEqual(1, updater.execute([row], ['dofus3'], {'dofus3': False}, args))
        self.assertIn('Dofus 3: FAILED, RESTORED\n  Cause: Creating the SQL dump: ' + error, output.getvalue())

    def restore(self, *arguments):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = updater.main(['--restore', *map(str, arguments), '--running-file', str(self.root / 'RUNNING.md')])
        return code, output.getvalue()

    def succeed(self, command, log, **kwargs):
        log.write_text('ok', encoding='utf-8')
        if '--worker' in command:
            self.fake_import(command)
        return {'exit_code': 0, 'log': str(log), 'seconds': .1}

    def test_restoring_a_database_also_removes_its_journal_files(self):
        database = self.database('dofus3', 1, 2)
        saved = self.root / 'backup'
        manifest = audit.backup_runtime(['dofus3'], False, saved)
        with audit.writable(database) as connection:
            connection.execute('INSERT INTO items VALUES (99)')
        sidecars = [database.with_name(database.name + suffix) for suffix in ('-journal', '-wal', '-shm')]
        for sidecar in sidecars:
            sidecar.write_bytes(b'hot')
        self.assertEqual([], audit.restore_runtime(manifest, saved, wait=0))
        self.assertEqual([], [path for path in sidecars if path.exists()])
        self.assertEqual([1, 2], self.item_ids('dofus3'))

    def test_a_locked_journal_leaves_its_database_unrestored(self):
        database = self.database('dofus3', 1, 2)
        saved = self.root / 'backup'
        manifest = audit.backup_runtime(['dofus3'], False, saved)
        with audit.writable(database) as connection:
            connection.execute('INSERT INTO items VALUES (99)')
        journal = database.with_name(database.name + '-journal')
        journal.write_bytes(b'hot')
        replace = os.replace
        def locked(source, destination):
            if Path(source) == journal:
                raise PermissionError('locked')
            return replace(source, destination)
        with mock.patch.object(audit.os, 'replace', locked):
            unrestored = audit.restore_runtime(manifest, saved, wait=0)
        self.assertEqual(['fashionistapulp/fashionistapulp/items.db'], unrestored)
        self.assertEqual(b'hot', journal.read_bytes())
        journal.unlink()
        self.assertEqual([1, 2, 99], self.item_ids('dofus3'))

    def test_a_database_that_cannot_be_replaced_keeps_its_journal(self):
        database = self.database('dofus3', 1, 2)
        saved = self.root / 'backup'
        manifest = audit.backup_runtime(['dofus3'], False, saved)
        with audit.writable(database) as connection:
            connection.execute('INSERT INTO items VALUES (99)')
        journal = database.with_name(database.name + '-journal')
        journal.write_bytes(b'hot')
        with mock.patch.object(audit, 'replace_file', side_effect=PermissionError('locked')):
            unrestored = audit.restore_runtime(manifest, saved, wait=0)
        self.assertEqual(['fashionistapulp/fashionistapulp/items.db'], unrestored)
        self.assertEqual(b'hot', journal.read_bytes())
        self.assertEqual([], list(database.parent.glob('*.restore-aside')))

    def test_the_lock_names_the_run_and_a_marker_covers_each_import(self):
        rows, by_key = self.versions_run(['dofus3'])
        seen = []
        def run(command, log, **kwargs):
            if '--worker' in command:
                seen.append(((self.root / '.update-data.lock').read_text(encoding='utf-8'),
                             updater.importing_path(log.parent, 'dofus3').exists()))
            return self.succeed(command, log)
        code, report, recap, output = self.execute(rows, ['dofus3'], {'dofus3': False}, run, by_key)
        self.assertEqual(0, code)
        self.assertTrue(seen[0][0].endswith(' run=%s' % report['directory']))
        self.assertTrue(seen[0][1])
        self.assertFalse(updater.importing_path(Path(report['directory']), 'dofus3').exists())

    def test_an_import_cut_short_blocks_the_next_launch_until_its_version_is_restored(self):
        rows, by_key = self.versions_run(['dofus3'])
        crashed = updater.REPORTS / 'crashed-run'
        audit.backup_runtime(['dofus3'], False, crashed / 'dofus3')
        updater.write_json(crashed / 'state-before.json', {})
        with audit.writable(audit.database_path('dofus3')) as connection:
            connection.execute('INSERT INTO items VALUES (99)')
        updater.importing_path(crashed, 'dofus3').write_text('update_all pid=999999\n', encoding='utf-8')
        (self.root / '.update-data.lock').write_text(
            'update_all pid=999999 2026-09-24T03:00:00+02:00 run=%s' % crashed, encoding='utf-8')
        own = [{'pid': os.getpid(), 'parent': 0, 'name': 'python', 'command': 'tests'}]
        run = mock.Mock()
        with mock.patch.object(updater, 'process_snapshot', return_value=own):
            code, report, recap, output = self.execute(rows, ['dofus3'], {'dofus3': False}, run, by_key)
        command = 'py update_all.py --restore "%s" --versions dofus3' % crashed
        self.assertEqual(1, code)
        run.assert_not_called()
        self.assertIn(command, recap)
        self.assertIn(command, output)
        self.assertIn('backups kept: ' + str(crashed), output)
        self.assertEqual([1, 2, 99], self.item_ids('dofus3'))
        code, output = self.restore(crashed, '--versions', 'dofus3')
        self.assertEqual(0, code, output)
        self.assertEqual([1, 2], self.item_ids('dofus3'))
        self.assertEqual({}, updater.pending_imports())

    def imported_pair(self):
        rows, by_key = self.versions_run(['dofus3', 'beta'])
        code, report, recap, output = self.execute(rows, ['dofus3', 'beta'], {'dofus3': False, 'beta': False},
                                                   self.succeed, by_key)
        self.assertEqual(0, code, output)
        return Path(report['directory'])

    def test_a_scoped_restore_of_the_last_version_leaves_the_earlier_one(self):
        directory = self.imported_pair()
        code, output = self.restore(directory, '--versions', 'beta')
        self.assertEqual(0, code, output)
        self.assertEqual([1, 2, 99], self.item_ids('dofus3'))
        self.assertEqual([1, 2], self.item_ids('beta'))
        metadata = updater.read_metadata()
        self.assertEqual(('3.6.12.16', '3.7.0.0'), (metadata['FASHIONISTA_VERSION'], metadata['FASHIONISTA_BETA_VERSION']))
        self.assertEqual(['dofus3'], list(updater.read_json(updater.REPORTS / 'state.json')))
        self.assertEqual('NEW = True\n', (audit.DATA / 'dofus_constants_dofus3.py').read_text(encoding='utf-8'))
        self.assertEqual('OLD = True\n', (audit.DATA / 'dofus_constants_beta.py').read_text(encoding='utf-8'))

    def test_a_scoped_restore_of_an_earlier_version_keeps_what_a_later_one_wrote(self):
        directory = self.imported_pair()
        code, output = self.restore(directory, '--versions', 'dofus3')
        self.assertEqual(0, code, output)
        self.assertEqual([1, 2], self.item_ids('dofus3'))
        self.assertEqual([1, 2, 99], self.item_ids('beta'))
        metadata = updater.read_metadata()
        self.assertEqual(('3.6.11.15', '3.7.1.1'), (metadata['FASHIONISTA_VERSION'], metadata['FASHIONISTA_BETA_VERSION']))
        self.assertIn('LOCAL_EDIT = True', (self.root / 'fashionista_version.py').read_text(encoding='utf-8'))
        self.assertEqual('OLD = True\n', (audit.DATA / 'dofus_constants_dofus3.py').read_text(encoding='utf-8'))
        self.assertEqual(['beta'], list(updater.read_json(updater.REPORTS / 'state.json')))
        self.assertIn('Files kept, also changed by a newer version: '
                      'fashionsite/chardata/dynamic_translations.py', output)

    def test_an_incomplete_restore_stops_the_run_and_names_only_its_version(self):
        rows, by_key = self.versions_run(['dofus3', 'beta', 'dofus2'])
        def run(command, log, **kwargs):
            result = self.succeed(command, log)
            if '--worker' in command and updater.read_json(Path(command[-1]))['key'] == 'beta':
                return dict(result, exit_code=1, error='download failed')
            return result
        original = audit.restore_runtime
        def restore(manifest, source, **kwargs):
            locked = ['fashionistapulp/fashionistapulp/items_beta.db'] if source.name == 'beta' else []
            return original(manifest, source, **kwargs) + locked
        with mock.patch.object(audit, 'restore_runtime', side_effect=restore):
            code, report, recap, output = self.execute(rows, ['dofus3', 'beta', 'dofus2'],
                                                       dict.fromkeys(by_key, False), run, by_key)
        self.assertEqual(1, code)
        self.assertEqual(['IMPORTED', 'RESTORE INCOMPLETE', 'NOT STARTED'],
                         [row['status'] for row in report['versions']])
        self.assertIn('the restore of Dofus 3 Beta is incomplete', report['versions'][2]['cause'])
        self.assertEqual([1, 2], self.item_ids('dofus2'))
        self.assertEqual([], report['checks'])
        self.assertIn('Tests not run: a restore is incomplete', recap)
        command = 'py update_all.py --restore "%s" --versions beta`' % report['directory']
        self.assertIn(command, recap)
        self.assertIn(command[:-1] + '\n', output)
        self.assertIn('To undo this update: `py update_all.py --restore "%s"`' % report['directory'], recap)
        directory = Path(report['directory'])
        self.assertEqual(['beta.importing'], sorted(path.name for path in directory.glob('*.importing')))

    def test_an_interrupted_restore_still_gives_the_command_to_finish_it(self):
        rows, by_key = self.versions_run(['dofus3'])
        def run(command, log, **kwargs):
            self.fake_import(command)
            raise KeyboardInterrupt
        with mock.patch.object(audit, 'restore_runtime', side_effect=KeyboardInterrupt):
            code, report, recap, output = self.execute(rows, ['dofus3'], {'dofus3': False}, run, by_key)
        self.assertEqual(130, code)
        self.assertEqual('RESTORE INCOMPLETE', report['versions'][0]['status'])
        self.assertEqual([], report['versions'][0]['unrestored'])
        command = 'py update_all.py --restore "%s" --versions dofus3' % report['directory']
        self.assertIn(command, recap)
        self.assertIn(command, output)

    def test_generation_runs_again_after_a_restore_and_what_still_fails_is_to_review(self):
        rows, by_key = self.versions_run(['dofus3', 'beta'])
        failures = {'generation': 'dofus3', 'generation-after-restore': 'beta'}
        def run(command, log, **kwargs):
            result = self.succeed(command, log)
            if log.stem in failures:
                log.write_text("FAIL: test_x (chardata.tests_update_generation.UpdateGenerationTests.test_x)"
                               " (version='%s')" % failures[log.stem], encoding='utf-8')
                return dict(result, exit_code=1)
            return result
        code, report, recap, output = self.execute(rows, ['dofus3', 'beta'], {'dofus3': False, 'beta': False},
                                                   run, by_key)
        check = report['checks'][0]
        self.assertEqual(['FAILED, RESTORED', 'IMPORTED'], [row['status'] for row in report['versions']])
        self.assertEqual(['dofus3'], check['restored'])
        self.assertEqual(1, check['after_restore']['exit_code'])
        self.assertEqual([check], updater.checks_to_review(report))
        self.assertEqual('PARTLY IMPORTED, TESTS TO REVIEW', report['status'])
        self.assertIn('New check after the restore: FAILED', recap)
        self.assertIn("1 failing test (UpdateGenerationTests.test_x (version='beta'))", output)
        self.assertEqual([1, 2, 99], self.item_ids('beta'))

    def test_a_dead_launcher_pid_reused_by_another_program_does_not_keep_the_lock(self):
        marker = 'update_all pid=999999 2026-09-22T20:52:15+02:00'
        lock = self.root / '.update-data.lock'
        running = self.root / 'RUNNING.md'
        own = {'pid': os.getpid(), 'parent': 0, 'name': 'python', 'command': 'tests'}
        for process in ({'pid': 999999, 'parent': 1, 'name': 'chrome.exe', 'command': 'chrome.exe --type=renderer'},
                        {'pid': 55, 'parent': 999999, 'name': 'conhost.exe', 'command': 'conhost.exe 0x4'}):
            with self.subTest(process=process):
                lock.write_text(marker, encoding='utf-8')
                running.write_text('## En cours\n' + marker + '\n', encoding='utf-8')
                with mock.patch.object(updater, 'process_snapshot', return_value=[own, process]), \
                        contextlib.redirect_stdout(io.StringIO()):
                    with updater.exclusive(running):
                        self.assertIn('pid=%d' % os.getpid(), lock.read_text(encoding='utf-8'))
                self.assertFalse(lock.exists())

    def test_a_running_dev_server_keeps_the_lock_and_says_what_to_close(self):
        marker = 'update_all pid=999999 2026-09-22T20:52:15+02:00'
        lock = self.root / '.update-data.lock'
        lock.write_text(marker, encoding='utf-8')
        own = {'pid': os.getpid(), 'parent': 0, 'name': 'python', 'command': 'tests'}
        server = {'pid': 77, 'parent': 1, 'name': 'python.exe', 'command': 'python manage.py runserver'}
        with mock.patch.object(updater, 'process_snapshot', return_value=[own, server]):
            with self.assertRaisesRegex(RuntimeError, r'pid 77: python manage\.py runserver\)\. Close it '
                                                      r'\(the dev server included\), then run update_all\.py again'):
                with updater.exclusive(self.root / 'RUNNING.md'):
                    self.fail('lock taken')
        self.assertEqual(marker, lock.read_text(encoding='utf-8'))

    def test_restoring_a_run_older_than_the_last_import_needs_force(self):
        (self.root / 'fashionista_version.py').write_text(self.VERSION_FILE, encoding='utf-8')
        self.database('dofus3', 1, 2)
        older = updater.REPORTS / '20260923T100000000000-1'
        newer = updater.REPORTS / '20260924T100000000000-2'
        audit.backup_runtime(['dofus3'], False, older / 'dofus3')
        updater.write_json(older / 'state-before.json', {})
        newer.mkdir(parents=True)
        with audit.writable(audit.database_path('dofus3')) as connection:
            connection.execute('INSERT INTO items VALUES (99)')
        updater.write_json(updater.REPORTS / 'state.json', {'dofus3': {'source': 'new', 'report': str(newer)}})
        code, output = self.restore(older)
        self.assertEqual(1, code)
        self.assertIn('Dofus 3: a newer run imported this version: ' + str(newer), output)
        self.assertIn('--force', output)
        self.assertEqual([1, 2, 99], self.item_ids('dofus3'))
        code, output = self.restore(older, '--force')
        self.assertEqual(0, code, output)
        self.assertEqual([1, 2], self.item_ids('dofus3'))
        self.assertEqual({}, updater.read_json(updater.REPORTS / 'state.json'))

    def test_a_newer_run_that_imported_another_version_also_needs_force(self):
        (self.root / 'fashionista_version.py').write_text(self.VERSION_FILE, encoding='utf-8')
        self.database('dofus3', 1, 2)
        older = updater.REPORTS / '20260923T100000000000-1'
        newer = updater.REPORTS / '20260924T100000000000-2'
        audit.backup_runtime(['dofus3'], False, older / 'dofus3')
        updater.write_json(older / 'state-before.json', {})
        newer.mkdir(parents=True)
        with audit.writable(audit.database_path('dofus3')) as connection:
            connection.execute('INSERT INTO items VALUES (99)')
        updater.write_json(updater.REPORTS / 'state.json', {
            'dofus3': {'source': 'old', 'report': str(older)},
            'beta': {'source': 'new', 'report': str(newer)}})
        code, output = self.restore(older)
        self.assertEqual(1, code)
        self.assertIn('Dofus 3 Beta: a newer run imported this version: ' + str(newer),
                      output)
        self.assertEqual([1, 2, 99], self.item_ids('dofus3'))

    def test_restore_reports_a_missing_backup_file_and_still_restores_the_rest(self):
        (self.root / 'fashionista_version.py').write_text(self.VERSION_FILE, encoding='utf-8')
        self.database('dofus3', 1, 2)
        reference = self.root / 'fashionsite/chardata/spell_reference/dofus3.json'
        reference.parent.mkdir(parents=True)
        reference.write_text('old', encoding='utf-8')
        directory = updater.REPORTS / 'run'
        updater.write_json(directory / 'state-before.json', {})
        audit.backup_runtime(['dofus3'], False, directory / 'dofus3')
        with audit.writable(audit.database_path('dofus3')) as connection:
            connection.execute('INSERT INTO items VALUES (99)')
        reference.write_text('new', encoding='utf-8')
        updater.write_json(updater.REPORTS / 'state.json', {'dofus3': {'source': 'new', 'report': str(directory)}})
        (directory / 'dofus3/fashionsite/chardata/spell_reference/dofus3.json').unlink()
        code, output = self.restore(directory)
        self.assertEqual(1, code)
        self.assertIn('Files not restored:\n  fashionsite/chardata/spell_reference/dofus3.json', output)
        self.assertIn('--restore "%s" --versions dofus3' % directory.resolve(), output)
        self.assertEqual([1, 2], self.item_ids('dofus3'))
        self.assertEqual({}, updater.read_json(updater.REPORTS / 'state.json'))

    def test_restore_errors_are_reported_without_a_traceback(self):
        directory = updater.REPORTS / 'run'
        audit.backup_runtime(['dofus3'], False, directory / 'dofus3')
        (directory / 'dofus3/fashionista_version.py').write_text('damaged', encoding='utf-8')
        code, output = self.restore(directory)
        self.assertEqual(1, code)
        self.assertIn('Restore failed: Corrupted backup: fashionista_version.py', output)
        with updater.update_guard():
            code, output = self.restore(directory)
        self.assertEqual(1, code)
        self.assertIn('Restore failed: Another update holds the lock', output)
        code, output = self.restore(directory, '--versions', 'dofus4')
        self.assertIn('Restore failed: Unknown choice: dofus4', output)
        self.assertNotIn('Traceback', output)

    def test_ctrl_c_in_the_final_phase_still_releases_the_lock_and_writes_the_report(self):
        for target in ('record_changed_images', 'remove_running_marker'):
            with self.subTest(target=target):
                rows, by_key = self.versions_run(['dofus3'])
                (self.root / 'RUNNING.md').write_text('## En cours\n(rien)\n', encoding='utf-8')
                with mock.patch.object(updater, 'REPORTS', self.root / ('reports-' + target)), \
                        mock.patch.object(updater, target, side_effect=KeyboardInterrupt):
                    code, report, recap, output = self.execute(rows, ['dofus3'], {'dofus3': False},
                                                               self.succeed, by_key)
                self.assertEqual(130, code)
                self.assertTrue(report['status'].startswith('INTERRUPTED'))
                self.assertTrue(recap.startswith('# INTERRUPTED'))
                self.assertFalse((self.root / '.update-data.lock').exists())

    def test_a_database_left_as_it_was_is_not_replaced(self):
        database = self.database('dofus3', 1, 2)
        saved = self.root / 'backup'
        manifest = audit.backup_runtime(['dofus3'], False, saved)
        name = 'fashionistapulp/fashionistapulp/items.db'
        self.assertEqual(audit.file_digest(database), manifest['live'][name])
        with mock.patch.object(audit, 'replace_file', side_effect=PermissionError('locked')):
            self.assertEqual([], audit.restore_runtime(manifest, saved, only=[name], wait=0))

    @contextlib.contextmanager
    def fake_git(self, checkouts):
        def git(*args):
            self.assertEqual(('checkout', 'HEAD', '--'), args[:3])
            checkouts.append(args[3:])
            for name in args[3:]:
                (self.root / name).write_text('head', encoding='utf-8')
            return ''
        names = ['itemscraper/all_mounts.json', 'itemscraper/all_sets.json', 'itemscraper/beta/all_items.json']
        with mock.patch.object(audit, 'in_work_tree', return_value=True), \
                mock.patch.object(audit, 'tracked_data_files', return_value=names), \
                mock.patch.object(audit, 'modified_data_files', return_value={'itemscraper/beta/all_items.json': True}), \
                mock.patch.object(audit, 'git', side_effect=git):
            yield

    def tracked_files(self):
        scraper = self.root / 'itemscraper'
        (scraper / 'beta').mkdir(parents=True)
        files = {name: scraper / name for name in ('beta/all_items.json', 'all_sets.json', 'all_mounts.json')}
        files['beta/all_items.json'].write_text('local edit', encoding='utf-8')
        files['all_sets.json'].write_text('head', encoding='utf-8')
        files['all_mounts.json'].write_text('head', encoding='utf-8')
        return files

    def test_tracked_data_files_a_failed_version_changed_go_back(self):
        files = self.tracked_files()
        checkouts = []
        with self.fake_git(checkouts):
            backup = self.root / 'run/beta'
            audit.record_tracked(backup)
            files['beta/all_items.json'].write_text('import output', encoding='utf-8')
            files['all_sets.json'].write_text('import output', encoding='utf-8')
            self.assertEqual(([], []), audit.restore_tracked(backup))
        self.assertEqual('local edit', files['beta/all_items.json'].read_text(encoding='utf-8'))
        self.assertEqual('head', files['all_sets.json'].read_text(encoding='utf-8'))
        self.assertEqual([('itemscraper/all_sets.json',)], checkouts)
        self.assertEqual(['beta/all_items.json'], [path.relative_to(backup / 'tracked/itemscraper').as_posix()
                                                   for path in (backup / 'tracked').rglob('*.json')])

    def test_a_tracked_file_a_later_version_changed_again_is_kept(self):
        files = self.tracked_files()
        checkouts = []
        with self.fake_git(checkouts):
            backup = self.root / 'run/dofus3'
            audit.record_tracked(backup)
            files['all_sets.json'].write_text('dofus3 output', encoding='utf-8')
            audit.record_tracked_after(backup)
            files['all_sets.json'].write_text('beta output, longer', encoding='utf-8')
            self.assertEqual(([], ['itemscraper/all_sets.json']), audit.restore_tracked(backup))
        self.assertEqual('beta output, longer', files['all_sets.json'].read_text(encoding='utf-8'))
        self.assertEqual([], checkouts)

    def test_undoing_an_imported_version_keeps_the_files_a_later_version_wrote_again(self):
        first, second = self.scraper_file('a.json', 'a'), self.scraper_file('b.json', 'b')
        backup = self.root / 'run/dofus3'
        audit.record_outputs(backup, False, set(), ['itemscraper/a.json', 'itemscraper/b.json'])
        first.write_text('a by dofus3', encoding='utf-8')
        second.write_text('b by dofus3', encoding='utf-8')
        created = self.scraper_file('new/c.json', 'c by dofus3')
        self.assertEqual(['itemscraper/a.json', 'itemscraper/b.json', 'itemscraper/new/c.json'],
                         audit.record_outputs_after(backup))
        second.write_text('b by beta, longer', encoding='utf-8')
        result = audit.restore_outputs(backup)
        self.assertEqual(([], ['itemscraper/b.json'], []),
                         (result['unrestored'], result['kept'], result['without_copy']))
        self.assertEqual('a', first.read_text(encoding='utf-8'))
        self.assertEqual('b by beta, longer', second.read_text(encoding='utf-8'))
        self.assertFalse(created.parent.exists())

    def test_a_finished_restore_leaves_files_written_after_it_alone(self):
        path = self.scraper_file('a.json', 'a')
        backup = self.root / 'run/beta'
        audit.record_outputs(backup, False, set(), ['itemscraper/a.json'])
        path.write_text('a by beta', encoding='utf-8')
        self.scraper_file('n.json', 'n by beta')
        self.assertEqual([], audit.restore_outputs(backup)['unrestored'])
        self.assertEqual('a', path.read_text(encoding='utf-8'))
        self.assertFalse((self.root / 'itemscraper/n.json').exists())
        path.write_text('edited later', encoding='utf-8')
        self.scraper_file('n.json', 'written later')
        audit.restore_outputs(backup)
        self.assertEqual('edited later', path.read_text(encoding='utf-8'))
        self.assertTrue((self.root / 'itemscraper/n.json').exists())

    def outputs_run(self, writes):
        rows, by_key = self.versions_run(['dofus3', 'beta'])
        clock = iter(range(time.time_ns() + 10 ** 9, time.time_ns() + 10 ** 11, 10 ** 9))
        def run(command, log, **kwargs):
            result = self.succeed(command, log)
            if '--worker' in command:
                for name, text in writes[updater.read_json(Path(command[-1]))['key']].items():
                    path = self.scraper_file(name, text)
                    stamp = next(clock)
                    os.utime(path, ns=(stamp, stamp))
            return result
        code, report, recap, output = self.execute(rows, ['dofus3', 'beta'], {'dofus3': False, 'beta': False},
                                                   run, by_key)
        return report

    def test_undoing_a_run_puts_back_the_files_its_versions_wrote(self):
        files = {name: self.scraper_file(name, 'before ' + name) for name in ('spells.json', 'spells_beta.json')}
        updater.write_json(updater.REPORTS / updater.WRITTEN,
                           {'dofus3': ['itemscraper/spells.json'], 'beta': ['itemscraper/spells_beta.json']})
        report = self.outputs_run({'dofus3': {'spells.json': 'dofus3 spells', 'new/dofus3.json': 'created'},
                                   'beta': {'spells_beta.json': 'beta spells', 'new/beta.json': 'created'}})
        self.assertEqual(['IMPORTED', 'IMPORTED'], [row['status'] for row in report['versions']])
        code, output = self.restore(report['directory'])
        self.assertEqual(0, code, output)
        for name, path in files.items():
            self.assertEqual('before ' + name, path.read_text(encoding='utf-8'), name)
        self.assertFalse((self.root / 'itemscraper/new').exists())

    def test_a_scoped_restore_of_an_earlier_version_puts_back_only_its_own_files(self):
        files = {name: self.scraper_file(name, 'before ' + name) for name in ('spells.json', 'drops.json')}
        updater.write_json(updater.REPORTS / updater.WRITTEN,
                           {'dofus3': ['itemscraper/spells.json', 'itemscraper/drops.json']})
        report = self.outputs_run({
            'dofus3': {'spells.json': 'dofus3 spells', 'drops.json': 'dofus3 drops', 'dofus3.json': 'created'},
            'beta': {'drops.json': 'beta drops, longer', 'beta.json': 'created'}})
        code, output = self.restore(report['directory'], '--versions', 'dofus3')
        self.assertEqual(0, code, output)
        self.assertEqual('before spells.json', files['spells.json'].read_text(encoding='utf-8'))
        self.assertEqual('beta drops, longer', files['drops.json'].read_text(encoding='utf-8'))
        self.assertFalse((self.root / 'itemscraper/dofus3.json').exists())
        self.assertTrue((self.root / 'itemscraper/beta.json').exists())
        self.assertIn('itemscraper/drops.json', next(line for line in output.splitlines()
                                                     if line.startswith('Files kept')))

    def test_a_version_stopped_while_copying_its_files_leaves_a_later_import_alone(self):
        path = self.scraper_file('drops.json', 'before')
        updater.write_json(updater.REPORTS / updater.WRITTEN, {'dofus3': ['itemscraper/drops.json']})
        original = audit.save_outputs
        def save(destination, before, names):
            if destination.name == 'dofus3':
                raise OSError(28, 'No space left on device')
            return original(destination, before, names)
        with mock.patch.object(audit, 'save_outputs', side_effect=save):
            report = self.outputs_run({'dofus3': {}, 'beta': {'drops.json': 'beta drops', 'beta.json': 'created'}})
        self.assertEqual(['NOT STARTED', 'IMPORTED'], [row['status'] for row in report['versions']])
        code, output = self.restore(report['directory'], '--versions', 'dofus3')
        self.assertEqual(0, code, output)
        self.assertEqual('beta drops', path.read_text(encoding='utf-8'))
        self.assertTrue((self.root / 'itemscraper/beta.json').exists())

    def test_undoing_an_imported_version_keeps_the_images_and_release_files_it_added(self):
        rows, by_key = self.versions_run(['dofus3', 'beta'])
        self.image('chardata/resources/1-60-60.png')
        path = self.scraper_file('spells.json', 'before')
        updater.write_json(updater.REPORTS / updater.WRITTEN, {'dofus3': ['itemscraper/spells.json']})
        failure = ("FAIL: test_each_dofus_version_can_generate_and_render_a_build (chardata.tests_update_generation."
                   "UpdateGenerationTests.test_each_dofus_version_can_generate_and_render_a_build) (version='dofus3')")
        def run(command, log, **kwargs):
            result = self.succeed(command, log)
            if '--worker' in command and updater.read_json(Path(command[-1]))['key'] == 'dofus3':
                self.image('chardata/resources/2-60-60.png', 'green')
                self.scraper_file('raw/3.6.12.16/items.json', 'release')
                self.scraper_file('spells.json', 'dofus3 spells')
                self.scraper_file('dofus3.json', 'created')
            if log.stem == 'generation':
                log.write_text(failure, encoding='utf-8')
                return dict(result, exit_code=1)
            return result
        code, report, recap, output = self.execute(rows, ['dofus3', 'beta'], {'dofus3': True, 'beta': True},
                                                   run, by_key)
        self.assertEqual(['FAILED, RESTORED', 'IMPORTED'], [row['status'] for row in report['versions']])
        self.assertTrue((audit.STATIC / 'chardata/resources/2-60-60.png').is_file())
        self.assertTrue((self.root / 'itemscraper/raw/3.6.12.16/items.json').is_file())
        self.assertEqual('before', path.read_text(encoding='utf-8'))
        self.assertFalse((self.root / 'itemscraper/dofus3.json').exists())

    def test_a_failed_version_puts_back_the_tracked_data_files_it_changed(self):
        rows, by_key = self.versions_run(['dofus3', 'beta'])
        files = self.tracked_files()
        written = {'dofus3': 'all_mounts.json', 'beta': 'all_sets.json'}
        def run(command, log, **kwargs):
            result = self.succeed(command, log)
            if '--worker' in command:
                key = updater.read_json(Path(command[-1]))['key']
                files[written[key]].write_text(key + ' output', encoding='utf-8')
                if key == 'beta':
                    return dict(result, exit_code=1, error='download failed')
            return result
        checkouts = []
        with self.fake_git(checkouts):
            code, report, recap, output = self.execute(rows, ['dofus3', 'beta'], {'dofus3': False, 'beta': False},
                                                       run, by_key)
        self.assertEqual(['IMPORTED', 'FAILED, RESTORED'], [row['status'] for row in report['versions']])
        self.assertEqual('head', files['all_sets.json'].read_text(encoding='utf-8'))
        self.assertEqual('dofus3 output', files['all_mounts.json'].read_text(encoding='utf-8'))
        self.assertEqual('local edit', files['beta/all_items.json'].read_text(encoding='utf-8'))
        self.assertEqual([('itemscraper/all_sets.json',)], checkouts)
        self.assertTrue((Path(report['directory']) / 'dofus3/tracked-after.json').is_file())

    def test_retro_backs_up_its_damage_spell_file(self):
        names = {audit.relative_name(path) for path in audit.version_files('retro')}
        self.assertIn('itemscraper/retro/retro_damage_spells.json', names)

    def test_each_version_backs_up_its_spell_modifier_file(self):
        for version in ('dofus3', 'beta', 'dofus2', 'retro', 'touch'):
            with self.subTest(version=version):
                names = {audit.relative_name(path) for path in audit.version_files(version)}
                self.assertIn('fashionsite/chardata/spell_modifiers/%s.json' % version, names)

    def test_each_version_backs_up_its_starting_stats_file(self):
        for version in ('dofus3', 'beta', 'dofus2', 'retro', 'touch'):
            with self.subTest(version=version):
                names = {audit.relative_name(path) for path in audit.version_files(version)}
                self.assertIn('fashionsite/chardata/starting_stats/%s.json' % version, names)

    def test_each_version_backs_up_its_dracorune_file(self):
        for version in ('dofus3', 'beta', 'dofus2', 'retro', 'touch'):
            with self.subTest(version=version):
                names = {audit.relative_name(path) for path in audit.version_files(version)}
                self.assertIn('fashionistapulp/fashionistapulp/dracorunes/%s.json' % version, names)

    HAND_WRITTEN = {'combat_rules', 'combat_readings', 'effect_tables', 'weight_tables'}

    def test_each_generated_folder_is_backed_up_for_each_version(self):
        data = Path(updater.__file__).resolve().parent
        found = 0
        for top in ('fashionsite/chardata', 'fashionistapulp/fashionistapulp'):
            for path in sorted((data / top).glob('*/*.json')):
                if path.stem in updater.VERSIONS and path.parent.name not in self.HAND_WRITTEN:
                    found += 1
                    names = {audit.relative_name(owned) for owned in audit.version_files(path.stem)}
                    self.assertIn(path.relative_to(data).as_posix(), names)
        self.assertGreater(found, 40)

    def test_a_failed_import_gives_back_the_elements_and_defense_rows_it_had(self):
        rows, by_key = self.versions_run(['dofus2'])
        names = ('fashionsite/chardata/default_elements/dofus2.json', 'fashionsite/chardata/defense_rows/dofus2.json')
        for name in names:
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
        (self.root / names[0]).write_text('old', encoding='utf-8')

        def run(command, log, **kwargs):
            if '--worker' not in command:
                return self.succeed(command, log)
            for name in names:
                (self.root / name).write_text('new', encoding='utf-8')
            return dict(self.succeed(command, log), exit_code=1, error='download failed')
        report = self.execute(rows, ['dofus2'], {'dofus2': False}, run, by_key)[1]
        self.assertEqual(updater.RESTORED, report['versions'][0]['status'])
        self.assertEqual('old', (self.root / names[0]).read_text(encoding='utf-8'))
        self.assertFalse((self.root / names[1]).exists())

    def test_a_failed_import_gives_back_the_spell_variants_and_the_rune_icons(self):
        rows, by_key = self.versions_run(['dofus2'])
        variants = self.root / 'fashionsite/chardata/spell_variants.json'
        variants.parent.mkdir(parents=True, exist_ok=True)
        variants.write_text('old', encoding='utf-8')
        self.image('chardata/runes_transcendance/1.webp')

        def run(command, log, **kwargs):
            if '--worker' not in command:
                return self.succeed(command, log)
            variants.write_text('new', encoding='utf-8')
            self.image('chardata/runes_transcendance/2.webp', 'green')
            return dict(self.succeed(command, log), exit_code=1, error='download failed')
        report = self.execute(rows, ['dofus2'], {'dofus2': True}, run, by_key)[1]
        self.assertEqual(updater.RESTORED, report['versions'][0]['status'])
        self.assertEqual('old', variants.read_text(encoding='utf-8'))
        self.assertTrue((audit.STATIC / 'chardata/runes_transcendance/1.webp').is_file())
        self.assertFalse((audit.STATIC / 'chardata/runes_transcendance/2.webp').exists())

    def test_an_import_that_fills_the_disk_is_undone_with_the_room_it_held(self):
        rows, by_key = self.versions_run(['dofus2'])
        held, copy = [], audit.shutil.copy2

        def rooms():
            return list(updater.REPORTS.glob('*/dofus2/' + audit.ROOM))

        def copy_on_a_full_disk(source, target, **kwargs):
            if held and rooms():
                raise OSError(errno.ENOSPC, 'No space left on device')
            return copy(source, target, **kwargs)

        def run(command, log, **kwargs):
            if '--worker' not in command:
                return self.succeed(command, log)
            self.fake_import(command)
            held.append(rooms()[0].stat().st_size)
            return dict(self.succeed(command, log), exit_code=1, error='No space left on device')
        size = audit.database_path('dofus2').stat().st_size
        with mock.patch.object(audit.shutil, 'copy2', side_effect=copy_on_a_full_disk):
            report = self.execute(rows, ['dofus2'], {'dofus2': False}, run, by_key)[1]
        self.assertGreaterEqual(held[0], size)
        self.assertEqual(updater.RESTORED, report['versions'][0]['status'])
        self.assertEqual([1, 2], self.item_ids('dofus2'))
        self.assertEqual([], rooms())

    def test_an_import_starts_only_with_the_room_to_undo_it(self):
        rows, by_key = self.versions_run(['dofus2'])
        full = OSError(errno.ENOSPC, 'No space left on device')
        with mock.patch.object(audit.os, 'posix_fallocate', create=True, side_effect=full):
            report = self.execute(rows, ['dofus2'], {'dofus2': False},
                                  lambda command, log, **kwargs: self.fail('started'), by_key)[1]
        self.assertEqual(updater.NOT_STARTED, report['versions'][0]['status'])
        self.assertIn('No space left', report['versions'][0]['cause'])
        self.assertEqual([1, 2], self.item_ids('dofus2'))
        self.assertEqual([], list(updater.REPORTS.glob('*/dofus2/' + audit.ROOM)))

    def test_a_restore_takes_the_spell_modifier_file_back(self):
        modifiers = self.root / 'fashionsite/chardata/spell_modifiers/dofus3.json'
        modifiers.parent.mkdir(parents=True)
        modifiers.write_text('{"data_version": "old"}', encoding='utf-8')
        saved = self.root / 'backup'
        manifest = audit.backup_runtime(['dofus3'], False, saved, shared=False)
        modifiers.write_text('{"data_version": "new"}', encoding='utf-8')
        audit.restore_runtime(manifest, saved)
        self.assertEqual('{"data_version": "old"}', modifiers.read_text(encoding='utf-8'))

    def test_the_wakfu_snapshot_records_the_mirror_counts(self):
        scraper = self.root / 'itemscraper'
        (scraper / 'wakfu_raw/1.93.1.62').mkdir(parents=True)
        (scraper / 'transformed_wakfu.json').write_text('{"version": "1.93.1.62", "equipment": []}', encoding='utf-8')
        (scraper / 'wakfu_raw/1.93.1.62/recipes.json').write_text('[{"id": 1}, {"id": 2}]', encoding='utf-8')
        expected = {'build': '1.93.1.62', 'recipes.json': 2}
        self.assertEqual(expected, audit.wakfu_mirror_counts())
        self.assertEqual(expected, audit.empty_snapshot('wakfu')['mirror'])
        self.assertEqual({}, audit.empty_snapshot('dofus3')['mirror'])

    def write_spread_build(self):
        scraper = self.root / 'itemscraper'
        (scraper / 'wakfu_raw/1.94.3.64').mkdir(parents=True)
        (scraper / 'transformed_wakfu.json').write_text('{"version": "1.94.3.64", "equipment": []}', encoding='utf-8')

        def effect(action, params):
            return {'effect': {'definition': {'actionId': action, 'params': params}}}

        items = [{'definition': {'equipEffects': [effect(1068, [21, 0, 3, 0]), effect(120, [21, 0])]}},
                 {'definition': {'equipEffects': [effect(1069, [10, 0, 2, 0]), effect(1068, [5, 0]), effect(9999, [1])]}},
                 {'definition': {}}]
        actions = [{'definition': {'id': 1068}, 'description': {'en': '[#charac DMG_IN_PERCENT] [#1] Mastery of [#3] random elements'}},
                   {'definition': {'id': 1069}, 'description': {'en': '[#charac RES_IN_PERCENT] [#1] Resistance to [#3] random elements'}},
                   {'definition': {'id': 120}, 'description': {'en': '[#charac DMG_IN_PERCENT] [#1] Elemental Mastery'}}]
        (scraper / 'wakfu_raw/1.94.3.64/items.json').write_text(json.dumps(items), encoding='utf-8')
        (scraper / 'wakfu_raw/1.94.3.64/actions.json').write_text(json.dumps(actions), encoding='utf-8')

    def test_the_wakfu_snapshot_counts_the_spread_lines_of_items_json(self):
        self.write_spread_build()
        self.assertEqual({'build': '1.94.3.64', audit.WAKFU_SPREAD_SOURCE: 3,
                          audit.WAKFU_SPREAD_STATS: {'spread': ['DMG_IN_PERCENT', 'RES_IN_PERCENT'],
                                                     'lines': {'DMG_IN_PERCENT': 3, 'RES_IN_PERCENT': 1},
                                                     'actions': {'DMG_IN_PERCENT': [120, 1068],
                                                                 'RES_IN_PERCENT': [1069]}}},
                         audit.wakfu_mirror_counts())

    def test_a_wakfu_spread_census_that_hangs_is_an_error(self):
        self.write_spread_build()
        hung = subprocess.TimeoutExpired('python', audit.WAKFU_CENSUS_TIMEOUT)
        with mock.patch.object(audit.subprocess, 'run', side_effect=hung) as run:
            with self.assertRaisesRegex(RuntimeError, 'timed out after %d s' % audit.WAKFU_CENSUS_TIMEOUT):
                audit.wakfu_mirror_counts()
        self.assertEqual(audit.WAKFU_CENSUS_TIMEOUT, run.call_args.kwargs['timeout'])

    def test_the_launcher_counts_the_spread_lines_and_keeps_its_nested_import_layout(self):
        self.write_spread_build()
        repo = Path(audit.__file__).resolve().parent.parent
        code = '\n'.join(['import sys', 'sys.path.insert(0, %r)' % str(repo), 'from pathlib import Path',
                          'import update_all', 'update_all.audit.ROOT = Path(%r)' % str(self.root),
                          'counts = update_all.audit.wakfu_mirror_counts()',
                          'assert counts[update_all.audit.WAKFU_SPREAD_SOURCE] == 3, counts',
                          'from fashionistapulp.fashionistapulp.fashion_util import normalize_name'])
        env = dict(os.environ)
        env.pop('PYTHONPATH', None)
        done = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, cwd=str(repo), env=env)
        self.assertEqual(0, done.returncode, done.stdout + done.stderr)

    def test_the_image_backup_skips_the_collected_static_copy(self):
        kept = self.image('chardata/items/60x60/A-60-60.png')
        collected = self.root / 'fashionsite/staticfiles/chardata/items/60x60/A-60-60.png'
        collected.parent.mkdir(parents=True)
        collected.write_bytes(kept.read_bytes())
        self.assertEqual({kept}, audit.image_files())
        self.assertEqual((1, kept.stat().st_size), audit.image_backup_size())

    def test_an_image_backup_that_would_fill_the_disk_is_refused(self):
        rows, by_key = self.versions_run(['dofus3'])
        self.image('chardata/items/60x60/A-60-60.png')
        run = mock.Mock()
        with mock.patch.object(updater.shutil, 'disk_usage', return_value=SimpleNamespace(total=10, used=0, free=10)):
            code, report, recap, output = self.execute(rows, ['dofus3'], {'dofus3': True}, run, by_key)
        self.assertEqual(1, code)
        run.assert_not_called()
        self.assertRegex(recap, r'Not enough disk space for the image backup: \d+ bytes needed, '
                                r'10 bytes free')

    def main_output(self, *arguments, answer=''):
        row = {'key': 'dofus3', 'current': '3.6.11.15', 'available': '3.6.12.16', 'official': '3.6.12.16',
               'source': {}, 'changed': True, 'warnings': [], 'error': None}
        output = io.StringIO()
        with mock.patch.object(updater, 'discover', return_value=[row]), \
                mock.patch('builtins.input', return_value=answer), contextlib.redirect_stdout(output):
            code = updater.main(list(arguments) + ['--running-file', str(self.root / 'RUNNING.md')])
        return code, output.getvalue()

    def test_the_dry_run_estimates_the_image_backup_and_says_which_test_restores(self):
        self.settings()
        self.image('chardata/items/60x60/A-60-60.png')
        code, output = self.main_output('--dry-run', '--versions', 'dofus3', '--images', 'yes')
        self.assertEqual(0, code)
        self.assertRegex(output, r'Image backup: 1 file, \d+ bytes, about 1 min; .* free on the disk')
        self.assertIn('If build generation fails for a version, that version is restored; '
                      'other failing tests keep the data.', output)
        self.assertIn('Choice: Dofus 3 (with images)', output)
        self.assertIn('1. Dofus 3 (local version: 3.6.11.15)', output)
        self.assertIn('Importable data: 3.6.12.16 | Ankama client: 3.6.12.16', output)

    def test_the_list_gives_the_size_of_the_reports_folder(self):
        (updater.REPORTS / 'run').mkdir(parents=True)
        (updater.REPORTS / 'run/RECAP.md').write_bytes(b'x' * 2048)
        code, output = self.main_output('--list')
        self.assertEqual(0, code)
        self.assertIn('Backups and logs in %s: 2.0 KB (1 file)' % updater.REPORTS, output)

    def old_image_backups(self):
        runs = []
        for number in range(6):
            directory = updater.REPORTS / ('2026092%dT000000000000-1' % number)
            (directory / 'images/fashionsite').mkdir(parents=True)
            (directory / 'images/fashionsite/a.png').write_bytes(b'png')
            (directory / 'images/manifest.json').write_text('{}', encoding='utf-8')
            os.utime(directory / 'images/manifest.json', (1_000_000 + number, 1_000_000 + number))
            runs.append(directory)
        legacy = updater.REPORTS / '20260919T000000000000-1'
        (legacy / 'backup/fashionsite/staticfiles').mkdir(parents=True)
        (legacy / 'backup/fashionsite/staticfiles/b.png').write_bytes(b'png')
        (legacy / 'backup/manifest.json').write_text('{}', encoding='utf-8')
        os.utime(legacy / 'backup/manifest.json', (999_000, 999_000))
        return runs, legacy

    def test_old_image_backups_are_deleted_only_after_the_owner_types_yes(self):
        for confirmation in ('yes', 'oui'):
            with self.subTest(confirmation=confirmation), \
                    mock.patch.object(updater, 'REPORTS', self.root / ('reports-' + confirmation)):
                runs, legacy = self.old_image_backups()
                updater.importing_path(runs[0], 'dofus3').write_text('pid', encoding='utf-8')
                for arguments, answer in ((('--clean-reports',), 'y'), (('--clean-reports', '--yes'), '')):
                    code, output = self.main_output(*arguments, answer=answer)
                    self.assertEqual(0, code)
                    self.assertIn('Nothing deleted.', output)
                    self.assertTrue(all((run / 'images').is_dir() for run in runs))
                code, output = self.main_output('--clean-reports', answer=confirmation)
                self.assertIn('Kept, restore unfinished: ' + str(runs[0]), output)
                self.assertEqual([True, False, False, True, True, True], [(run / 'images').is_dir() for run in runs])
                self.assertFalse((legacy / 'backup/fashionsite/staticfiles').exists())
                self.assertTrue((legacy / 'backup/manifest.json').exists())

    def test_a_report_written_with_the_french_statuses_still_keeps_its_images(self):
        runs, legacy = self.old_image_backups()
        updater.write_json(runs[1] / 'report.json', {'status': 'ÉCHEC, RESTAURATION INCOMPLÈTE'})
        updater.write_json(runs[2] / 'report.json', {'status': 'FAILED, ' + updater.RESTORE_INCOMPLETE})
        code, output = self.main_output('--clean-reports', answer='yes')
        self.assertEqual(0, code)
        self.assertEqual([False, True, True, True, True, True], [(run / 'images').is_dir() for run in runs])

    def test_old_copies_of_intermediate_files_are_deleted_like_old_images(self):
        runs = []
        for number in range(4):
            directory = updater.REPORTS / ('2026100%dT000000000000-1' % number)
            (directory / 'dofus3/outputs/itemscraper').mkdir(parents=True)
            (directory / 'dofus3/outputs/itemscraper/transformed_spells.json').write_bytes(b'{}')
            (directory / 'dofus3/outputs.json').write_text('{}', encoding='utf-8')
            os.utime(directory / 'dofus3/outputs.json', (1_000_000 + number, 1_000_000 + number))
            runs.append(directory)
        code, output = self.main_output('--clean-reports', answer='yes')
        self.assertEqual(0, code)
        self.assertEqual([False, True, True, True], [(run / 'dofus3/outputs').is_dir() for run in runs])
        self.assertTrue((runs[0] / 'dofus3/outputs.json').is_file())
        self.assertIn('Deleted: copies of ' + str(runs[0]), output)

    def test_kept_dofusdb_steps_are_stated_once_and_zero_counts_collapse(self):
        row = {'key': 'dofus3', 'status': updater.IMPORTED, 'current': 'a', 'available': 'b', 'images': False,
               'warnings': [], 'steps': [
                   {'step': 'mount-looks', 'exit_code': 0, 'warning': 'x', 'kept': True},
                   {'step': 'monster-grades', 'exit_code': 0, 'warning': 'y', 'kept': True},
                   {'step': 'items/transform', 'exit_code': 0, 'notices': ['Unknown stat X']}],
               'diff': {'items_added': [], 'items_removed': [], 'items_changed': [{'id': 1}], 'spell_changes': {},
                        'new_stats': [], 'new_image_problems': {}, 'errors': [], 'warnings': []}}
        text = '\n'.join(updater.version_block(row))
        self.assertEqual(1, text.count('DofusDB disabled'))
        self.assertIn('not refreshed (DofusDB disabled): Mount appearances, Monster grades', text)
        self.assertIn('- Steps with warnings: Transforming items\n', text + '\n')
        self.assertIn('- Items: +0, -0, 1 changed', text)
        self.assertIn('- No change: spells, stats, images', text)
        self.assertNotIn('Spells: +0', text)

    def test_console_step_numbers_match_the_log_file_numbers(self):
        module = SimpleNamespace(__file__='legacy.py')
        def main():
            module.run_step('items/download', ['python', 'get_equipments.py'])
            module.run_step('items/transform', ['python', 'get_equipments2.py'])
        module.main = main
        logs = []
        def run(command, log, *args, **kwargs):
            logs.append(log.name)
            log.write_text('ok\n', encoding='utf-8')
            return {'exit_code': 0, 'log': str(log), 'seconds': .1}
        job = self.root / 'job.json'
        updater.write_json(job, {'key': 'dofus3', 'images': False, 'available': '3.6.10.0', 'timeout': 60})
        output = io.StringIO()
        with mock.patch.object(updater.importlib, 'import_module', return_value=module), \
                mock.patch.object(updater, 'run_command', side_effect=run), \
                mock.patch.object(updater.sys, 'argv', []), contextlib.redirect_stdout(output):
            updater.worker(job)
        self.assertEqual(['dofus3-01-items-download.log', 'dofus3-02-items-transform.log'], logs)
        self.assertIn('Dofus 3 | 01 | Downloading items: OK', output.getvalue())
        self.assertIn('Dofus 3 | 02 | Transforming items: OK', output.getvalue())

    def test_a_failing_check_without_test_lines_prints_its_error(self):
        rows, by_key = self.versions_run(['dofus3'])
        def run(command, log, **kwargs):
            result = self.succeed(command, log)
            if log.stem == 'weapons':
                log.write_text('Traceback (most recent call last):\nKeyError: dofus3\n', encoding='utf-8')
                return dict(result, exit_code=1, error='KeyError: dofus3')
            return result
        code, report, recap, output = self.execute(rows, ['dofus3'], {'dofus3': False}, run, by_key)
        self.assertEqual(2, code)
        self.assertIn('Weapon check: FAILED, KeyError: dofus3; log ', output)
        self.assertNotIn('0 tests', output)

    def test_a_new_patch_is_noted_once_by_the_launcher(self):
        (self.root / 'fashionista_version.py').write_text(
            'FASHIONISTA_VERSION = "3.6.11.15"\nPATCH_TIMELINE = {\n    \'dofus3\': [\n'
            '        (\'2026-01-01\', \'3.6\'),\n    ],\n}\n', encoding='utf-8')
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            updater.set_game_versions([{'key': 'dofus3', 'available': '3.7.0.1'}])
        self.assertIn('[progress] Dofus 3: start of patch 3.7 noted in PATCH_TIMELINE', output.getvalue())
        self.assertNotIn('[version]', output.getvalue())
        self.assertIn("'3.7'),", (self.root / 'fashionista_version.py').read_text(encoding='utf-8'))

    def test_the_running_section_ends_at_the_next_heading(self):
        running = self.root / 'RUNNING.md'
        running.write_text('## En cours\n(rien)\n\n## History\nold rebuild 2026-09-01\n', encoding='utf-8')
        with updater.exclusive(running):
            text = running.read_text(encoding='utf-8')
            self.assertLess(text.index('update_all pid='), text.index('## History'))
        self.assertIn('old rebuild 2026-09-01', running.read_text(encoding='utf-8'))
        self.assertNotIn('update_all pid=', running.read_text(encoding='utf-8'))


class UpdateCommandTests(TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)

    def test_the_real_dump_script_uses_the_scraper_import_path(self):
        for name in ('transformed_equipment.json', 'transformed_sets.json'):
            (self.directory / name).write_text('[]', encoding='utf-8')
        dump = self.directory / 'items.dump'
        log = self.directory / 'dump.log'
        with contextlib.redirect_stdout(io.StringIO()):
            result = updater.run_command(
                [sys.executable, 'get_equipments3.py', '--input-dir', str(self.directory), '--dump-output', str(dump)],
                log, cwd=updater.ROOT / 'itemscraper', timeout=30)
        self.assertEqual(0, result['exit_code'], log.read_text(encoding='utf-8'))
        with audit.writable(':memory:') as database:
            database.executescript(dump.read_text(encoding='utf-8'))
            self.assertGreater(database.execute('SELECT COUNT(*) FROM stats').fetchone()[0], 0)

    def test_django_commands_keep_the_application_import_paths(self):
        log = self.directory / 'django-import.log'
        script = 'from fashionistapulp.dofus_constants import STAT_ORDER; from fashionsite import settings_test'
        with contextlib.redirect_stdout(io.StringIO()):
            result = updater.run_command([sys.executable, '-c', script], log, django=True, timeout=30)
        self.assertEqual(0, result['exit_code'], log.read_text(encoding='utf-8'))

    def test_existing_retro_renderers_are_detected_without_overwriting_configuration(self):
        flash = self.directory / 'Documents/fashionista-loop/tools/flash'
        for relative in ('jdk-21-jre/bin/java.exe', 'ffdec/ffdec.jar', 'resvg/resvg.exe'):
            path = flash / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        with mock.patch.object(updater.Path, 'home', return_value=self.directory), \
                mock.patch.dict(updater.os.environ, {'JAVA_EXE': '', 'FFDEC_JAR': 'configured.jar', 'RESVG_EXE': ''}):
            env = updater.environment()
        self.assertEqual('configured.jar', env['FFDEC_JAR'])
        self.assertEqual(str(flash / 'jdk-21-jre/bin/java.exe'), env['JAVA_EXE'])
        self.assertEqual(str(flash / 'resvg/resvg.exe'), env['RESVG_EXE'])

    def test_child_progress_is_live_and_bulk_output_stays_in_the_log(self):
        ready = self.directory / 'ready'
        script = """import sys, time
from pathlib import Path
print('\\n'.join('detail %d' % n for n in range(500)))
print('[progress] child ready', flush=True)
deadline = time.monotonic() + 5
while not Path(sys.argv[1]).exists():
    if time.monotonic() > deadline:
        raise SystemExit(2)
    time.sleep(.01)
print('[progress] end without newline', end='', flush=True)
"""
        class Output(io.StringIO):
            def write(self, value):
                if 'child ready' in value:
                    ready.touch()
                return super().write(value)
        output = Output()
        log = self.directory / 'stream.log'
        with contextlib.redirect_stdout(output):
            result = updater.run_command([sys.executable, '-c', script, str(ready)], log,
                                         relay_progress=True, title='Import', timeout=10)
        self.assertEqual(0, result['exit_code'], log.read_text(encoding='utf-8'))
        self.assertIn('child ready', output.getvalue())
        self.assertIn('end without newline', output.getvalue())
        self.assertNotIn('detail 499', output.getvalue())
        self.assertIn('detail 499', log.read_text(encoding='utf-8'))
        self.assertEqual(3, len(output.getvalue().splitlines()))

    def test_a_failed_command_returns_its_exact_cause(self):
        log = self.directory / 'failure.log'
        with contextlib.redirect_stdout(io.StringIO()):
            result = updater.run_command([sys.executable, '-c', "raise RuntimeError('import impossible')"], log)
        self.assertNotEqual(0, result['exit_code'])
        self.assertEqual('RuntimeError: import impossible', result['error'])
        self.assertIn('Traceback', log.read_text(encoding='utf-8'))

    def test_slow_python_phases_report_progress_and_stop_the_heartbeat(self):
        heartbeat = threading.Event()
        messages = []
        def report(message):
            messages.append(message)
            if 'running' in message:
                heartbeat.set()
        with mock.patch.object(updater, 'HEARTBEAT_SECONDS', .01), mock.patch.object(updater, 'progress', side_effect=report):
            with updater.phase('Backup'):
                self.assertTrue(heartbeat.wait(5))
        self.assertIn('done', messages[-1])

    def test_timeout_stops_the_child_and_retains_its_log(self):
        log = self.directory / 'timeout.log'
        script = "import time; print('ready', flush=True); time.sleep(60)"
        processes = []
        original = subprocess.Popen
        def start(*args, **kwargs):
            process = original(*args, **kwargs)
            processes.append(process)
            return process
        with mock.patch.object(updater.subprocess, 'Popen', side_effect=start), \
                contextlib.redirect_stdout(io.StringIO()), \
                self.assertRaisesRegex(TimeoutError, r'^Timed out \(0 s\): Dofus 3 \| 02 \| Loading the database$'):
            updater.run_command([sys.executable, '-c', script], log, timeout=.2,
                                title='Dofus 3 | 02 | Loading the database')
        self.assertIsNotNone(processes[0].poll())
        self.assertIn('Command:', log.read_text(encoding='utf-8'))

    def test_the_real_work_tree_lists_its_tracked_scraper_data(self):
        if not audit.in_work_tree():
            self.skipTest('not a git work tree')
        names = audit.tracked_data_files()
        self.assertIn('itemscraper/retro/retro_damage_spells.json', names)
        self.assertTrue(all(name.startswith('itemscraper/') and name.endswith('.json') for name in names))
        self.assertTrue(all(name.endswith('.json') for name in audit.modified_data_files()))

    def test_every_pipeline_step_has_a_readable_title(self):
        labels = set()
        for script in Path(updater.__file__).parent.glob('update_data*.py'):
            source = script.read_text(encoding='utf-8')
            labels.update(re.findall(r'''\bstep\(\s*f?["']([^"']+)["']''', source))
        labels = {label.replace('{lang}', 'es').replace('%s', 'fr') for label in labels}
        self.assertGreater(len(labels), 50)
        for label in labels:
            with self.subTest(label=label):
                title = updater.step_title(label)
                self.assertNotEqual(label, title)
                self.assertNotIn('/', title)
        self.assertEqual('Downloading spells (fr)', updater.step_title('data/spells fr'))
        self.assertEqual('Downloading languages (es)', updater.step_title('lang/download-es'))

    def test_the_search_names_each_game_in_full(self):
        output = io.StringIO()
        with mock.patch.object(updater, 'fetch_json', side_effect=OSError('offline')), \
                mock.patch.object(updater, 'probe', side_effect=OSError('offline')), \
                contextlib.redirect_stdout(output):
            rows = updater.discover()
        self.assertEqual(list(updater.VERSIONS), [row['key'] for row in rows])
        for name in ('Dofus 3', 'Dofus 3 Beta', 'Dofus 2', 'Dofus Touch', 'Dofus Retro', 'Wakfu'):
            self.assertIn('Checking for updates: %s\n' % name, output.getvalue())
        with self.assertRaisesRegex(ValueError, '^Dofus 3 Beta: source unavailable'):
            updater.selection('beta', rows)

    def test_windows_database_replacement_retries_a_transient_lock(self):
        import load_item_db as loader
        source = self.directory / 'new.db'
        target = self.directory / 'items.db'
        source.write_bytes(b'new')
        target.write_bytes(b'old')
        replace = os.replace
        calls = []
        def temporarily_locked(*args):
            calls.append(args)
            if len(calls) == 1:
                raise PermissionError('locked')
            replace(*args)
        with mock.patch.object(loader.platform, 'system', return_value='Windows'), \
                mock.patch.object(loader.os, 'replace', side_effect=temporarily_locked), \
                mock.patch.object(loader.time, 'sleep'), contextlib.redirect_stdout(io.StringIO()):
            loader._replace_db_file(source, target)
        self.assertEqual(b'new', target.read_bytes())
        self.assertEqual(2, len(calls))

    def test_a_persistent_database_lock_preserves_both_files(self):
        import load_item_db as loader
        source = self.directory / 'new.db'
        target = self.directory / 'items.db'
        source.write_bytes(b'new')
        target.write_bytes(b'old')
        with mock.patch.object(loader.platform, 'system', return_value='Windows'), \
                mock.patch.object(loader.os, 'replace', side_effect=PermissionError('locked')), \
                self.assertRaises(PermissionError):
            loader._replace_db_file(source, target, timeout=0)
        self.assertEqual(b'old', target.read_bytes())
        self.assertEqual(b'new', source.read_bytes())

    def test_replacement_recovers_after_a_real_windows_sqlite_reader_closes(self):
        if os.name != 'nt':
            self.skipTest('Windows file locking')
        import load_item_db as loader
        source = self.directory / 'new.db'
        target = self.directory / 'items.db'
        source.write_bytes(b'new')
        connection = sqlite3.connect(target)
        self.addCleanup(connection.close)
        connection.execute('CREATE TABLE items(id)')
        connection.commit()
        class Output(io.StringIO):
            def write(self, value):
                if 'temporarily blocked' in value:
                    connection.close()
                return super().write(value)
        output = Output()
        with contextlib.redirect_stdout(output), mock.patch.object(loader.time, 'sleep'):
            loader._replace_db_file(source, target)
        self.assertIn('temporarily blocked', output.getvalue())
        self.assertEqual(b'new', target.read_bytes())

    def test_a_failed_database_build_releases_the_temporary_file(self):
        import load_item_db as loader
        dump = self.directory / 'broken.dump'
        target = self.directory / 'new.db'
        dump.write_text('CREATE TABLE items(id); INVALID SQL;', encoding='utf-8')
        with mock.patch.object(loader.platform, 'system', return_value='Windows'), self.assertRaises(sqlite3.Error):
            loader._build_db_file(target, dump)
        target.unlink()


class UpdateInventoryTests(TestCase):
    def baseline(self):
        return {'version': 'dofus3', 'integrity': ['ok'], 'tables': {key: 100 for key in ('items', 'stats', 'stats_of_item', 'sets', 'weapon_hits', 'weapon_ap')},
                'stats': {'str': {'name': 'Strength'}}, 'items': {'1': {'id': 1, 'name': 'Sword', 'ankama_id': 40, 'ankama_type': 'equipment'}},
                'legacy_ids': {}, 'spells': {'Iop:1': {'hash': 'old'}}, 'orphaned': {},
                'images': {'problems': {'item:1': {'path': 'missing.png'}}}}

    def test_empty_tables_and_new_stats_are_highlighted(self):
        before = self.baseline()
        after = copy.deepcopy(before)
        after['tables']['weapon_hits'] = 0
        after['stats']['new'] = {'name': 'New characteristic'}
        result = audit.compare(before, after)
        self.assertTrue(any('weapon_hits' in line for line in result['errors']))
        self.assertTrue(any('NEW STAT' in line for line in result['warnings']))

    def test_reused_item_ids_are_errors_but_a_legacy_alias_is_safe(self):
        before = self.baseline()
        after = copy.deepcopy(before)
        after['items']['1']['ankama_id'] = 99
        self.assertTrue(audit.compare(before, after)['errors'])
        after['items']['2'] = dict(before['items']['1'], id=2)
        after['legacy_ids']['1'] = '2'
        self.assertEqual([], audit.compare(before, after)['errors'])

    def test_preexisting_missing_images_are_distinguished_from_new_ones(self):
        before = self.baseline()
        after = copy.deepcopy(before)
        after['images']['problems']['item:2'] = {'path': 'new-missing.png'}
        result = audit.compare(before, after)
        self.assertEqual(['item:2'], list(result['new_image_problems']))
        self.assertEqual([], result['errors'])

    def test_lost_tables_are_detected_even_when_they_were_empty(self):
        before = self.baseline()
        before['tables']['optional'] = 0
        after = copy.deepcopy(before)
        del after['tables']['optional']
        self.assertTrue(any('optional' in error for error in audit.compare(before, after)['errors']))

    def test_new_source_effects_are_reported_even_if_the_database_drops_them(self):
        before = self.baseline()
        after = copy.deepcopy(before)
        after['source_stats'] = {'New unhandled stat': 3}
        self.assertTrue(any('New unhandled stat' in warning for warning in audit.compare(before, after)['warnings']))

    def test_a_stale_dump_blocks_validation(self):
        before = self.baseline()
        after = copy.deepcopy(before)
        after['dump_errors'] = ['weapon_hits: 0']
        self.assertTrue(any('Inconsistent dump' in error for error in audit.compare(before, after)['errors']))

    def test_losing_an_existing_shared_image_is_a_regression(self):
        before = self.baseline()
        before['images']['paths'] = {'spell:2': 'spells/existing.png'}
        after = copy.deepcopy(before)
        after['images']['problems']['spell:2'] = {'path': 'spells/existing.png'}
        self.assertTrue(any('Existing image lost' in error for error in audit.compare(before, after)['errors']))

    def wakfu_pair(self, recipes, jobs):
        before = self.baseline()
        before.update(version='wakfu', mirror={'build': '1.92.1.60', 'recipes.json': 5616})
        before['tables'] = {'items': 7617, 'stats': 34, 'stats_of_item': 50562, 'sets': 195, 'item_craft_jobs': 4455}
        after = copy.deepcopy(before)
        after['mirror'] = {'build': '1.93.1.62', 'recipes.json': recipes}
        after['tables']['item_craft_jobs'] = jobs
        return before, after

    def test_a_wakfu_table_that_shrinks_with_its_mirror_source_is_only_a_warning(self):
        result = audit.compare(*self.wakfu_pair(5428, 4210))
        self.assertEqual([], result['errors'])
        self.assertIn('item_craft_jobs: 4455 -> 4210 rows, the Ankama source recipes.json shrank too '
                      '(5616 -> 5428)', result['warnings'])

    def test_a_wakfu_loss_beyond_what_its_source_lost_still_blocks(self):
        for recipes, jobs in ((5428, 3000), (5616, 4210), (5700, 4210)):
            with self.subTest(recipes=recipes, jobs=jobs):
                errors = audit.compare(*self.wakfu_pair(recipes, jobs))['errors']
                self.assertTrue(any(error.startswith('item_craft_jobs: lost more than 3%') for error in errors))

    def spread_pair(self, source_before, source_after, rows_after, mastery_after=5888, mastery_readers=(120, 130, 1068)):
        def stats(mastery, resistance, readers):
            return {'spread': ['DMG_IN_PERCENT', 'RES_IN_PERCENT'],
                    'lines': {'DMG_IN_PERCENT': mastery, 'RES_IN_PERCENT': resistance, 'HP': 7645},
                    'actions': {'DMG_IN_PERCENT': list(readers), 'RES_IN_PERCENT': [80, 90, 100, 1069], 'HP': [20]}}

        before = self.baseline()
        before.update(version='wakfu', mirror={'build': '1.93.1.62', audit.WAKFU_SPREAD_SOURCE: source_before,
                                               audit.WAKFU_SPREAD_STATS: stats(5832, 3097, (120, 130, 1068))})
        before['tables'] = {'items': 7617, 'stats': 34, 'stats_of_item': 50562, 'sets': 195, 'stat_element_count': 5719}
        after = copy.deepcopy(before)
        after['mirror'] = {'build': '1.94.3.64', audit.WAKFU_SPREAD_SOURCE: source_after,
                           audit.WAKFU_SPREAD_STATS: stats(mastery_after, 3199, mastery_readers)}
        after['tables']['stat_element_count'] = rows_after
        return before, after

    def test_wakfu_1_94_turning_three_element_mastery_into_elemental_mastery_is_only_a_warning(self):
        result = audit.compare(*self.spread_pair(5739, 3445, 3442))
        self.assertEqual([], result['errors'])
        self.assertIn('stat_element_count: 5719 -> 3442 rows, the Ankama source %s shrank too (5739 -> 3445)'
                      % audit.WAKFU_SPREAD_SOURCE, result['warnings'])

    def test_spread_lines_lost_beyond_what_items_json_lost_still_block(self):
        for source_before, source_after, rows_after in ((5739, 5739, 3442), (5739, 5800, 3442), (5739, 3445, 2000),
                                                        (5739, None, 3442), (None, 3445, 3442), (5739, 0, 0)):
            with self.subTest(source_before=source_before, source_after=source_after, rows_after=rows_after):
                errors = audit.compare(*self.spread_pair(source_before, source_after, rows_after))['errors']
                self.assertTrue(any(error.startswith('stat_element_count: lost more than 3%') for error in errors))

    def test_spread_lines_turned_into_an_action_we_cannot_read_still_block(self):
        errors = audit.compare(*self.spread_pair(5739, 3445, 3442, mastery_after=5832 - 2372))['errors']
        self.assertTrue(any(error.startswith('stat_element_count: lost more than 3%') for error in errors))

    def test_spread_lines_read_through_a_new_action_still_block(self):
        errors = audit.compare(*self.spread_pair(5739, 3445, 3442, mastery_readers=(120, 130, 1068, 1070)))['errors']
        self.assertTrue(any(error.startswith('stat_element_count: lost more than 3%') for error in errors))

    def test_a_before_snapshot_without_the_stat_lines_cannot_explain_a_spread_loss(self):
        before, after = self.spread_pair(5739, 3445, 3442)
        del before['mirror'][audit.WAKFU_SPREAD_STATS]
        errors = audit.compare(before, after)['errors']
        self.assertTrue(any(error.startswith('stat_element_count: lost more than 3%') for error in errors))

    def test_a_before_snapshot_without_the_action_ids_cannot_explain_a_spread_loss(self):
        before, after = self.spread_pair(5739, 3445, 3442)
        del before['mirror'][audit.WAKFU_SPREAD_STATS]['actions']
        errors = audit.compare(before, after)['errors']
        self.assertTrue(any(error.startswith('stat_element_count: lost more than 3%') for error in errors))

    def test_an_item_kept_after_ankama_removed_it_is_counted_as_hidden(self):
        before = self.baseline()
        after = copy.deepcopy(before)
        after['items']['1']['removed'] = 1
        result = audit.compare(before, after)
        self.assertEqual([], result['errors'])
        self.assertEqual(['1'], result['items_hidden'])
        self.assertIn('- Items removed by Ankama, kept hidden for saved builds: 1',
                      updater.diff_lines(result))

    def test_the_mirror_rule_is_for_wakfu_only(self):
        before, after = self.wakfu_pair(5428, 4210)
        before['version'] = after['version'] = 'dofus3'
        before['tables'].update(weapon_hits=1, weapon_ap=1)
        after['tables'].update(weapon_hits=1, weapon_ap=1)
        self.assertTrue(any('item_craft_jobs' in error for error in audit.compare(before, after)['errors']))
