import contextlib
import io
from pathlib import Path
import sys
import tempfile
from unittest import mock

from django.test import TestCase

from chardata.tests_retro_reads_the_lang_tree_its_client_names import Response, langs
import update_data_retro as pipeline


class RetroDownloadTests(TestCase):
    def test_a_missing_download_or_unreadable_swf_fails_with_the_old_json_in_place(self):
        for failure in ('network', 'parse', 'missing'):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as folder:
                old = Path(folder, 'itemstats_fr.json')
                old.write_bytes(b'{"old":1}')
                manifest = {'items': '7'} if failure == 'missing' else {'itemstats': '8'}
                response = Response(content=b'FWS' + bytes(5))
                error = OSError('offline') if failure == 'network' else None
                with mock.patch.object(langs, 'lang_root', return_value='mirror'), \
                        mock.patch.object(langs, 'fetch_manifest', return_value=manifest), \
                        mock.patch.object(langs.requests, 'get', return_value=response, side_effect=error), \
                        mock.patch.object(langs, 'parse_lang_swf', side_effect=ValueError('bad swf')):
                    self.assertEqual(1, langs.main(['--categories', 'itemstats', '--dest', folder]))
                self.assertEqual(b'{"old":1}', old.read_bytes())

    def test_neither_a_primary_nor_a_translation_failure_reaches_the_transform(self):
        for failure in ('lang/download-fr', 'lang/download-es'):
            seen = []

            def run(label, cmd, cwd=None):
                seen.append(label)
                return label != failure, []

            with self.subTest(failure=failure), mock.patch.object(pipeline, 'run_step', run), \
                    mock.patch.object(pipeline, 'export_lang_root', return_value='mirror'), \
                    mock.patch.object(sys, 'argv', ['pipeline']), contextlib.redirect_stdout(io.StringIO()), \
                    self.assertRaises(SystemExit) as stopped:
                pipeline.main()
            self.assertEqual(1, stopped.exception.code)
            self.assertIn(failure, seen)
            self.assertNotIn('items/transform', seen)
