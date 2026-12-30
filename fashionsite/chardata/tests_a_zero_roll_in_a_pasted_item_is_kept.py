# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The inventory reader keeps a pasted line at 0, as the roll editor does."""
import json
import os
import re
import shutil
import subprocess

from django.test import SimpleTestCase

PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates', 'chardata', 'inventory.html')
WORDS = {'force': 'str', 'vitalite': 'vit'}
LINES = ('0 Force', '+0 Force', '-0 Force', '12 Vitalite')


class AZeroRollInAPastedItemTests(SimpleTestCase):

    def test_the_inventory_reader_reads_a_zero(self):
        if not shutil.which('node'):
            self.skipTest('node is not installed')
        with open(PAGE, encoding='utf-8') as handle:
            page = handle.read()
        parts = [re.search(r'^( *)function %s\(.*?^\1\}' % name, page, re.S | re.M).group()
                 for name in ('ocrNormalize', 'parseStatLine')]
        script = '\n'.join(parts) + (
            '\nconsole.log(JSON.stringify(%s.map(function(line) {'
            ' var read = parseStatLine(line, %s); return [read.key, Object.is(read.value, -0), read.value];'
            ' })));' % (json.dumps(LINES), json.dumps(WORDS)))
        done = subprocess.run(['node', '-e', script], capture_output=True, text=True,
                              encoding='utf-8', timeout=60)
        self.assertEqual('', done.stderr)
        self.assertEqual([['str', False, 0]] * 3 + [['vit', False, 12]], json.loads(done.stdout))
