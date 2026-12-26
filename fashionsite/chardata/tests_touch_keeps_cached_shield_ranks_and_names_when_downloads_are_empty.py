import contextlib
import io
from pathlib import Path
import tempfile
from unittest import mock

from django.test import TestCase

from update_data_touch import touch_channels
import download_touch_data as download


class TouchDownloadTests(TestCase):
    def check_empty(self, table, language):
        with tempfile.TemporaryDirectory() as folder:
            cached = Path(folder, '%s_%s.json' % (table, language))
            cached.write_bytes(b'{"7":{"value":3}}')
            errors = io.StringIO()

            def fetch(url, name, lang):
                return {} if lang == language else {'7': {'nameId': 'Spare'}}

            with mock.patch.object(download, 'fetch_table', fetch), \
                    mock.patch.object(download, 'served_languages', return_value={'fr', 'es'}), \
                    contextlib.redirect_stderr(errors):
                code = download.main(['--data-url', 'mirror', '--dest', folder, '--all-langs',
                                      '--channel', touch_channels.DEFAULT_CHANNEL, '--classes', table])
            self.assertEqual(1, code)
            self.assertIn(cached.name + ': empty table', errors.getvalue())
            self.assertEqual(b'{"7":{"value":3}}', cached.read_bytes())

    def test_an_empty_shield_table_keeps_the_ranks(self):
        self.check_empty('ShieldModelsLevels', 'fr')

    def test_an_empty_served_language_keeps_its_names(self):
        for table in ('Items', 'ItemSets', 'ItemTypes', 'Monsters', 'Recipes'):
            with self.subTest(table=table):
                self.check_empty(table, 'es')
