import json
import pickle
import re
from html.parser import HTMLParser

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase

from chardata.models import Char, InventoryFolder, InventoryItem
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script
from fashionistapulp.modelresult import ModelResultMinimal
from fashionistapulp.structure import get_structure


class Icons(HTMLParser):
    def __init__(self, html, item_id):
        super().__init__()
        self.item_id = str(item_id)
        self.icons = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == 'img' and fields.get('id') == self.item_id:
            self.icons.append(fields)


class ComparisonRollsTests(TestCase):
    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_user('NacreBleue')
        self.client.force_login(self.owner)
        self.hat = next(item for item in get_structure('dofus3').types[200]['Hat']
                        if not item.removed and item.ankama_id)

    def build(self, vitality):
        name = 'Nacre %s' % vitality
        folder = InventoryFolder.objects.create(user=self.owner, name=name, game_version='dofus3')
        InventoryItem.objects.create(folder=folder, item_id=self.hat.id, custom_stats=json.dumps({'vit': vitality}))
        return Char.objects.create(
            name=name, char_name=name, char_class='Iop', level=200, owner=self.owner,
            link_shared=False, game_version='dofus3',
            options=pickle.dumps({'inventory_mode': 'mixed', 'inventory_folder': folder.id}),
            minimal_solution=pickle.dumps(ModelResultMinimal(
                {'hat': self.hat.id}, {'options': {}, 'char_level': 200, 'base_stats_by_attr': {},
                                       'origin': 'generated', 'locked_equips': {}}, {})))

    def test_clicking_the_same_hat_in_two_columns_reads_100_then_117_vitality(self):
        left, right = self.build(100), self.build(117)
        page = self.client.get('/compare_sets/%d/%d/' % (left.pk, right.pk), HTTP_ACCEPT_LANGUAGE='en')
        self.assertEqual(200, page.status_code)
        html = page.content.decode()
        icons = Icons(html, self.hat.id).icons
        self.assertEqual(2, len(icons))
        for icon in icons:
            self.assertEqual('button', icon['role'])
            self.assertEqual('0', icon['tabindex'])
            self.assertTrue(icon.get('data-worn'))
        handler = re.search(r'function\s+openItemStats\s*\(\s*icon\s*\)\s*\{.*?\}\s*\}', html, re.S).group()
        shown = run_script(self, handler + """
var seen = [];
function populatePopUp(data) {
    seen.push(data.stats_lines.map(line => line.text).filter(text => text.includes('Vitality')));
}
for (const fields of %s) openItemStats({getAttribute: key => fields[key]});
openItemStats({getAttribute: () => ''});
return seen;
""" % json.dumps(icons))
        self.assertEqual([['100 Vitality'], ['117 Vitality']], shown)
