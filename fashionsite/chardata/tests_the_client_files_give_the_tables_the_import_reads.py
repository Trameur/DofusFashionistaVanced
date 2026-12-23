# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The files Ankama serves to its launcher, written in the layout the import scripts read."""
import contextlib
import io
import json
import struct
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'itemscraper'))
import client_data  # noqa: E402
import client_data_dofus2  # noqa: E402
import client_items  # noqa: E402
import cytrus_cdn  # noqa: E402
import d2o  # noqa: E402


def _single(value):
    return struct.unpack('<f', struct.pack('<f', value))[0]


class AClientTableIsWrittenAsTheReleaseWritesItTests(SimpleTestCase):

    def test_a_single_reads_short_a_double_stays_whole_and_a_whole_number_loses_its_point(self):
        self.assertEqual(0.1, client_data._number(_single(0.1), False))
        self.assertEqual(_single(0.1), client_data._number(_single(0.1), True))
        self.assertEqual('5', json.dumps(client_data._number(5.0, False)))

    def test_a_table_sorts_its_keys_wraps_its_lists_and_escapes_its_markup(self):
        double = SimpleNamespace(m_Type='double', m_Name='nuggets')
        ref_type = SimpleNamespace(node=SimpleNamespace(traverse=lambda: [double]))
        tree = {'m_Name': 'a<b', 'references': {'version': 2, 'RefIds': [
            {'type': 't', 'rid': 1, 'data': {'rate': _single(0.1), 'nuggets': _single(0.1), 'ids': [1, 2]}}]}}
        table = SimpleNamespace(type=SimpleNamespace(name='MonoBehaviour'), read_typetree=lambda: tree,
                                assets_file=SimpleNamespace(ref_types=[ref_type]))
        with mock.patch.object(client_data, 'load', return_value=SimpleNamespace(objects=[table])):
            text = client_data.table_text(client_data.read_table(b''))
        self.assertEqual('{"m_Name":"a\\u003cb","references":{"RefIds":[{"data":{"ids":{"Array":[1,2]},'
                         '"nuggets":%r,"rate":0.1},"rid":1,"type":"t"}],"version":2}}' % _single(0.1), text)

    def test_a_language_file_gives_its_texts_without_control_characters(self):
        texts = {7: 'Force\xa0: 5', 12: '\ufeff<b>Coiffe\x81</b>'}
        strings, index = b'', b''
        start = 7 + 8 * len(texts)
        for text_id, text in texts.items():
            index += struct.pack('<II', text_id, start + len(strings))
            encoded = text.encode('utf-8')
            strings += bytes([len(encoded)]) + encoded
        blob = b'\x02fr' + struct.pack('<I', len(texts)) + index + strings
        self.assertEqual(texts, client_data.read_texts(blob))
        written = client_data.texts_text(client_data.read_texts(blob))
        self.assertEqual({'entries': {'7': 'Force : 5', '12': '<b>Coiffe</b>'}}, json.loads(written))
        self.assertNotIn('<', written)


class OnlyTheClientFilesThatChangedAreReadAgainTests(SimpleTestCase):

    def test_the_client_is_asked_under_the_name_the_catalogue_gives_it(self):
        for extract, arguments, name in ((client_data.extract, ('beta', '3.8.8.17'), '6.0_3.8.8.17'),
                                         (client_data_dofus2.extract, ('2.73.3.14',), '6.0_2.73.3.14')):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as folder:
                download = mock.Mock(side_effect=OSError)
                with self.assertRaises(OSError):
                    extract(*arguments, Path(folder), download_manifest=download)
                self.assertEqual(name, download.call_args.args[1])

    def test_a_second_run_reads_the_one_file_whose_hash_moved(self):
        hashes = {'a': '1', 'b': '1'}
        read = []

        def fetch(entry, timeout):
            read.append(entry['name'])
            return b'x'
        sources = [(name + '.json', name, lambda path, blob: path.write_bytes(blob)) for name in hashes]
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(client_data, '_sources', return_value=sources), \
                mock.patch.object(client_items, 'map_release', return_value={}), \
                mock.patch.object(cytrus_cdn, 'find_file',
                                  side_effect=lambda _m, name: {'name': name, 'hash': hashes[name], 'size': 1}), \
                contextlib.redirect_stdout(io.StringIO()):
            def run():
                return client_data.extract('beta', '3.8.8.17', Path(folder), download_manifest=lambda *_: b'',
                                           fetch_file=fetch)
            self.assertEqual(['a.json', 'b.json'], run())
            self.assertEqual([], run())
            hashes['b'] = '2'
            self.assertEqual(['b.json'], run())
        self.assertEqual(['a', 'b', 'b'], read)


class TheDofus2FilesReadTheirOwnMarksTests(SimpleTestCase):

    def test_an_absent_record_is_null_under_either_mark(self):
        for mark in (struct.pack('>i', -1), b'\xaa\xaa\xaa\xaa'):
            with self.subTest(mark=mark):
                reader = SimpleNamespace(int32=lambda: struct.unpack('>i', mark)[0])
                self.assertIsNone(d2o._read_record(reader, {}))

    def test_a_missing_number_is_written_null_and_a_whole_one_loses_its_point(self):
        plain = client_data_dofus2._plain({'a': [1, float('nan'), 2.0, 2.5]})
        self.assertEqual('{"a": [1, null, 2, 2.5]}', json.dumps(plain))

    def test_a_language_file_gives_its_texts(self):
        def string(text):
            encoded = text.encode('utf-8')
            return struct.pack('>H', len(encoded)) + encoded
        strings = string('Épée') + string('épée')
        first, second = 4, 4 + len(string('Épée'))
        index = struct.pack('>i?ii', 9, True, first, second) + struct.pack('>i?i', 10, False, second)
        names = string('ui.ok') + struct.pack('>i', first)
        blob = (struct.pack('>i', 4 + len(strings)) + strings + struct.pack('>i', len(index)) + index
                + struct.pack('>i', len(names)) + names)
        self.assertEqual({9: 'Épée', 10: 'épée'}, client_data_dofus2.read_texts(blob))


def _d2p(files, link=None):
    def string(text):
        encoded = text.encode('utf-8')
        return struct.pack('>H', len(encoded)) + encoded
    data = index = b''
    for name, content in files.items():
        index += string(name) + struct.pack('>ii', len(data), len(content))
        data += content
    properties = string('link') + string(link) if link else b''
    start = 2 + len(data)
    return (b'\x02\x01' + data + index + properties
            + struct.pack('>6i', 2, len(data), start, len(files), start + len(index), 1 if link else 0))


class AnIconStaysInItsFolderTests(SimpleTestCase):

    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.root = Path(holder.name)
        self.folder = self.root / 'raw' / 'img'
        self.folder.mkdir(parents=True)

    def _written(self):
        return sorted(path.relative_to(self.root).as_posix() for path in self.root.rglob('*') if path.is_file())

    def test_a_dofus2_icon_is_written_in_the_folder_or_refused(self):
        client_data_dofus2._save_icons(self.folder, lambda name: _d2p({'12.png': b'x', 'readme.txt': b'x'}))
        self.assertEqual(['raw/img/12.png'], self._written())
        for name in ('../../out.png', str(self.root / 'out.png'), 'sub/out.png'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                client_data_dofus2._save_icons(self.folder, lambda _name, icon=name: _d2p({icon: b'x'}))
        self.assertEqual(['raw/img/12.png'], self._written())

    def test_a_bundle_icon_is_written_in_the_folder_or_refused(self):
        client_data._save_icons(self.folder, [('12', b'x')])
        for name in ('../../out', str(self.root / 'out')):
            with self.subTest(name=name), self.assertRaises(ValueError):
                client_data._save_icons(self.folder, [(name, b'x')])
        self.assertEqual(['raw/img/12.png'], self._written())

    def test_archives_that_name_each_other_are_read_once(self):
        fetch = mock.Mock(side_effect=[_d2p({}, 'bitmap0_1.d2p'), _d2p({}, 'bitmap0.d2p')])
        with self.assertRaises(ValueError):
            client_data_dofus2._save_icons(self.folder, fetch)
        self.assertEqual(['content/gfx/items/bitmap0.d2p', 'content/gfx/items/bitmap0_1.d2p'],
                         [call.args[0] for call in fetch.call_args_list])


class AnEffectOfTheClientReadsLikeOnTheItemPageTests(SimpleTestCase):

    def test_the_name_of_an_effect_is_its_line_without_the_numbers(self):
        cases = {'#1{{~1~2 to }}#2 Vitality': 'Vitality', '-#1{{~1~2 to -}}#2% Critical': '% Critical',
                 '#1{~1~2 to }#2 Strength': 'Strength', '+#1 Damage': 'Damage'}
        for template, name in cases.items():
            with self.subTest(template=template):
                self.assertEqual(name, client_items.effect_name(template))

    def test_a_taken_bonus_runs_from_its_highest_loss_to_its_lowest(self):
        cases = {(5, 10, False): (5, 10, 0), (7, 0, False): (7, 0, -1), (0, 0, False): (0, 0, -2),
                 (5, 10, True): (-10, -5, 0), (7, 0, True): (-7, 0, -1), (0, 10, True): (0, -10, 0)}
        for (low, high, taken), numbers in cases.items():
            with self.subTest(low=low, high=high, taken=taken):
                self.assertEqual(numbers, client_items.effect_numbers({'diceNum': low, 'diceSide': high}, taken))

    def test_a_spell_line_names_its_spell_in_the_wording_of_either_client(self):
        for template, line in (("Increases the #1 spell's maximum range by #3", "Increases the Pressure spell's maximum range by 2"),
                               ('#1: +#3 Maximum Range', 'Pressure: +2 Maximum Range')):
            with self.subTest(template=template), tempfile.TemporaryDirectory() as folder:
                texts = {'1': 'Pressure', '5': template}
                for name in ('item_types', 'items', 'item_sets', 'recipes'):
                    (Path(folder) / (name + '.json')).write_text('[]', encoding='utf-8')
                (Path(folder) / 'spells.json').write_text('[{"id": 13106, "nameId": 1}]', encoding='utf-8')
                (Path(folder) / 'effects.json').write_text('[{"id": 281, "descriptionId": 5, "category": 3}]', encoding='utf-8')
                for lang in client_items.LANGUAGES:
                    (Path(folder) / (lang + '.json')).write_text(json.dumps({'texts': texts}), encoding='utf-8')
                release = client_items.Release(Path(folder))
                row = release.effect({'effectId': 281, 'diceNum': 13106, 'diceSide': 0, 'value': 2})
                self.assertEqual(line, row['templated']['en'])

    def test_a_table_with_a_row_the_reader_cannot_file_stops_the_import(self):
        def table(keys):
            return {'objectsById': {'m_keys': {'Array': keys}, 'm_values': {'Array': [{'rid': key} for key in keys]}},
                    'references': {'RefIds': [{'rid': 1, 'data': {'id': 1}}]}}
        read = client_items.item_effect_texts._records
        self.assertEqual(({4: {'resultId': 4}}, {}), read([{'resultId': 4}], 'recipes.json', 'resultId'))
        self.assertEqual({1: {'id': 1}}, read(table([1]), 'items.json')[0])
        for rows, message in (([{'resultId': 4}, {'resultId': 5}], '2 of 2 rows'),
                              ([{'id': 1}, {'id': 1}, {'id': 2}], '1 of 3 rows'),
                              ([{'id': 1}, None], '1 of 2 rows'), (table([1, 2]), '1 of 2 rows')):
            with self.subTest(rows=rows), self.assertRaisesRegex(ValueError, 'items.json: %s' % message):
                read(rows, 'items.json')

    def test_the_item_map_holds_the_item_its_set_and_its_recipe(self):
        texts = {'1': 'Hat', '2': 'A hat', '3': 'Hats', '4': 'Set', '5': '#1{~1~2 to }#2 Vitality', '6': 'Wool'}
        raw = {
            'effects.json': [{'id': 125, 'descriptionId': 5, 'useInFight': True}],
            'item_types.json': [{'id': 16, 'nameId': 3, 'superTypeId': 10, 'categoryId': 1},
                                {'id': 99, 'nameId': 3, 'superTypeId': 1, 'categoryId': client_items.UNLISTED_CATEGORY}],
            'spells.json': [],
            'items.json': [self._item(1, 16, [{'effectId': 125, 'diceNum': 5, 'diceSide': 10, 'value': 0}, None], 7),
                           self._item(2, 99, [], -1)],
            'item_sets.json': [{'id': 7, 'nameId': 4, 'items': [1, 2], 'effects': [
                [], [{'effectId': 125, 'diceNum': 20, 'diceSide': 0, 'value': 0}]]}],
            'recipes.json': [{'resultId': 1, 'ingredientIds': [2], 'quantities': [3]}],
        }
        with tempfile.TemporaryDirectory() as folder:
            for name, rows in raw.items():
                (Path(folder) / name).write_text(json.dumps(rows), encoding='utf-8')
            for lang in client_items.LANGUAGES:
                (Path(folder) / (lang + '.json')).write_text(json.dumps({'texts': texts}), encoding='utf-8')
            mapped = client_items.map_release(Path(folder))
        [item] = mapped['MAPPED_ITEMS.json']
        self.assertEqual(('Hat', 'Set', 5, 10), (item['name']['fr'], item['parentSet']['name']['en'],
                                                 item['effects'][0]['min'], item['effects'][0]['max']))
        self.assertEqual('5 to 10 Vitality', item['effects'][0]['templated']['en'])
        [item_set] = mapped['MAPPED_SETS.json']
        self.assertEqual(([1, 2], 50, [], '20 Vitality'), (item_set['items'], item_set['level'], item_set['effects']['1'],
                                                           item_set['effects']['2'][0]['templated']['en']))
        self.assertEqual([{'result_id': 1, 'entries': [{'item_id': 2, 'quantity': 3}]}], mapped['MAPPED_RECIPES.json'])

    @staticmethod
    def _item(item_id, type_id, effects, set_id):
        return {'id': item_id, 'nameId': 1, 'descriptionId': 2, 'typeId': type_id, 'level': 50, 'iconId': 3,
                'realWeight': 1, 'criteria': '', 'itemSetId': set_id, 'possibleEffects': effects}
