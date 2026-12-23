# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The results of the inventory search and of the smithmagic search are reached with the arrow keys and picked with Enter."""
import json
import re
import shutil
import subprocess

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.models import InventoryFolder

STUBS = r"""
var picked = [], hidden = 0, document = {activeElement: null};
function node(name) {
    return {name: name, style: {}, focus: function () { document.activeElement = this; },
            click: function () { picked.push(name); }};
}
var rows = [node('one'), node('two')], searchInput = node('field'), searchResults = node('list');
searchResults.querySelectorAll = function () { return rows; };
function hideResults() { hidden += 1; }
var hideSearchResults = hideResults;
MOVE
function press(key) { moveInResults({key: key, preventDefault: function () {}}); return document.activeElement.name; }
searchInput.focus();
console.log(JSON.stringify([press('ArrowDown'), press('ArrowDown'), press('ArrowDown'), press('ArrowUp'),
                            press('Enter'), press('ArrowDown'), press('Escape'), picked, hidden]));
"""


class TheInventorySearchIsWalkedWithTheArrowKeysTests(TestCase):

    def test_down_up_enter_and_escape(self):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        player = User.objects.create_user('player', 'player@test.local', 'pw-42-solid')
        InventoryFolder.objects.create(user=player, name='Server')
        self.client.force_login(player)
        for path in ('/inventory/', '/forgemagie/'):
            with self.subTest(path=path):
                self._walk(node, path)

    def _walk(self, node, path):
        page = self.client.get(path).content.decode('utf-8')
        move = re.search(r'function moveInResults\(event\) \{.*?(?=\s*searchInput\.addEventListener)', page, re.S)
        done = subprocess.run([node, '-e', STUBS.replace('MOVE', move.group(0))],
                              capture_output=True, text=True)
        self.assertEqual('', done.stderr)
        self.assertEqual(['one', 'two', 'two', 'one', 'field', 'one', 'field', ['one'], 1],
                         json.loads(done.stdout))
