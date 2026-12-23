# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A spells page that finds no CPU left for the defensive turn keeps the panel's place, and the address it names answers the panel the page would have shown, to whoever may read the page."""
import pickle
import re
from unittest import mock

from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.core.cache import cache, caches
from django.db import connection
from django.template.loader import render_to_string
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import translation

from chardata import defense_turn, spells_view, turn_limits
from chardata.encoded_char_id import encode_char_id
from chardata.html_minify import minify
from chardata.models import Char, RateCounter
from chardata.tests_a_defensive_turn_counts_only_what_lands_on_the_caster import HEAL, SHIELD, _begun, _entry
from fashionistapulp.modelresult import ModelResultMinimal

A_READER = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
            '(KHTML, like Gecko) Chrome/126.0 Safari/537.36')
LATER = dict(HEAL, apart='later')


def _a_build(owner, shared=True, deleted=False, version='dofus3'):
    input_ = {'options': {'ap_exo': False, 'mp_exo': False}, 'origin': 'generated', 'char_level': 200,
              'base_stats_by_attr': {'int': 300}, 'locked_equips': {}}
    return Char.objects.create(
        name='Invented', char_name='invented', char_class='Iop', char_build='build', level=200,
        minimum_stats=b'', minimum_crits=b'', stats_weight=b'', options=b'', inclusions=b'', exclusions=b'',
        minimal_solution=pickle.dumps(ModelResultMinimal({}, input_, {})), owner=owner, link_shared=shared,
        deleted=deleted, game_version=version)


def _panel_of(page):
    """The markup of the defensive panel in a page, up to the div that closes the two panels."""
    start = re.search(r'<div [^>]*id="best-defense"', page).start()
    depth = 0
    for tag in re.finditer(r'<div\b|</div>', page[start:]):
        depth += 1 if tag.group(0) == '<div' else -1
        if not depth:
            return page[start:start + tag.end()]
    raise AssertionError('the panel is not closed')


class _Pages(TestCase):

    def setUp(self):
        cache.clear()
        self._forget()
        self.addCleanup(self._forget)
        spent = mock.patch.object(turn_limits, 'PAGE_CPU_SECONDS', 0)
        spent.start()
        self.addCleanup(spent.stop)
        rows = {'Iop': _begun([_entry(1, [SHIELD], per_turn=1), _entry(2, [LATER])])}
        patch = mock.patch.object(defense_turn, 'defense_rows', return_value=rows)
        patch.start()
        self.addCleanup(patch.stop)
        self.owner = User.objects.create_user('sharer', 's@x.test', 'pw-42-solid')
        self.client.defaults['HTTP_USER_AGENT'] = A_READER

    def _forget(self):
        caches['best_turn'].clear()
        caches['fights'].clear()

    def _page(self, char, prefix='', **headers):
        return self.client.get('%s/spells_linked/invented/%s/' % (prefix, encode_char_id(char.pk)), **headers)

    def _address(self, page):
        return re.search(r'data-url="([^"]+)"', _panel_of(page.content.decode('utf-8'))).group(1)


class AMissingTurnLeavesThePlaceTests(_Pages):

    def test_a_missing_turn_runs_no_search_and_leaves_the_place_with_its_address(self):
        char = _a_build(self.owner)
        with mock.patch.object(defense_turn, 'best_defensive_turn') as search:
            page = self._page(char)
        search.assert_not_called()
        self.assertEqual('/best_defense_linked/%s/' % encode_char_id(char.pk), self._address(page))
        place = _panel_of(page.content.decode('utf-8'))
        self.assertIn('class="is-waiting"', place)
        self.assertIn('Loading...', place)
        self.assertNotIn('HP restored or shielded', place)
        self.assertNotIn('<img', place)

    def test_the_place_holds_as_many_listed_rows_as_the_panel(self):
        page = self._page(_a_build(self.owner))
        place = _panel_of(page.content.decode('utf-8'))
        panel = self.client.get(self._address(page)).json()['html']
        self.assertEqual(1, panel.count('Invented 2'))
        self.assertEqual(panel.count('Invented 2'), place.count('Invented 2'))

    def test_a_cached_turn_is_in_the_page_and_the_page_asks_for_nothing(self):
        char = _a_build(self.owner)
        self.client.get(self._address(self._page(char)))
        with mock.patch.object(defense_turn, 'best_defensive_turn') as search:
            page = self._page(char).content.decode('utf-8')
        search.assert_not_called()
        self.assertIn('HP restored or shielded', page)
        self.assertNotIn('is-waiting', _panel_of(page))
        self.assertNotIn('best_defense_linked', page)

    def test_the_page_and_its_fetch_search_the_turn_once(self):
        char = _a_build(self.owner)
        with mock.patch.object(defense_turn, 'best_defensive_turn',
                               side_effect=defense_turn.best_defensive_turn) as search:
            address = self._address(self._page(char))
            self.client.get(address)
            self.client.get(address)
            self._page(char)
        self.assertEqual(1, search.call_count)

    def test_a_retro_page_leaves_the_place_too_and_gets_its_panel_after(self):
        page = self._page(_a_build(self.owner, version='retro'), '/retro')
        self.assertIn('class="is-waiting"', _panel_of(page.content.decode('utf-8')))
        self.assertIn('HP restored', self.client.get(self._address(page)).json()['html'])


class TheAnswerIsThePanelOfThePageTests(_Pages):

    def test_the_answer_is_the_markup_of_the_page_in_every_language(self):
        for language, _name in settings.LANGUAGES:
            with self.subTest(language=language):
                self._forget()
                char = _a_build(self.owner)
                asked = {'HTTP_X_PAGE_LANGUAGE': language}
                answer = self.client.get(self._address(self._page(char, **asked)), **asked).json()['html']
                self.assertEqual(_panel_of(self._page(char, **asked).content.decode('utf-8')), _panel_of(minify(answer)))
                with translation.override(language):
                    self.assertIn(translation.gettext('Best defensive turn'), answer)
                    self.assertIn(translation.gettext('Lands later, not in the total above:'), answer)

    def test_the_address_carries_the_version_and_the_language_of_the_page(self):
        for prefix, version in (('/beta', 'beta'), ('/dofus2', 'dofus2'), ('/touch', 'touch'), ('/fr/dofus2', 'dofus2')):
            with self.subTest(prefix=prefix):
                self._forget()
                char = _a_build(self.owner, version=version)
                address = self._address(self._page(char, prefix))
                self.assertEqual('%s/best_defense_linked/%s/' % (prefix, encode_char_id(char.pk)), address)
                answer = self.client.get(address).json()['html']
                self.assertEqual(_panel_of(self._page(char, prefix).content.decode('utf-8')), _panel_of(minify(answer)))

    def test_a_search_that_fails_answers_an_empty_panel(self):
        address = self._address(self._page(_a_build(self.owner)))
        with mock.patch.object(defense_turn, 'best_defensive_turn', side_effect=ValueError), \
                self.assertLogs('chardata.spells_view', 'ERROR'):
            response = self.client.get(address)
        self.assertEqual((200, {'html': ''}), (response.status_code, response.json()))


class TheAnswerHasTheRulesOfThePageTests(_Pages):

    def _both(self, client, path):
        return [client.get(path % kind).status_code for kind in ('spells', 'best_defense')]

    def test_an_own_build_is_read_by_its_owner_and_an_admin_only(self):
        char = _a_build(self.owner, shared=False)
        path = '/%%s/%d/' % char.pk
        self.assertEqual([403, 403], self._both(self.client, path))
        User.objects.create_user('stranger', 't@x.test', 'pw-42-solid')
        User.objects.create_superuser('boss', 'b@x.test', 'pw-42-solid')
        for name, status in (('stranger', 403), ('sharer', 200), ('boss', 200)):
            with self.subTest(name=name):
                self.client.force_login(User.objects.get(username=name))
                self.assertEqual([status, status], self._both(self.client, path))
        self.client.force_login(self.owner)
        Char.objects.filter(pk=char.pk).update(deleted=True)
        self.assertEqual([403, 403], self._both(self.client, path))

    def test_a_shared_address_refuses_a_private_a_deleted_and_another_versions_build(self):
        for status, char in ((200, _a_build(self.owner)), (403, _a_build(self.owner, shared=False)),
                             (404, _a_build(self.owner, deleted=True)), (404, _a_build(self.owner, version='dofus2'))):
            with self.subTest(status=status, version=char.game_version):
                code = encode_char_id(char.pk)
                self.assertEqual(status, self._page(char).status_code)
                self.assertEqual(status, self.client.get('/best_defense_linked/%s/' % code).status_code)
        self.assertEqual(404, self.client.get('/best_defense_linked/nonsense/').status_code)

    def test_only_a_get_is_answered(self):
        char = _a_build(self.owner)
        self.client.force_login(self.owner)
        for path in ('/best_defense/%d/' % char.pk, '/best_defense_linked/%s/' % encode_char_id(char.pk)):
            for method in ('post', 'put', 'delete', 'head'):
                with self.subTest(path=path, method=method):
                    self.assertEqual(405, getattr(self.client, method)(path).status_code)

    def test_parameters_start_no_second_search(self):
        address = self._address(self._page(_a_build(self.owner)))
        with mock.patch.object(defense_turn, 'best_defensive_turn',
                               side_effect=defense_turn.best_defensive_turn) as search:
            for query in ('', '?ap=99', '?level=1&spell_levels={}', '?crit=1'):
                self.client.get(address + query)
        self.assertEqual(1, search.call_count)

    def test_a_robot_starts_no_search_and_reads_a_cached_turn(self):
        address = self._address(self._page(_a_build(self.owner)))
        with mock.patch.object(defense_turn, 'best_defensive_turn') as search:
            for agent in ('', 'python-requests/2.32', 'SomeBot/1.0 bot'):
                self.assertEqual('', self.client.get(address, HTTP_USER_AGENT=agent).json()['html'])
        search.assert_not_called()
        self.client.get(address)
        self.assertIn('Invented 1', self.client.get(address, HTTP_USER_AGENT='SomeBot/1.0 bot').json()['html'])

    def test_the_robots_rules_cover_both_addresses(self):
        rules = render_to_string('chardata/robots.txt')
        for word in ('best_defense', 'best_defense_linked'):
            self.assertIn('Disallow: /%s/' % word, rules)
            self.assertIn('Disallow: /*/%s/' % word, rules)

    def test_an_answer_is_not_stored_and_writes_no_session_and_no_row(self):
        address = self._address(self._page(_a_build(self.owner)))
        self.client.cookies.clear()
        before = Session.objects.count(), RateCounter.objects.count()
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(address)
        self.assertEqual({'SELECT'}, {query['sql'].split()[0] for query in queries.captured_queries})
        self.assertIn('no-store', response['Cache-Control'])
        self.assertNotIn(settings.SESSION_COOKIE_NAME, response.cookies)
        self.assertEqual(before, (Session.objects.count(), RateCounter.objects.count()))


class AWaitingPanelIsNeverCachedTests(_Pages):

    def test_a_page_that_waited_leaves_the_turn_to_be_searched(self):
        char = _a_build(self.owner)
        self._page(char)
        panel = spells_view._best_defense(char, spells_view.get_solution(char), 'dofus3')
        self.assertFalse(panel['waiting'])
        self.assertGreater(panel['total'], 0)
