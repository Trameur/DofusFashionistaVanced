from contextlib import closing
from pathlib import Path
import re
import sqlite3
import tempfile
from unittest import mock

from django.test import TestCase

import load_item_db as loader


class EquipmentImportTests(TestCase):
    def test_the_linux_command_leaves_the_transaction_to_the_dump(self):
        with tempfile.TemporaryDirectory() as folder:
            dump = Path(folder, 'items.dump')
            db = Path(folder, 'items.db')
            dump.write_text("BEGIN TRANSACTION;\nCREATE TABLE items(name);\n"
                            "INSERT INTO items VALUES('A;B');\nCOMMIT;\n", encoding='utf-8')

            def shell(command):
                if '| sqlite3 ' in command:
                    parts = re.findall(r'echo "([^"]*)"|cat ([^;]+);', command)
                    script = '\n'.join(text or Path(path).read_text(encoding='utf-8') for text, path in parts)
                    with closing(sqlite3.connect(db)) as conn:
                        conn.executescript(script)
                return 0

            with mock.patch.object(loader.platform, 'system', return_value='Linux'), \
                    mock.patch.object(loader.os, 'system', shell):
                loader._build_db_file(db, dump)
            with closing(sqlite3.connect(db)) as conn:
                self.assertEqual([('A;B',)], list(conn.execute('SELECT name FROM items')))
