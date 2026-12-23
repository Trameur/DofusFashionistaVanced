# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A build's page and its card search their turn within the limits of the spells page: the page always opens, and says so when it has no figure."""
import re
import shutil
import tempfile
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache, caches
from django.test import Client, TestCase, override_settings

from chardata import build_card, page_turn, solver_slots, spell_combo, turn_limits
from chardata.encoded_char_id import encode_char_id
from chardata.models import RateCounter
from chardata.tests_the_character_tab_of_the_target_picker import _make_build
from fashionistapulp.structure import set_current_game_version

BROWSER = {'HTTP_USER_AGENT': 'Mozilla/5.0'}


class _ATurn(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        cache.clear()
        self.forget()
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        settings = override_settings(SOLVER_SLOTS=3, SOLVER_SLOT_DIR=folder)
        settings.enable()
        self.addCleanup(settings.disable)
        self.now, self.seconds, self.searches = 0.0, 0.1, 0
        real = spell_combo._search_best_turn

        def search(*args, **kwargs):
            self.searches += 1
            limit = turn_limits._here.limit
            if not limit.finishes and self.seconds > limit.left():
                self.now += limit.left()
                raise turn_limits.SearchStopped()
            self.now += self.seconds
            with turn_limits.until(3600):
                return real(*args, **kwargs)
        for target, name, fake in ((spell_combo, '_search_best_turn', search),
                                   *((module, 'cpu_clock', lambda: self.now)
                                     for module in (turn_limits, solver_slots))):
            patched = mock.patch.object(target, name, fake)
            patched.start()
            self.addCleanup(patched.stop)
        self.owner = User.objects.create_user('owner', 'o@x.test', 'pw-42-solid')
        self.build = _make_build(self.owner, 'dofus3', 'Set', 'Cra')
        self.build.link_shared = True
        self.build.save()
        self.shared = '/s/%s/%s/' % (self.build.char_name or 'shared', encode_char_id(self.build.pk))

    def forget(self):
        for name in ('fights', 'best_turn'):
            caches[name].clear()

    def hold_the_place(self):
        held = solver_slots._take_slot(1, 'fight')
        self.assertIsNotNone(held)
        self.addCleanup(solver_slots._release_slot, held)

    def spent(self):
        return dict(RateCounter.objects.filter(key__startswith='fight-ms-').values_list('key', 'count'))


class ThePageOfABuildTests(_ATurn):

    def page(self, url=None, client=None):
        page = (client or self.client).get(url or self.shared, **BROWSER)
        self.assertEqual(200, page.status_code)
        return page

    def assertNoFigure(self, page):
        self.assertIsNone(page.context['best_turn'])
        self.assertContains(page, str(page_turn.TURN_UNFINISHED), count=2)
        self.assertEqual(2, len(re.findall(r'<a [^>]*nofollow[^>]*>Try again</a>', page.content.decode())))

    def test_a_quick_turn_is_shown_and_counted_even_while_someone_else_searches(self):
        self.hold_the_place()
        page = self.page()
        self.assertGreater(page.context['best_turn'], 0)
        self.assertNotContains(page, str(page_turn.TURN_UNFINISHED))
        self.assertTrue(all(count >= 100 for count in self.spent().values()) and self.spent())

    def test_a_slow_turn_is_searched_to_its_end_in_the_place(self):
        self.seconds = 5
        self.assertGreater(self.page().context['best_turn'], 0)

    def test_a_slow_turn_without_a_place_opens_the_page_with_the_sentence(self):
        self.seconds = 5
        self.hold_the_place()
        self.assertNoFigure(self.page())

    def test_a_visitor_past_the_count_starts_no_search_and_still_reads_a_kept_turn(self):
        with mock.patch.object(solver_slots, 'FIGHT_CPU_MS_PER_CLIENT', 0):
            page = self.page()
            self.assertEqual(0, self.searches)
            self.assertNoFigure(page)
        self.page()
        with mock.patch.object(solver_slots, 'FIGHT_CPU_MS_PER_CLIENT', 0):
            self.assertGreater(self.page().context['best_turn'], 0)

    def test_the_build_and_spells_pages_fill_one_count(self):
        self.page()
        after_the_build = self.spent()
        self.forget()
        spells = self.client.get('/spells_linked/set/%s/' % encode_char_id(self.build.pk), **BROWSER)
        self.assertEqual(200, spells.status_code)
        after_both = self.spent()
        self.assertEqual(set(after_the_build), set(after_both))
        self.assertTrue(all(after_both[key] > count for key, count in after_the_build.items()))

    def test_a_robot_takes_no_place_and_still_reads_a_quick_turn(self):
        robot = {'HTTP_USER_AGENT': 'Googlebot/2.1'}
        self.assertGreater(self.client.get(self.shared, **robot).context['best_turn'], 0)
        self.forget()
        self.seconds = 5
        with mock.patch.object(solver_slots, '_take_slot', side_effect=AssertionError):
            self.assertNoFigure(self.client.get(self.shared, **robot))

    def fill_the_address(self, times):
        rows = RateCounter.objects.filter(key__startswith='fight-ms-address:')
        self.assertEqual(1, rows.update(count=times * solver_slots.FIGHT_CPU_MS_PER_CLIENT))

    def test_the_owner_reads_their_turn_while_the_place_and_the_address_are_taken_by_others(self):
        self.client.force_login(self.owner)
        self.seconds = 5
        self.hold_the_place()
        self.page('/solution/%d/' % self.build.pk)
        self.fill_the_address(1)
        for url in ('/solution/%d/' % self.build.pk, self.shared):
            self.forget()
            self.assertGreater(self.page(url).context['best_turn'], 0)
        self.forget()
        self.assertNoFigure(self.page(client=Client()))

    def test_the_owners_of_one_address_share_a_wider_count(self):
        self.client.force_login(self.owner)
        self.page()
        self.fill_the_address(page_turn.OWNERS_PER_ADDRESS)
        self.forget()
        self.assertNoFigure(self.page())

    def test_an_aimed_fight_that_was_not_searched_says_so(self):
        with mock.patch('chardata.solution_view.aim_report', side_effect=turn_limits.SearchStopped):
            page = self.page()
        self.assertGreater(page.context['best_turn'], 0)
        self.assertContains(page, 'Monster to fight')
        self.assertContains(page, str(page_turn.TURN_UNFINISHED), count=1)


class TheCardOfABuildTests(_ATurn):

    def setUp(self):
        super().setUp()
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        self.drawn = []
        real = build_card.card_facts

        def facts(char, solution, version, best_turn=None, *rest):
            self.drawn.append(best_turn)
            return real(char, solution, version, best_turn, *rest)
        for patched in (mock.patch.object(build_card, 'card_dir', lambda: folder),
                        mock.patch.object(build_card, 'card_facts', facts),
                        mock.patch.dict(build_card._budget, {'minute': None, 'count': 0})):
            patched.start()
            self.addCleanup(patched.stop)

    def card(self):
        card = self.client.get(self.shared + 'card-mini-en.png', **BROWSER)
        self.assertEqual((200, 'image/png'), (card.status_code, card['Content-Type']))
        b''.join(card)
        return card

    def test_a_card_without_its_figure_is_kept_a_minute_and_drawn_again(self):
        self.seconds = 5
        held = solver_slots._take_slot(1, 'fight')
        card = self.card()
        self.assertEqual([None], self.drawn)
        self.assertEqual('public, max-age=60, s-maxage=60', card['Cache-Control'])
        solver_slots._release_slot(held)
        self.assertNotIn('max-age=60,', self.card()['Cache-Control'])
        self.assertGreater(self.drawn[1], 0)
        self.card()
        self.assertEqual(2, len(self.drawn))

    def test_a_card_reads_the_turn_its_page_found(self):
        self.seconds = 5
        self.client.get(self.shared, **BROWSER)
        searches = self.searches
        self.hold_the_place()
        self.card()
        self.assertEqual(searches, self.searches)
        self.assertGreater(self.drawn[0], 0)

    def test_the_slow_turns_of_all_cards_share_a_count_no_reader_pays(self):
        self.seconds = 5
        self.card()
        self.assertEqual({'fight-ms-cards'}, set(self.spent()))
        self.assertGreaterEqual(self.spent()['fight-ms-cards'], 5000)
