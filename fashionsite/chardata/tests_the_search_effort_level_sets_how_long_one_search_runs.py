# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The search effort level, kept on the player's device, sets how long one search runs; Standard runs as before and nothing chains searches."""
import io
import json
import math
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
from chardata.search_effort import (DEFAULT_EFFORT, EFFORT_BY_KEY, EFFORT_LEVELS,
                                    EFFORT_STORAGE_KEY, chosen_level, effort_context,
                                    level_text, scale_of)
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
from fashionistapulp.lpproblem import TIME_LIMIT_SECONDS
from fashionistapulp.structure import set_current_game_version

SCRIPT = os.path.join(os.path.dirname(__file__), 'static', 'chardata', 'search_effort.js')

STANDARD_TEXT = ('Up to %(seconds)s seconds. If nobody is waiting, the search may run for up to '
                 '%(extra)s more seconds.')
HIGH_TEXT = ('One search of up to %(minutes)s min. These searches run one at a time, so yours '
             'may wait for its turn.')
MAX_TEXT = ('One search of up to %(minutes)s min, run one at a time. Often ends on the same set '
            'as a shorter search: meant for builds whose minimums are very hard to reach.')
WAKFU_MAX_TEXT = ('One search of up to %(minutes)s min, run one at a time. Mostly useful from level 200: '
                  'below, it usually ends on the same set as a shorter search.')
EFFORT_STRINGS = (
    'Search effort', 'Standard', 'High', 'Max', 'Your choice is kept on this device.',
    STANDARD_TEXT, 'One search of up to %(seconds)s s. Enough for most builds.', HIGH_TEXT, MAX_TEXT,
    WAKFU_MAX_TEXT,
    'Searches before yours: %%(ahead)s. They run one at a time.',
    'Keep this page open: your search starts when its turn comes.',
    'This search stopped before it ended. You can try again.',
    'Your build changed during this search, so its result was dropped. You can try again.',
)
GONE = (
    'Flash', 'Fast',
    'The search stops as soon as its set is within %(gap)s%% of the best on your criteria, '
    'or after %(seconds)s s per search. The build page tells you which.',
    'Looks for the best set on your criteria for up to %(seconds)s s per search. '
    'The build page tells you whether it was proven.',
    'Still searching: %%(elapsed)s s (at most %%(budget)s s)',
    'If a search finds no set, up to %(rounds)s searches in a row, %(seconds)s s each. '
    'Stops at the first set found.',
    'Can take several minutes: up to %(rounds)s searches in a row, %(seconds)s s each, '
    'stopping at the first set found. Mainly helps builds whose minimums are very hard to reach.',
    'Search {round} of {rounds}',
)
KEPT = (
    'Quick search: the solver stopped as soon as it knew this set is within %(gap)s%% of the best '
    'on your criteria. A better set may exist, so this is not a proof.',
    'Within %(gap)s%% of the best, not a proof',
)


class TheLevelsAndTheirScalesTests(SimpleTestCase):

    def test_standard_runs_the_usual_limit_high_twice_it_and_max_four_times(self):
        self.assertEqual([('standard', 1), ('high', 2), ('max', 4)],
                         [(level.key, level.scale) for level in EFFORT_LEVELS])
        self.assertEqual('standard', DEFAULT_EFFORT)

    def test_an_unknown_or_retired_key_runs_like_standard(self):
        for key in (None, '', 'flash', 'fast', 'MAX', 'ultra'):
            with self.subTest(key=key):
                self.assertEqual(1, scale_of(key))

    def test_the_level_a_request_runs_is_its_cookie_or_standard(self):
        for cookie, level in ((None, 'standard'), ('high', 'high'), ('max', 'max'),
                              ('flash', 'standard'), ('<script>', 'standard')):
            with self.subTest(cookie=cookie):
                request = RequestFactory().get('/')
                if cookie is not None:
                    request.COOKIES[EFFORT_STORAGE_KEY] = cookie
                self.assertEqual(level, chosen_level(request))

    def test_the_texts_derive_their_duration_from_the_solver_limit(self):
        from chardata.search_extension import EXTENSION_SECONDS
        with translation.override('en'):
            self.assertEqual(STANDARD_TEXT % {'seconds': TIME_LIMIT_SECONDS, 'extra': EXTENSION_SECONDS},
                             level_text(EFFORT_BY_KEY['standard']))
            for key, msgid in (('high', HIGH_TEXT), ('max', MAX_TEXT)):
                minutes = int(math.ceil(TIME_LIMIT_SECONDS * EFFORT_BY_KEY[key].scale / 60.0))
                self.assertEqual(msgid % {'minutes': minutes}, level_text(EFFORT_BY_KEY[key]))
            self.assertEqual(WAKFU_MAX_TEXT % {'minutes': 6}, level_text(EFFORT_BY_KEY['max'], 90, wakfu=True))

    def test_the_page_hands_the_script_its_key_and_default(self):
        context = effort_context()
        self.assertEqual(EFFORT_STORAGE_KEY, context['storage_key'])
        self.assertEqual(DEFAULT_EFFORT, context['default'])
        self.assertNotIn('rounds', context)


def slider_cookies(case, stored, pick=None, jar=''):
    """The cookies the slider writes when the setup page loads with stored in the device's storage, jar in its cookies, then pick chosen."""
    node = shutil.which('node')
    if node is None:
        case.skipTest('node is not installed')
    source = io.open(SCRIPT, encoding='utf-8').read()
    prelude = """
var local = %(local)s, cookies = [], submitted = [];
var window = {localStorage: {getItem: function(k) { return Object.prototype.hasOwnProperty.call(local, k) ? local[k] : null; },
                             setItem: function(k, v) { local[k] = String(v); }},
              location: {protocol: 'https:'}};
function step(index, key) {
    return {getAttribute: function(name) { return {'data-index': String(index), 'data-power': key}[name]; },
            classList: {toggle: function() {}}, textContent: key, addEventListener: function() {}};
}
var steps = [step(0, 'standard'), step(1, 'high'), step(2, 'max')];
var handlers = {};
var range = {value: '0', setAttribute: function() {}, focus: function() {},
             addEventListener: function(name, handler) { handlers[name] = handler; }};
var row = {getAttribute: function(name) { return name === 'data-storage-key' ? %(key)s : null; },
           querySelectorAll: function(selector) { return selector.indexOf('step') >= 0 ? steps : []; }};
var form = {requestSubmit: function() { submitted.push(1); }, getAttribute: function() { return '1'; }};
var document = {
    readyState: 'complete',
    getElementById: function(id) { return id === 'setup-power-row' ? row : (id === 'setup-power' ? range : null); },
    querySelector: function() { return form; }
};
Object.defineProperty(document, 'cookie', {set: function(value) { cookies.push(value); },
                                           get: function() { return %(jar)s; }});
""" % {'local': json.dumps({} if stored is None else {EFFORT_STORAGE_KEY: stored}),
       'key': json.dumps(EFFORT_STORAGE_KEY), 'jar': json.dumps(jar)}
    picked = '' if pick is None else "range.value = '%d'; handlers.change();\n" % pick
    program = (prelude + source + '\n' + picked
               + 'console.log(JSON.stringify({cookies: cookies, submitted: submitted}));\n')
    with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf-8', delete=False) as handle:
        handle.write(program)
        name = handle.name
    try:
        done = subprocess.run([node, name], capture_output=True, text=True, encoding='utf-8')
    finally:
        os.unlink(name)
    case.assertEqual(0, done.returncode, done.stderr[-800:])
    return json.loads(done.stdout)


class TheSliderSharesTheChoiceWithTheServerTests(SimpleTestCase):

    def test_node_accepts_the_file(self):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        done = subprocess.run([node, '--check', SCRIPT], capture_output=True, text=True)
        self.assertEqual(0, done.returncode, done.stderr[-800:])

    def test_a_stored_level_reaches_a_cookie_and_a_new_visitor_gets_none(self):
        for stored, level in (('standard', 'standard'), ('high', 'high'), ('max', 'max')):
            with self.subTest(stored=stored):
                cookie = slider_cookies(self, stored)['cookies'][-1]
                self.assertTrue(cookie.startswith('%s=%s; path=/;' % (EFFORT_STORAGE_KEY, level)))
                self.assertIn('SameSite=Lax', cookie)
        for stored in (None, 'nonsense'):
            with self.subTest(stored=stored):
                self.assertEqual([], slider_cookies(self, stored)['cookies'])

    def test_picking_a_level_writes_its_cookie(self):
        cookie = slider_cookies(self, None, pick=2)['cookies'][-1]
        self.assertTrue(cookie.startswith('%s=max; path=/; max-age=31536000;' % EFFORT_STORAGE_KEY))

    def test_a_cookie_left_without_a_stored_level_is_cleared(self):
        jar = 'other=1; %s=max' % EFFORT_STORAGE_KEY
        cookie = slider_cookies(self, None, jar=jar)['cookies'][-1]
        self.assertTrue(cookie.startswith('%s=; path=/; max-age=0;' % EFFORT_STORAGE_KEY))

    def test_no_page_submits_a_search_on_its_own(self):
        for stored in (None, 'high', 'max'):
            with self.subTest(stored=stored):
                self.assertEqual([], slider_cookies(self, stored)['submitted'])


class TheFailurePageNoLongerChainsTests(_StopMixin, TestCase):

    def form_of(self, page):
        forms = [found for found in _Page(page).find('form')
                 if found[0].get('class') == 'infeasible-again']
        self.assertEqual(1, len(forms))
        return forms[0][0]

    def test_a_stop_on_time_offers_search_again_without_a_chain(self):
        char = self.build()
        self.stop(char)
        page = self.page(char)
        form = self.form_of(page)
        self.assertNotIn('data-chain', form)
        self.assertNotIn('data-rounds', form)
        self.assertNotIn('chardata/search_effort.js', page)

    def test_search_again_still_starts_over_on_the_next_seed(self):
        char = self.build()
        clock = _Clock()
        pooled = _SeededModel(clock, 2)
        elastic = _ElasticModel(clock, _found_runs(2), [self.hat.id])
        self.client.cookies[EFFORT_STORAGE_KEY] = 'max'
        with self.solving(pooled, elastic):
            self.client.post('/searchagain/%d/' % char.pk)
            self.client.post('/searchagain/%d/' % char.pk)
        self.assertEqual([1, 2], pooled.seeds)
        self.assertEqual(2, self.entry(char)['attempt'])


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
        catalog = catalogue('fr', 'django')
        self.assertTrue(catalog.find('Your choice is kept on this device.').msgstr.startswith('Ton '))
        self.assertIn('tienne', catalog.find(HIGH_TEXT).msgstr)
        self.assertIn('Tu peux',
                      catalog.find('This search stopped before it ended. You can try again.').msgstr)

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
