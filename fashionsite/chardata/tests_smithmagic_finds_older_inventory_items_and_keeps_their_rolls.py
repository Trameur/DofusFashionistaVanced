import json
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase
from django.utils import timezone

from chardata import forgemagie_view
from chardata.models import InventoryFolder, InventoryItem
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script


class SmithmagicInventoryTests(TestCase):

    def test_updating_keeps_exos_until_the_player_removes_them_and_the_rolls_no_rune_changes(self):
        path = Path(__file__).parent / 'templates/chardata/forgemagie.html'
        source = path.read_text(encoding='utf-8')
        program = source[source.index('var currentItem ='):source.index('var searchTimer =')]
        program += source[source.index('function selectItem('):source.index('function refreshExoOptions(')]
        widgets = source.index('var invWidgets =')
        program += source[widgets:source.index('function invCsrf()', widgets)]
        program += source[source.index('function syncInvButtons()'):
                          source.index('itemCostInput.addEventListener', widgets)]
        result = run_script(self, """
var remove, session, sent = [], transWanted, transSuggested, searchInput = {}, t = {};
var workbench = {style: {}}, config = {inventoryUpdateUrl: 'update'};
function element() {
    return {dataset: {}, style: {}, appendChild() {}, setAttribute() {}, focus() {},
        addEventListener(event, fn) { this[event] = fn; }};
}
var rowsBody = element();
document.getElementById = element;
document.createElement = function(tag) {
    var node = element();
    if (tag === 'button') remove = node;
    return node;
};
function statInfo(key) { return key === 'locked' || key === 'odd' ? null : {tiers: [{}], density: 1}; }
function saveInv(change) { sent.push([change.data.id, JSON.parse(change.data.stats)]); }
function formatWeight() {}
function showTransHint() {}
function hideSearchResults() {}
function initSimForItem() {}
function loadInventoryFolders() {}
function dracoRefresh() {}
function dropSessionTarget() {}
var exoSelect = element();
function refreshExoOptions() {}
function recompute() {}
""" + program + """
var ring = {name: 'Mist', stats: [{key: 'power', value: 30}, {key: 'locked', value: 4}]};
selectItem(ring, {power: 17, locked: 2, step: 1}, 42);
invWidgets[0].update.click();
rows[0].current = 21;
rows[2].current = 2;
invWidgets[0].update.click();
remove.onclick();
invWidgets[0].update.click();
selectItem(ring, {power: 0}, 43);
invWidgets[0].update.click();
selectItem(ring, {power: 17, locked: 2, step: 1, odd: 3}, 44);
session = {rows: [{key: 'power', value: 25}, {key: 'step', value: 0}, {key: 'luck', value: 4}]};
invWidgets[1].update.click();
selectItem(ring, {power: 17, step: 1}, 45);
rows[0].current = 0;
rows[2].current = 0;
invWidgets[0].update.click();
session = {rows: [{key: 'power', value: 0, max: 30}, {key: 'step', value: 0, max: 0}]};
invWidgets[1].update.click();
return sent;
""")
        self.assertEqual([[42, {'power': 17, 'locked': 2, 'step': 1}],
                          [42, {'power': 21, 'locked': 2, 'step': 2}],
                          [42, {'power': 21, 'locked': 2}],
                          [43, {'power': 0}],
                          [44, {'locked': 2, 'power': 25, 'luck': 4, 'odd': 3}],
                          [45, {'power': 0}],
                          [45, {'power': 0}]], result)

    def test_the_twenty_newest_matches_can_all_be_older_than_three_hundred_other_items(self):
        user = User.objects.create_user('mist-reader')
        folder = InventoryFolder.objects.create(user=user, name='Mist')
        other = InventoryFolder.objects.create(user=user, name='Cloud', game_version='touch')
        InventoryItem.objects.bulk_create([
            InventoryItem(folder=folder, item_id=i) for i in range(1, 322)])
        for i in range(1, 22):
            folder.items.filter(item_id=i).update(added_time=timezone.now() - timedelta(days=i))
        InventoryItem.objects.create(folder=other, item_id=1)
        request = RequestFactory().get('/forgemagie/items/', {'inventory': '1', 'q': 'mist'})
        request.user = user
        request.game_version = 'dofus3'
        with (patch.object(forgemagie_view, 'get_structure') as structure,
              patch.object(forgemagie_view, '_item_payload') as payload):
            structure.return_value.get_item_by_id.side_effect = lambda i: SimpleNamespace(
                id=i, type=1, or_name='Mist' if i <= 21 else 'Cloud')
            structure.return_value.get_type_name_by_id.return_value = 'Ring'
            structure.return_value.get_item_name_in_language.return_value = 'Ring'
            payload.side_effect = lambda db, item, lang, name: {'id': item.id}
            items = json.loads(forgemagie_view.forgemagie_items(request).content)['items']
        self.assertEqual(list(range(1, 21)), [item['id'] for item in items])
