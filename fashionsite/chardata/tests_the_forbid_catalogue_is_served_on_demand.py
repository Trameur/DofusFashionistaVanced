# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The forbid page carries only the build's own forbids, and the catalogue of names, sets and resources comes from a cacheable route."""

import gc
import json
import os
import pickle
import re
import shutil
import subprocess
import tempfile
import weakref
from unittest import mock

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase

from chardata import exclusions_view, resource_ban, turn_reach
from chardata.models import Char
from chardata.solution_view import RESERVED_PATH_WORDS
from fashionistapulp.game_versions import GAME_VERSIONS
from fashionistapulp import structure as structure_module
from fashionistapulp.structure import get_structure, invalidate_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta', 'dofus2', 'touch', 'retro')
LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
DETAILS_PAGE_CEILING = 240000
HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, 'templates', 'chardata', 'exclusions.html')
ROBOTS = os.path.join(HERE, 'templates', 'chardata', 'robots.txt')
NO_SUCH_ITEM = 987654321
GELANO, GELANO_OR_ROW = 2469, 990000001
# Read from the game data on 2026-12-04, the same in the five versions unless named.
KNOWN_DOORS = {'Gelano': (GELANO, 'Ring'), 'Crimson Dofus': (694, 'Dofus'),
               'Gobball Headgear': (2411, 'Hat')}
KNOWN_FRENCH_DOORS = {'Gelano': (GELANO, 'Ring'), 'Coiffe du Bouftou': (2411, 'Hat'),
                      'Anneau de Satisfaction': (841, 'Ring')}
GOBBALL_SET_START = ['Gobball Headgear', 'Gobball Cape', 'Gobball Hammer']
GOBBALL_SET_SIZE = {'dofus3': 8, 'beta': 8, 'dofus2': 7, 'touch': 7, 'retro': 7}
TOUCH_EMBLEM = ('Iop Seal: Power', 19017)


def _prefix(version, language='en'):
    version_prefix = GAME_VERSIONS[version].prefix
    return ('' if language == 'en' else '/' + language) + ('/' + version_prefix if version_prefix else '')


class _Forbid(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('forbidcat', 'fc@test.local', 'pw-forbid-cat-1')
        self.client.force_login(self.owner)

    def build(self, version, exclusions=()):
        set_current_game_version(version)
        return Char.objects.create(
            name='Forbid', char_name='forbid', char_class='Iop', char_build='build',
            level=200, minimum_stats=b'', minimum_crits=b'', stats_weight=b'',
            options=b'', inclusions=b'', exclusions=pickle.dumps(list(exclusions)),
            owner=self.owner, link_shared=False, game_version=version)

    def page(self, version, char, language='en'):
        return self.client.get('%s/project/%d/' % (_prefix(version, language), char.pk))

    def catalogue(self, version, language='en', query='?v=1.0'):
        return self.client.get('%s/forbidcatalogue/%s' % (_prefix(version, language), query))


class TheForbidPageCarriesNoCatalogueTests(_Forbid):

    def test_the_page_holds_no_catalogue_variable_in_any_version(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                html = self.page(version, self.build(version)).content.decode('utf-8')
                for name in ('all_items_json', 'all_items_names_json', 'sets_with_items_json',
                             'ids_by_plain_name_json', 'resource-picker'):
                    self.assertNotIn(name, html)
                self.assertNotIn('Crimson Pebble', html)
                structure = get_structure(version)
                names = [item.name for item in structure.get_unique_items_by_type_and_level('Weapon', 200)[:60]
                         if len(item.name) > 10]
                self.assertTrue(names)
                self.assertEqual([], [name for name in names if name in html])

    def test_the_page_weighs_nearly_the_same_in_every_version_and_under_the_ceiling(self):
        sizes = {version: len(self.page(version, self.build(version)).content) for version in VERSIONS}
        self.assertLess(max(sizes.values()), DETAILS_PAGE_CEILING, sizes)
        self.assertLess(max(sizes.values()) - min(sizes.values()), 20000, sizes)

    def test_a_stored_forbid_is_drawn_with_its_type_and_an_unknown_one_has_none(self):
        structure = get_structure('dofus3')
        hat = structure.get_unique_items_by_type_and_level('Hat', 200)[0]
        char = self.build('dofus3', [hat.id, NO_SUCH_ITEM])
        state = json.loads(self.page('dofus3', char).context['state'])['forbids']
        types = {entry['id']: entry['type'] for entry in state['items']}
        self.assertEqual('Hat', types[hat.id])
        self.assertIsNone(types[NO_SUCH_ITEM])

    def test_the_save_answer_carries_the_type_of_each_forbidden_piece(self):
        structure = get_structure('touch')
        emblem = structure.get_item_by_name('Iop Seal: Power')
        char = self.build('touch')
        saved = self.client.post('/touch/exclusionspost/%d/' % char.pk,
                                 {'exclusions': json.dumps([emblem.id]), 'resources': '[]'})
        self.assertEqual(200, saved.status_code)
        self.assertEqual([('Emblem', emblem.id)],
                         [(entry['type'], entry['id']) for entry in saved.json()['items']])


class TheCatalogueRouteAnswersWhatThePageHadTests(_Forbid):

    def expected(self, version, language):
        structure = get_structure(version)
        all_items = structure.get_all_unique_items_ids_with_type()
        forbiddable_id = exclusions_view._forbiddable_id_of(structure, all_items)
        doors = exclusions_view._one_door_per_piece(structure, language, forbiddable_id)
        by_name = structure.get_all_unique_items_ids_by_name(language)
        names = {name: None for name in structure.get_set_names(language)}
        names.update(doors)
        return {
            'items': {str(item_id): type_name for item_id, type_name in all_items.items()},
            'names': json.loads(json.dumps(names)),
            'plain_names': json.loads(json.dumps({
                name: [forbiddable_id(item_id) for item_id in item_ids]
                for name, item_ids in by_name.items() if name not in doors})),
            'sets': structure.get_complete_sets_list(language),
            'resources': json.loads(json.dumps(resource_ban.picker_index(version, language))),
        }

    def test_the_names_sets_and_resources_are_those_of_each_version_and_language(self):
        for version in VERSIONS:
            for language in LANGUAGES:
                with self.subTest(version=version, language=language):
                    answer = self.catalogue(version, language)
                    self.assertEqual(200, answer.status_code)
                    self.assertEqual(self.expected(version, language), json.loads(answer.content))

    def test_known_doors_and_sets_of_each_version_answer_their_fixed_ids(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                data = json.loads(self.catalogue(version).content)
                for name, (item_id, type_name) in KNOWN_DOORS.items():
                    self.assertEqual(item_id, data['names'][name], name)
                    self.assertEqual(type_name, data['items'][str(item_id)], name)
                self.assertIsNone(data['names']['Gobball Set'])
                pieces = data['sets']['Gobball Set']
                self.assertEqual(GOBBALL_SET_SIZE[version], len(pieces))
                if version != 'retro':
                    self.assertEqual(GOBBALL_SET_START, pieces[:3])
                french = json.loads(self.catalogue(version, 'fr').content)
                for name, (item_id, type_name) in KNOWN_FRENCH_DOORS.items():
                    self.assertEqual(item_id, french['names'][name], name)
                    self.assertEqual(type_name, french['items'][str(item_id)], name)
                self.assertEqual('Coiffe du Bouftou', french['sets']['Panoplie du Bouftou'][0])

    def test_the_gelano_or_row_has_no_door_of_its_own(self):
        data = json.loads(self.catalogue('dofus3').content)
        self.assertEqual(GELANO, data['names']['Gelano'])
        self.assertNotIn(str(GELANO_OR_ROW), data['items'])
        doors = [door if isinstance(door, list) else [door] for door in data['names'].values() if door is not None]
        self.assertNotIn(GELANO_OR_ROW, [item_id for door in doors for item_id in door])
        self.assertNotIn(GELANO_OR_ROW, [item_id for ids in data['plain_names'].values() for item_id in ids])

    def test_a_touch_emblem_is_its_own_door(self):
        name, item_id = TOUCH_EMBLEM
        data = json.loads(self.catalogue('touch').content)
        self.assertEqual(item_id, data['names'][name])
        self.assertEqual('Emblem', data['items'][str(item_id)])

    def test_gelano_is_one_door_and_a_touch_seal_is_a_piece_of_its_own_type(self):
        dofus3 = json.loads(self.catalogue('dofus3').content)
        self.assertIn(str(dofus3['names']['Gelano']), dofus3['items'])
        self.assertIsInstance(dofus3['names']['Gelano'], int)
        touch = json.loads(self.catalogue('touch').content)
        seal = get_structure('touch').get_item_by_name('Iop Seal: Power')
        self.assertEqual('Emblem', touch['items'][str(seal.id)])
        self.assertEqual(seal.id, touch['names'][seal.localized_names['en']])

    def test_a_set_name_has_no_door_and_lists_its_pieces(self):
        data = json.loads(self.catalogue('dofus3').content)
        set_name = next(iter(get_structure('dofus3').get_complete_sets_list('en')))
        self.assertIsNone(data['names'][set_name])
        self.assertTrue(data['sets'][set_name])


class TheCatalogueRouteIsCacheableAndWritesNothingTests(_Forbid):

    def test_the_answer_is_public_json_cached_for_an_hour(self):
        answer = self.catalogue('dofus3')
        self.assertEqual('application/json', answer['Content-Type'])
        control = {part.strip() for part in answer['Cache-Control'].split(',')}
        self.assertLessEqual({'public', 'max-age=3600'}, control)

    def test_a_second_call_is_served_from_the_structure_cache(self):
        self.catalogue('retro', 'fr')
        with mock.patch.object(exclusions_view, '_build_catalogue_body',
                               wraps=exclusions_view._build_catalogue_body) as build:
            self.assertEqual(200, self.catalogue('retro', 'fr').status_code)
        build.assert_not_called()

    def test_an_unprefixed_url_answers_english_whatever_the_cookie_or_header(self):
        english = self.catalogue('dofus3').content
        self.assertNotEqual(english, self.catalogue('dofus3', 'fr').content)
        self.client.cookies['django_language'] = 'fr'
        self.assertEqual(english, self.catalogue('dofus3').content)
        self.assertEqual(english, self.client.get('/forbidcatalogue/?v=1.0', HTTP_X_PAGE_LANGUAGE='fr',
                                                  HTTP_ACCEPT_LANGUAGE='fr').content)
        retro = self.catalogue('retro').content
        del self.client.cookies['django_language']
        self.assertEqual(retro, self.catalogue('retro').content)

    def test_a_page_read_in_french_on_an_unprefixed_url_points_at_the_french_route(self):
        char = self.build('dofus3')
        self.client.cookies['django_language'] = 'fr'
        html = self.page('dofus3', char).content.decode('utf-8')
        self.assertIn('"/fr/forbidcatalogue/"', html)
        self.assertNotIn('"/forbidcatalogue/"', html)


    def test_each_language_and_version_has_its_own_entry(self):
        english = self.catalogue('dofus3', 'en').content
        french = self.catalogue('dofus3', 'fr').content
        retro = self.catalogue('retro', 'en').content
        self.assertEqual(3, len({english, french, retro}))

    def test_the_route_writes_nothing_and_sets_no_cookie(self):
        self.client.logout()
        chars, users = Char.objects.count(), User.objects.count()
        answer = self.catalogue('dofus3')
        self.assertEqual(200, answer.status_code)
        self.assertEqual({}, dict(answer.cookies))
        self.assertEqual((chars, users), (Char.objects.count(), User.objects.count()))
        self.assertEqual(0, len(self.client.session.keys()))

    def test_a_visitor_without_a_build_can_read_it(self):
        self.client.logout()
        self.assertEqual(200, self.catalogue('touch', 'es').status_code)

    def test_a_bad_query_is_a_400_and_a_post_is_a_405(self):
        for query in ('', '?', '?v=', '?v=a&v=b', '?w=1.0', '?v=1.0&x=1', '?v=a%20b', '?v=%3Cb%3E',
                      '?v=' + 'a' * 41):
            with self.subTest(query=query):
                answer = self.catalogue('dofus3', query=query)
                self.assertEqual(400, answer.status_code)
                self.assertEqual('invalid', answer.json()['error'])
        self.assertEqual(405, self.client.post('/forbidcatalogue/?v=1.0').status_code)

    def test_robots_disallows_the_route_at_any_depth_and_the_word_is_reserved(self):
        with open(ROBOTS, encoding='utf-8') as handle:
            rules = handle.read().splitlines()
        self.assertIn('Disallow: /forbidcatalogue/', rules)
        self.assertIn('Disallow: /*/forbidcatalogue/', rules)
        self.assertIn('forbidcatalogue', RESERVED_PATH_WORDS)

    def test_the_page_points_at_the_route_of_its_version_and_language(self):
        char = self.build('retro')
        html = self.page('retro', char, 'fr').content.decode('utf-8')
        self.assertIn('/fr/retro/forbidcatalogue/', html)


class TheCatalogueDiesWithItsStructureTests(_Forbid):

    def test_a_new_structure_builds_its_own_catalogue_and_the_old_one_is_not_kept(self):
        self.assertFalse(hasattr(exclusions_view._catalogue_body, 'cache_info'))
        self.assertFalse(hasattr(exclusions_view._forbiddable_id_for, 'cache_info'))
        old = get_structure('touch')
        self.addCleanup(structure_module._structure_singletons.__setitem__, 'touch', old)
        self.catalogue('touch')
        self.assertTrue(exclusions_view._catalogue_bodies(old))

        invalidate_structure('touch')
        fresh = get_structure('touch')
        self.assertIsNot(old, fresh)
        self.assertEqual({}, exclusions_view._catalogue_bodies(fresh))
        self.assertEqual(200, self.catalogue('touch').status_code)
        self.assertEqual(200, self.page('touch', self.build('touch')).status_code)
        self.assertTrue(exclusions_view._catalogue_bodies(fresh))
        self.assertIsNot(exclusions_view._catalogue_bodies(old), exclusions_view._catalogue_bodies(fresh))

        gone = weakref.ref(fresh)
        # The details page also asks turn_reach, whose one-slot cache keeps the last structure until the next call.
        turn_reach._offered.pop('touch', None)
        invalidate_structure('touch')
        del fresh
        gc.collect()
        self.assertIsNone(gone())

    def test_a_structure_that_built_its_forbid_rows_still_pickles(self):
        structure = get_structure('dofus3')
        forbiddable_id = exclusions_view._forbiddable_id_for(structure)
        some_id = next(iter(structure.get_all_unique_items_ids_with_type()))
        copy = pickle.loads(pickle.dumps(structure))
        self.assertEqual(forbiddable_id(some_id), copy._forbiddable_id_cache(some_id))


_PAGE_STUB = r"""
var calls = [];
var mode = 'ok';
var catalogueUrl = '/forbidcatalogue/?v=1.0';
var catalogueLoaded = false;
var cataloguePending = null;
var forbidsWaiting = 0;
var allItems = {}, allItemsNames = {}, idsByPlainName = {}, allSets = {}, resourcePicker = {};
function fetch(url) {
    calls.push(url);
    if (mode === 'down') { return Promise.resolve({ok: false, status: 500}); }
    return Promise.resolve({ok: true, json: function () {
        return Promise.resolve({items: {'1': 'Hat'}, names: {'Crown': 1}, plain_names: {},
                                sets: {}, resources: {}});
    }});
}
function later(run) { setTimeout(run, 10); }
var dom = {}, clicks = [], pendingCalls = [];
var changesPendingStateEngine = false;
function setChangesPendingStateEngine(value) {
    changesPendingStateEngine = value;
    pendingCalls.push(value);
    $("#button-save").prop("disabled", !value);
    $("#button-discard-changes").prop("disabled", !value);
}
function gettext(text) { return text; }
function ngettext(one, many, count) { return count === 1 ? one : many; }
function interpolate(text) { return text; }
function $(selector) {
    var nodes = selector.split(/\s*,\s*/).map(function (one) {
        return dom[one] = dom[one] || {value: ''};
    });
    var wrapper = {
        val: function (value) {
            if (value === undefined) { return nodes[0].value; }
            nodes.forEach(function (node) { node.value = value; });
            return wrapper;
        },
        prop: function (key, value) {
            nodes.forEach(function (node) { node[key] = value; });
            return wrapper;
        },
        click: function (handler) { clicks.push(handler); return wrapper; }
    };
    ['text', 'empty', 'css', 'append', 'remove', 'attr', 'find'].forEach(function (name) {
        wrapper[name] = function () { return wrapper; };
    });
    return wrapper;
}
$.isArray = Array.isArray;
$.each = function (list, run) {
    Object.keys(list || {}).forEach(function (key) { run(key, list[key]); });
};
$.grep = function (list, keep) { return list.filter(keep); };
function report(extra) {
    console.log(JSON.stringify(Object.assign({calls: calls.length, loaded: catalogueLoaded}, extra)));
}
"""


class TheCatalogueIsFetchedOnlyWhenNeededTests(SimpleTestCase):

    def run_script(self, body, until=r'\n    function init\('):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        with open(TEMPLATE, encoding='utf-8') as handle:
            page = handle.read()
        functions = re.search(r'function loadCatalogue\(\).*?(?=%s)' % until, page, re.S).group(0)
        functions = re.sub(r'\{%.*?%\}', '', functions)
        source = '\n'.join([_PAGE_STUB, functions, body])
        with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf-8', delete=False) as handle:
            handle.write(source)
            name = handle.name
        try:
            done = subprocess.run([node, name], capture_output=True, text=True)
        finally:
            os.unlink(name)
        self.assertEqual(0, done.returncode, done.stderr[-800:])
        return json.loads(done.stdout)

    def test_nothing_is_fetched_until_something_asks(self):
        self.assertEqual({'calls': 0, 'loaded': False}, self.run_script("report({});"))

    def test_two_askers_share_one_fetch_and_a_loaded_catalogue_answers_at_once(self):
        self.assertEqual({'calls': 1, 'loaded': True, 'ran': ['a', 'b', 'c'], 'names': {'Crown': 1}},
                         self.run_script("""
            var ran = [];
            whenCatalogue(function () { ran.push('a'); });
            whenCatalogue(function () { ran.push('b'); });
            later(function () {
                whenCatalogue(function () { ran.push('c'); });
                report({ran: ran, names: allItemsNames});
            });"""))

    def test_a_failed_fetch_runs_the_failure_and_the_next_ask_tries_again(self):
        self.assertEqual({'calls': 2, 'loaded': True, 'ran': ['second'], 'failed': ['first']},
                         self.run_script("""
            var ran = [], failed = [];
            mode = 'down';
            whenCatalogue(function () { ran.push('first'); }, function () { failed.push('first'); });
            later(function () {
                mode = 'ok';
                whenCatalogue(function () { ran.push('second'); }, function () { failed.push('second'); });
                later(function () { report({ran: ran, failed: failed}); });
            });"""))

    def test_the_first_focus_of_either_search_box_starts_the_fetch(self):
        with open(TEMPLATE, encoding='utf-8') as handle:
            page = handle.read()
        self.assertIn('$("#input-item-to-forbid, #input-resource-to-forbid").one("focus"', page)
        self.assertEqual(1, page.count('fetch('))



    def run_page(self, body):
        return self.run_script(body, until=r'\n    \$\(document\)\.ready')

    def test_a_stored_forbid_is_removed_and_saved_with_the_catalogue_never_loaded(self):
        self.assertEqual({'calls': 0, 'loaded': False, 'posted': [], 'pending': [True]},
                         self.run_page("""
            init({items: [{id: 7, name: 'Crown', type: 'Hat'}], resources: []});
            clicks[0]();
            report({posted: JSON.parse(postData().exclusions), pending: pendingCalls});"""))

    def test_a_waiting_forbid_holds_the_buttons_and_keeps_what_was_typed_since(self):
        self.assertEqual({'calls': 1, 'loaded': True, 'held': [True] * 5, 'released': [False] * 3,
                          'posted': ['1'], 'input': 'Other'},
                         self.run_page("""
            init({items: [], resources: []});
            $('#input-item-to-forbid').val('Crown');
            onForbidButtonClick({preventDefault: function () {}});
            var buttons = ['#button-forbid', '#button-forbid-resource', '#button-save-and-tailor',
                           '#button-save', '#button-discard-changes'];
            var held = buttons.map(function (id) { return dom[id].disabled; });
            $('#input-item-to-forbid').val('Other');
            later(function () {
                report({held: held,
                        released: buttons.slice(0, 3).map(function (id) { return dom[id].disabled; }),
                        posted: JSON.parse(postData().exclusions),
                        input: dom['#input-item-to-forbid'].value});
            });"""))

    def test_a_forbid_clears_the_box_when_it_still_holds_the_name(self):
        self.assertEqual({'calls': 1, 'loaded': True, 'input': '', 'save': False},
                         self.run_page("""
            init({items: [], resources: []});
            $('#input-item-to-forbid').val('Crown');
            onForbidButtonClick({preventDefault: function () {}});
            later(function () {
                report({input: dom['#input-item-to-forbid'].value, save: dom['#button-save'].disabled});
            });"""))

    def test_a_failed_fetch_shows_the_note_until_a_later_success(self):
        self.assertEqual({'calls': 2, 'loaded': True, 'shown': False, 'forbid': False,
                          'hidden': True, 'input': 'Crown'},
                         self.run_page("""
            init({items: [], resources: []});
            mode = 'down';
            $('#input-item-to-forbid').val('Crown');
            onForbidButtonClick({preventDefault: function () {}});
            later(function () {
                var shown = dom['#catalogue-failed-note'].hidden;
                var forbid = dom['#button-forbid'].disabled;
                var input = dom['#input-item-to-forbid'].value;
                mode = 'ok';
                loadCatalogue().then(function () {
                    report({shown: shown, forbid: forbid, input: input,
                            hidden: dom['#catalogue-failed-note'].hidden});
                });
            });"""))
