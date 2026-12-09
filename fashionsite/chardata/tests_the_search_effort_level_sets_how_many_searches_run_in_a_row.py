# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The search effort level, kept on the player's device, sets how many searches run in a row when one ends on time without a set; Standard runs one, as before."""
import io
import json
import os
import shutil
import subprocess
import tempfile

from django.contrib.auth.models import User
from django.test import RequestFactory, SimpleTestCase, TestCase
from django.utils import translation
from django.utils.translation import gettext

from chardata.char_blobs import read_char_blob
from chardata.create_project_view import create_project
from chardata.models import Char
from chardata.search_effort import (DEFAULT_EFFORT, EFFORT_LEVELS, EFFORT_STORAGE_KEY,
                                    effort_context, rounds_of)
from chardata.tests_a_build_with_no_set_is_shown_its_closest_set import _Clock, _ElasticModel
from chardata.tests_a_search_stopped_on_time_without_a_set_says_so import (
    _SeededModel, _StopMixin, _found_runs)
from chardata.tests_every_preset_keeps_its_weights_and_minimums import VERSIONS
from chardata.tests_the_hand_door_saves_no_minimum_as_the_setup_panel_says import one_element_box
from chardata.tests_the_setup_creation_doors_support import door_fields
from chardata.tests_the_setup_page_draws_the_live_weights_panel import _Page, setup_page
from chardata.tests_the_setup_panel_strings_are_translated_in_five_languages import (
    DASH, EMOJI, LANGUAGES, MARK, TRANSLATED, catalogue)
from chardata.tests_the_setup_preview_matches_the_build_the_door_creates import classes_of
from fashionistapulp.structure import set_current_game_version

SCRIPT = os.path.join(os.path.dirname(__file__), 'static', 'chardata', 'search_effort.js')

EFFORT_STRINGS = (
    'Search effort', 'Standard', 'High', 'Max', 'Your choice is kept on this device.',
    'One search of up to %(seconds)s s. Enough for most builds.',
    'If a search finds no set, up to %(rounds)s searches in a row, %(seconds)s s each. '
    'Stops at the first set found.',
    'Can take several minutes: up to %(rounds)s searches in a row, %(seconds)s s each, '
    'stopping at the first set found. Mainly helps builds whose minimums are very hard to reach.',
    'Search {round} of {rounds}',
)
GONE = (
    'Flash', 'Fast',
    'The search stops as soon as its set is within %(gap)s%% of the best on your criteria, '
    'or after %(seconds)s s per search. The build page tells you which.',
    'Looks for the best set on your criteria for up to %(seconds)s s per search. '
    'The build page tells you whether it was proven.',
    'Still searching: %%(elapsed)s s (at most %%(budget)s s)',
)
KEPT = (
    'Quick search: the solver stopped as soon as it knew this set is within %(gap)s%% of the best '
    'on your criteria. A better set may exist, so this is not a proof.',
    'Within %(gap)s%% of the best, not a proof',
)


class TheLevelsAndTheirRoundsTests(SimpleTestCase):

    def test_standard_runs_one_search_high_two_and_max_four(self):
        self.assertEqual([('standard', 1), ('high', 2), ('max', 4)],
                         [(level.key, level.rounds) for level in EFFORT_LEVELS])
        self.assertEqual('standard', DEFAULT_EFFORT)

    def test_an_unknown_or_retired_key_runs_one_search_like_standard(self):
        for key in (None, '', 'flash', 'fast', 'MAX', 'ultra'):
            with self.subTest(key=key):
                self.assertEqual(1, rounds_of(key))

    def test_the_page_hands_the_script_every_level_and_its_rounds(self):
        context = effort_context()
        self.assertEqual({'standard': 1, 'high': 2, 'max': 4}, json.loads(context['rounds']))
        self.assertEqual(EFFORT_STORAGE_KEY, context['storage_key'])
        self.assertEqual(DEFAULT_EFFORT, context['default'])


def chain(case, stored, attempts, chain_flag='1', shown=False):
    """The attempts submitted, or with shown the round lines put on the waiting screen, when the failure page loads once per attempt in one tab."""
    node = shutil.which('node')
    if node is None:
        case.skipTest('node is not installed')
    source = io.open(SCRIPT, encoding='utf-8').read()
    prelude = """
var local = %(local)s, session = {}, submitted = [], lines = [], pageAttempt = null, chainFlag = %(flag)s;
var heading = {parentNode: {insertBefore: function(line) { lines.push(line.textContent); }}, nextSibling: null};
function store(map) {
    return {getItem: function(k) { return Object.prototype.hasOwnProperty.call(map, k) ? map[k] : null; },
            setItem: function(k, v) { map[k] = String(v); }};
}
var window = {localStorage: store(local), sessionStorage: store(session)};
var form = {
    getAttribute: function(name) {
        return {'data-rounds': %(rounds)s, 'data-storage-key': %(key)s, 'data-default': 'standard',
                'data-attempt': String(pageAttempt), 'data-round-text': 'Search {round} of {rounds}',
                'action': '/searchagain/7/'}[name];
    },
    requestSubmit: function() { submitted.push(pageAttempt); }
};
var document = {
    readyState: 'complete',
    createElement: function() { return {setAttribute: function() {}}; },
    getElementById: function() { return null; },
    querySelector: function(selector) {
        if (selector.indexOf('form.infeasible-again') === 0) {
            return selector.indexOf('[data-chain="' + chainFlag + '"]') >= 0 ? form : null;
        }
        return selector === '.loading .tailoring' ? heading : null;
    }
};
""" % {'local': json.dumps({} if stored is None else {EFFORT_STORAGE_KEY: stored}),
       'flag': json.dumps(chain_flag), 'rounds': json.dumps(effort_context()['rounds']),
       'key': json.dumps(EFFORT_STORAGE_KEY)}
    loads = '\n'.join('pageAttempt = %d; (function() {\n%s\n})();' % (attempt, source)
                      for attempt in attempts)
    program = prelude + loads + '\nconsole.log(JSON.stringify(%s));\n' % ('lines' if shown else 'submitted')
    with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf-8', delete=False) as handle:
        handle.write(program)
        name = handle.name
    try:
        done = subprocess.run([node, name], capture_output=True, text=True, encoding='utf-8')
    finally:
        os.unlink(name)
    case.assertEqual(0, done.returncode, done.stderr[-800:])
    return json.loads(done.stdout)


class TheFailurePageChainsTheRoundsOfTheStoredLevelTests(SimpleTestCase):

    def test_node_accepts_the_file(self):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        done = subprocess.run([node, '--check', SCRIPT], capture_output=True, text=True)
        self.assertEqual(0, done.returncode, done.stderr[-800:])

    def test_a_new_visitor_and_standard_never_search_again_on_their_own(self):
        for stored in (None, 'standard', 'flash', 'nonsense'):
            with self.subTest(stored=stored):
                self.assertEqual([], chain(self, stored, [0, 1, 2, 3]))

    def test_high_runs_one_more_search_and_max_three_more(self):
        self.assertEqual([0], chain(self, 'high', [0, 1]))
        self.assertEqual([0, 1, 2], chain(self, 'max', [0, 1, 2, 3]))

    def test_the_waiting_screen_says_which_search_of_how_many_runs(self):
        self.assertEqual(['Search 2 of 2'], chain(self, 'high', [0, 1], shown=True))
        self.assertEqual(['Search 2 of 4', 'Search 3 of 4', 'Search 4 of 4'],
                         chain(self, 'max', [0, 1, 2, 3], shown=True))

    def test_a_search_again_pressed_after_the_chain_runs_one_search(self):
        self.assertEqual([0, 1, 2], chain(self, 'max', [0, 1, 2, 3, 4, 5]))

    def test_a_page_whose_attempt_did_not_move_stops_the_chain(self):
        self.assertEqual([0, 1], chain(self, 'max', [0, 1, 1, 1]))

    def test_a_fresh_solve_starts_a_new_chain(self):
        self.assertEqual([0, 1, 2, 0, 1, 2], chain(self, 'max', [0, 1, 2, 3, 0, 1, 2, 3]))

    def test_a_page_that_already_shows_a_set_meeting_every_minimum_never_chains(self):
        self.assertEqual([], chain(self, 'max', [0, 1], chain_flag='0'))


class TheFailurePageCarriesTheChainFactsTests(_StopMixin, TestCase):

    def form_of(self, page):
        forms = [found for found in _Page(page).find('form')
                 if found[0].get('class') == 'infeasible-again']
        self.assertEqual(1, len(forms))
        return forms[0][0]

    def test_a_stop_on_time_hands_the_script_its_attempt_rounds_and_key(self):
        char = self.build()
        self.stop(char)
        page = self.page(char)
        form = self.form_of(page)
        self.assertEqual(('1', '0', EFFORT_STORAGE_KEY, 'standard'),
                         (form['data-chain'], form['data-attempt'], form['data-storage-key'],
                          form['data-default']))
        self.assertEqual({'standard': 1, 'high': 2, 'max': 4}, json.loads(form['data-rounds']))
        self.assertIn('chardata/search_effort.js', page)

    def test_the_attempt_follows_each_search_again(self):
        char = self.build()
        clock = _Clock()
        pooled = _SeededModel(clock, 2)
        elastic = _ElasticModel(clock, _found_runs(2), [self.hat.id])
        with self.solving(pooled, elastic):
            self.client.get('/fashion/%d/' % char.pk)
            self.client.post('/searchagain/%d/' % char.pk)
        self.assertEqual([None, 1], pooled.seeds)
        self.assertEqual(str(self.entry(char)['attempt']),
                         self.form_of(self.page(char))['data-attempt'])
        self.assertEqual(1, self.entry(char)['attempt'])

    def test_the_round_line_reaches_the_page_in_its_language(self):
        char = self.build()
        self.stop(char)
        page = self.page(char, 'fr')
        with translation.override('fr'):
            line = gettext('Search {round} of {rounds}')
        self.assertEqual('Recherche {round} sur {rounds}', line)
        self.assertNotIn('Search {round}', page)
        self.assertEqual(line, self.form_of(page)['data-round-text'])


class TheSetupPageOffersTheLevelsTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')

    def test_every_version_and_language_draws_the_slider_on_standard_and_posts_nothing(self):
        for version in VERSIONS:
            for language in LANGUAGES:
                with self.subTest(version=version, language=language):
                    html, page = setup_page(self.client, version, language)
                    rows = page.find(id='setup-power-row')
                    self.assertEqual(1, len(rows))
                    row, ancestors = rows[0]
                    self.assertEqual(EFFORT_STORAGE_KEY, row['data-storage-key'])
                    self.assertEqual('standard', row['data-default'])
                    self.assertTrue(page.inside(ancestors, 'details', 'advanced-options'))
                    ranges = page.find('input', id='setup-power')
                    self.assertEqual(1, len(ranges))
                    self.assertNotIn('name', ranges[0][0])
                    self.assertEqual([], page.find('input', name='power'))
                    on = [a for a, _ in page.find('span') if 'setup-power-on' in a.get('class', '')]
                    self.assertEqual(['standard'], [a['data-power'] for a in on])
                    self.assertIn('chardata/search_effort.js', html)
                    with translation.override(language):
                        for msgid in ('Search effort', 'High',
                                      'Your choice is kept on this device.'):
                            self.assertIn(gettext(msgid), html)

    def test_a_form_posting_a_level_stores_nothing_on_the_build(self):
        owner = User.objects.create_user('effort-post', 'effort@test.local', 'pw-effort-post-6')
        set_current_game_version('dofus3')
        char_class = sorted(classes_of('dofus3'))[0]
        fields = dict(door_fields('optimize', char_class, 200, one_element_box('dofus3')),
                      power='max')
        request = RequestFactory().post('/', fields)
        request.user = owner
        request.game_version = 'dofus3'
        create_project(request)
        char = Char.objects.order_by('-id').first()
        options = read_char_blob(char.options, {}, 'options', char)
        self.assertNotIn('power', options)


class TheEffortStringsAreTranslatedTests(SimpleTestCase):

    def test_every_new_string_is_translated_with_its_placeholders(self):
        for lang in TRANSLATED:
            catalog = catalogue(lang, 'django')
            for msgid in EFFORT_STRINGS:
                with self.subTest(lang=lang, msgid=msgid[:40]):
                    entry = catalog.find(msgid)
                    self.assertIsNotNone(entry)
                    self.assertFalse(entry.obsolete)
                    self.assertNotIn('fuzzy', entry.flags)
                    self.assertTrue(entry.msgstr.strip())
                    self.assertEqual(sorted(MARK.findall(msgid)),
                                     sorted(MARK.findall(entry.msgstr)))
                    self.assertIsNone(DASH.search(entry.msgstr))
                    self.assertIsNone(EMOJI.search(entry.msgstr))
                    if '%(' in msgid:
                        self.assertIn('python-format', entry.flags)

    def test_french_speaks_to_the_player_with_tu(self):
        entry = catalogue('fr', 'django').find('Your choice is kept on this device.')
        self.assertTrue(entry.msgstr.startswith('Ton '))

    def test_no_catalogue_carries_a_retired_slider_string(self):
        for lang in LANGUAGES:
            catalog = catalogue(lang, 'django')
            for msgid in GONE:
                with self.subTest(lang=lang, msgid=msgid[:40]):
                    self.assertIsNone(catalog.find(msgid))

    def test_the_quick_search_lines_stay_translated_with_their_placeholders(self):
        for lang in TRANSLATED:
            catalog = catalogue(lang, 'django')
            for msgid in KEPT:
                with self.subTest(lang=lang, msgid=msgid[:40]):
                    entry = catalog.find(msgid)
                    self.assertIsNotNone(entry)
                    self.assertFalse(entry.obsolete)
                    self.assertTrue(entry.msgstr.strip())
                    self.assertNotEqual(msgid, entry.msgstr)
                    self.assertIn('python-format', entry.flags)
                    self.assertEqual(sorted(MARK.findall(msgid)), sorted(MARK.findall(entry.msgstr)))
