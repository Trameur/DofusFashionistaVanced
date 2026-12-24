# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The list of a player's Wakfu builds says which ones a search runs for, and links its page."""

import datetime
import json
import re
import shutil
import subprocess

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from chardata.long_search import SOLVE, hold_lease
from chardata.models import LongSearch
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char

LINK = re.compile(r'<a class="?build-search-running\b[^>]*?\bhref="?([^" >]*)[^>]*>([^<]*)</a>')

HARNESS = """
var answers = %s, heard = {};
var lines = answers.map(function (state) {
    return {textContent: 'x', url: state, style: {},
            getAttribute: function () { return this.url; },
            removeAttribute: function () { this.url = null; }};
});
var document = {hidden: false,
    querySelectorAll: function () { return lines.filter(function (one) { return one.url; }); },
    addEventListener: function (name, done) { heard[name] = done; }};
var window = {addEventListener: function (name, done) { heard[name] = done; }};
var $ = {getJSON: function (url) {
    return {done: function (then) { then({state: url}); }};
}};
%s
document.hidden = true;
heard.visibilitychange();
if (lines.some(function (one) { return one.textContent !== 'x'; })) { throw 'asked while hidden'; }
document.hidden = false;
heard.visibilitychange();
console.log(JSON.stringify(lines.map(function (one) { return one.textContent; })));
"""


class MyWakfuBuildsSayWhichSearchRunsTests(ResultPageCase):

    def search(self, char, state=LongSearch.QUEUED, seen=None):
        now = timezone.now()
        return LongSearch.objects.create(
            char=char, level='standard', scale=1, visitor='v', state=state, kind=SOLVE,
            created=now, seen=seen or now, beat=now)

    def links(self, language='en'):
        response = self.client.get('/wakfu/loadprojects/', headers={'accept-language': language})
        self.assertEqual(200, response.status_code)
        return LINK.findall(response.content.decode('utf-8'))

    def test_a_queued_and_a_running_search_are_linked_on_their_own_build(self):
        hold_lease('any', 0)
        other, idle = make_char(self.owner), make_char(self.owner)
        self.search(self.char)
        self.search(other, LongSearch.RUNNING)
        self.search(idle, LongSearch.FOUND)
        self.assertEqual({'/wakfu/longsearch/%d/wait/' % one.pk for one in (self.char, other)},
                         {url for url, _text in self.links()})

    def test_it_is_said_in_every_language(self):
        hold_lease('any', 0)
        self.search(self.char)
        for language, text in (('en', 'Search running'), ('fr', 'Recherche en cours'),
                               ('es', 'Búsqueda en curso'), ('pt', 'Busca em andamento'),
                               ('de', 'Suche läuft')):
            self.assertEqual([text], [shown for _url, shown in self.links(language)], language)

    def test_back_on_the_page_an_ended_search_is_said_to_have_a_result(self):
        hold_lease('any', 0)
        search = self.search(self.char)
        page = self.client.get('/wakfu/loadprojects/').content.decode('utf-8')
        state = re.search(r'data-state-url="?([^" >]+)', page).group(1)
        self.assertEqual('queued', self.client.get(state).json()['state'])
        script = next(one for one in re.findall(r'(?s)<script[^>]*>(.*?)</script>', page)
                      if 'visibilitychange' in one)
        self.assertNotIn('setInterval', script)
        search.state = LongSearch.NO_SET
        search.save()
        answers = [self.client.get(state).json()['state'], 'queued', 'running', 'failed', 'changed']
        block = script[script.rindex('(function', 0, script.index('function checkSearches')):]
        block = block[:block.index('})();') + 5]
        self.assertEqual(['See the result', 'x', 'x', 'See the result', 'See the result'],
                         self.shown_after(block, answers))

    def shown_after(self, block, answers):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        run = subprocess.run([node, '-e', HARNESS % (json.dumps(answers), block)],
                             capture_output=True, text=True, encoding='utf-8', timeout=60)
        self.assertEqual('', run.stderr)
        return json.loads(run.stdout)

    def test_no_search_no_mention(self):
        self.assertEqual([], self.links())

    def test_a_search_no_worker_will_run_is_not_said_to_run(self):
        self.search(self.char, seen=timezone.now() - datetime.timedelta(days=1))
        self.assertEqual([], self.links())

    def test_the_searches_cost_the_same_reads_for_one_build_and_for_five(self):
        def reads():
            with CaptureQueriesContext(connection) as seen:
                self.links()
            return sum('longsearch' in one['sql'].lower() and one['sql'].startswith('SELECT')
                       for one in seen.captured_queries)
        hold_lease('any', 0)
        self.search(self.char)
        reads()
        one = reads()
        for _number in range(4):
            self.search(make_char(self.owner))
        self.assertEqual(one, reads())
        self.assertEqual(5, len(self.links()))
