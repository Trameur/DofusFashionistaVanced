# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Two Wakfu builds are compared at the totals of their own pages, and only by who may read them."""

import json
import re
import shutil
import subprocess

from django.contrib.auth import get_user_model

from chardata import wakfu_solution, wakfu_solution_page
from chardata.encoded_char_id import encode_char_id
from chardata.models import Char
from chardata.solution import set_minimal_solution
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char, make_solution, pieces
from fashionistapulp.structure import get_structure


HARNESS = """
var heard = {}, nodes = {}, ticked = {value: 'fight'}, wire = {};
var page = {dataset: {figures: 'fight'},
    addEventListener: function (name, done) { heard[name] = done; },
    querySelector: function () { return ticked; }};
var document = {querySelector: function () { return page; }, getElementById: function (id) {
    nodes[id] = nodes[id] || {hidden: true, textContent: '',
        addEventListener: function (name, done) { heard.click = done; }};
    return nodes[id];
}};
var window = {addEventListener: function (name, done) { heard[name] = done; }};
var $ = {post: function () {
    var chain = {};
    ['done', 'fail', 'always'].forEach(function (name) {
        chain[name] = function (then) { wire[name] = then; return chain; };
    });
    return chain;
}};
%s
ticked = {value: 'sheet'};
if (heard.pageshow) { heard.pageshow({}); }
heard.click();
if (wire.fail) { wire.fail(%s); }
wire.always();
var failed = nodes['wakfu-compare-error'];
console.log(JSON.stringify({figures: page.dataset.figures, hidden: failed.hidden,
    said: failed.textContent, disabled: nodes['wakfu-compare-share'].disabled}));
"""


class CompareWakfuTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        self.other = make_char(self.owner, preset='tank')
        self.other.char_name = 'Mur'
        self.other.save()
        totals = dict(self.stored.totals, dmg_in_percent=17, res_in_percent=300)
        set_minimal_solution(self.other, make_solution(
            self.other, preset='tank', totals=totals, sheet_totals=totals,
            item_per_slot={'HEAD': pieces()['HEAD']}))
        self.both = '/wakfu/compare_sets/%d/%d' % (self.char.id, self.other.id)

    def choose(self, *links, prefix='/wakfu'):
        return self.client.post(prefix + '/choose_compare_sets_post/',
                                {'links': json.dumps(links)}).content.decode()

    def test_every_total_equals_the_one_of_the_result_page(self):
        answer = self.client.get(self.both)
        self.assertEqual(200, answer.status_code)
        structure = get_structure('wakfu')
        for index, char in enumerate((self.char, self.other)):
            page = wakfu_solution_page.build(structure, wakfu_solution.read(char), 'en')
            shown = {row['name']: row['cells'][index]
                     for group in answer.context['stat_groups'] for row in group['rows']
                     if row['cells'][index]}
            expected = {row['name']: row for group in page['stat_groups']
                        for row in group['rows']}
            self.assertEqual(expected, shown)
            self.assertGreater(len(shown), 8)

    def test_the_difference_is_the_second_build_minus_the_first(self):
        for group in self.client.get(self.both).context['stat_groups']:
            for row in group['rows']:
                first, second = (cell['fight'] if cell else 0 for cell in row['cells'])
                self.assertAlmostEqual(second - first, row['fight_difference'], 1)

    def test_a_reader_compares_shared_builds_and_no_private_one(self):
        shared = '/'.join('s' + encode_char_id(one.id) for one in (self.char, self.other))
        self.client.logout()
        self.assertEqual(404, self.client.get('/wakfu/compare_sets/' + shared).status_code)
        self.assertEqual(404, self.client.get(self.both).status_code)
        Char.objects.update(link_shared=True)
        page = self.text('/wakfu/compare_sets/' + shared)
        self.assertIn('/wakfu/s/', page)
        self.assertRegex(page, r'<meta[^>]*noindex[^>]*>')

    def test_a_reader_opens_a_compared_build_in_the_language_of_the_page(self):
        Char.objects.update(link_shared=True)
        self.client.logout()
        shared = '/'.join('s' + encode_char_id(one.id) for one in (self.char, self.other))
        page = self.text('/fr/wakfu/compare_sets/' + shared)
        for one in (self.char, self.other):
            link = re.search(r'<a href="([^"]*%s[^"]*)"' % encode_char_id(one.id), re.sub(
                r'(?s)^.*?<h1', '', page)).group(1)
            self.assertTrue(link.startswith('/fr/wakfu/s/'), link)
            self.assertEqual(200, self.client.get(link).status_code)

    def after_back_and_a_failed_share(self, language, answer={'status': 0}):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        page = self.text('/%s%s' % (language, self.both))
        script = next(one for one in re.findall(r'(?s)<script[^>]*>(.*?)</script>', page)
                      if 'wakfu-compare-share' in one)
        run = subprocess.run([node, '-e', HARNESS % (script, json.dumps(answer))], capture_output=True, text=True,
                             encoding='utf-8', timeout=60)
        self.assertEqual('', run.stderr)
        return json.loads(run.stdout)

    def test_a_share_that_fails_is_said_in_the_language_of_the_page(self):
        for language, text in (('fr', 'Recharge la page'), ('es', 'Recarga la p'),
                               ('pt', 'Recarregue a p'), ('de', 'Lade die Seite neu')):
            after = self.after_back_and_a_failed_share(language)
            self.assertFalse(after['hidden'], language)
            self.assertIn(text, after['said'])
            self.assertFalse(after['disabled'])

    def test_a_refused_share_is_told_in_the_language_of_the_page(self):
        path = '/fr/wakfu/get_compare_sharing_link/%d/g1' % self.char.id
        refusal = self.client.post(path)
        after = self.after_back_and_a_failed_share(
            'fr', {'status': refusal.status_code, 'responseText': refusal.content.decode()})
        self.assertEqual('Les solutions enregistrées ne peuvent pas être partagées directement.', after['said'])

    def test_back_on_the_page_the_table_shows_the_figures_ticked(self):
        self.assertEqual('sheet', self.after_back_and_a_failed_share('fr')['figures'])

    def test_the_owner_gets_a_link_to_share(self):
        answer = self.client.post('/wakfu/get_compare_sharing_link/%d/%d' % (
            self.char.id, self.other.id))
        self.assertIn('/wakfu/compare_sets/s%s' % encode_char_id(self.char.id),
                      answer.content.decode())
        self.other.refresh_from_db()
        self.assertTrue(self.other.link_shared)

    def test_the_picker_lists_the_builds_with_their_role_and_finds_one_by_name(self):
        page = self.text('/wakfu/choose_compare_sets/')
        self.assertIn('value="/wakfu/solution/%d/"' % self.other.id, page)
        self.assertIn('Tank', page)
        found = self.client.post('/wakfu/compare_set_search_proj_name/',
                                 {'name[term]': self.other.name[:3]}).json()
        self.assertIn(self.other.id, [one['idx'] for one in found])
        self.assertEqual(self.both, self.choose(
            '/wakfu/solution/%d/' % self.char.id, '/wakfu/solution/%d/' % self.other.id))

    def test_a_build_of_the_other_game_is_refused_with_the_reason(self):
        dofus = Char.objects.create(
            owner=self.owner, name='D', char_name='D', char_class='Iop', char_build='',
            level=110, minimum_stats=b'', minimum_crits=b'', stats_weight=b'', options=b'',
            inclusions=b'', exclusions=b'', link_shared=True, game_version='dofus3')
        for prefix in ('/wakfu', ''):
            said = self.choose('/wakfu/solution/%d/' % self.char.id,
                               '/solution/%d/' % dofus.id, prefix=prefix)
            self.assertIn('two different games', said)
        self.assertEqual(404, self.client.get(
            '/wakfu/compare_sets/%d/%d' % (self.char.id, dofus.id)).status_code)
        with wakfu_flag(False):
            self.assertNotIn('two different games', self.choose(
                '/s/x/%s/' % encode_char_id(self.char.id), '/solution/%d/' % dofus.id,
                prefix=''))

    def test_a_private_build_of_the_other_game_is_not_told_from_no_build(self):
        stranger = get_user_model().objects.create_user('stranger', password='x')
        dofus = Char.objects.create(
            owner=stranger, name='D', char_name='D', char_class='Iop', char_build='',
            level=110, minimum_stats=b'', minimum_crits=b'', stats_weight=b'', options=b'',
            inclusions=b'', exclusions=b'', link_shared=False, game_version='dofus3')
        for prefix, hidden in (('/wakfu', dofus.id), ('', make_char(stranger).id)):
            for link in ('/solution/%d/' % hidden, '/s/x/%s/' % encode_char_id(hidden)):
                with self.subTest(prefix=prefix, link=link):
                    self.assertEqual('Error: %s does not refer to a valid build' % link,
                                     self.choose(link, link, prefix=prefix))

    def test_the_share_button_leaves_out_the_build_the_page_left_out(self):
        stranger = get_user_model().objects.create_user('stranger', password='x')
        hidden = make_char(stranger)
        page = self.text('%s/%d' % (self.both, hidden.id))
        address = '/wakfu/get_compare_sharing_link/%d/%d' % (self.char.id, self.other.id)
        self.assertIn("'%s'" % address, page)
        self.assertEqual(200, self.client.post(address).status_code)
