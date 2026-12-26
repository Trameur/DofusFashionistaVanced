# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The picture cards of a Wakfu build: who gets one, what it says and what it costs."""

import datetime
import io
import os
import re
import shutil
import tempfile
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import override_settings
from django.utils import translation
from django.utils.translation import gettext
from PIL import Image

from chardata import build_card, build_card_view, wakfu_build_card, wakfu_solution
from chardata.models import Supporter, UserAlias
from chardata.solution import set_minimal_solution
from chardata.util import shared_build_path
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_solution_for_tests import ResultPageCase, make_solution, pieces
from fashionistapulp.structure import get_structure
from fashionistapulp.wakfu_slots import SOLVED_SLOTS, TWO_HANDED_FLAG

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')


class WakfuCardCase(ResultPageCase):

    def setUp(self):
        super().setUp()
        self.cards = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.cards, True)
        override = override_settings(BUILD_CARD_DIR=self.cards)
        override.enable()
        self.addCleanup(override.disable)
        budget = mock.patch.dict(build_card._budget, {'minute': None, 'count': 0})
        budget.start()
        self.addCleanup(budget.stop)
        self.char.link_shared = True
        self.char.save()

    def url(self, size='mini', language='en'):
        return '%scard-%s-%s.png' % (shared_build_path(self.char), size, language)

    def files(self):
        return [name for _folder, _folders, names in os.walk(self.cards)
                for name in names if name.endswith('.png')]

    def facts(self, **fields):
        stored = make_solution(self.char, **fields)
        return wakfu_build_card.card_facts(self.char, stored)


class AWakfuCardIsDrawnOnlyForASharedBuildTests(WakfuCardCase):

    def test_a_shared_build_gets_a_png_of_each_size(self):
        self.client.logout()
        for size, dimensions in build_card.SIZES.items():
            with self.subTest(size=size):
                response = self.client.get(self.url(size))
                self.assertEqual(200, response.status_code)
                self.assertEqual('image/png', response['Content-Type'])
                self.assertEqual(dimensions, Image.open(io.BytesIO(response.content)).size)

    def test_a_private_build_gets_a_404_even_for_its_owner_and_nothing_is_drawn(self):
        self.char.link_shared = False
        self.char.save()
        with mock.patch.object(build_card, 'render') as render:
            self.assertEqual(404, self.client.get(self.url()).status_code)
            self.client.logout()
            self.assertEqual(404, self.client.get(self.url()).status_code)
        render.assert_not_called()
        self.assertEqual([], self.files())

    def test_a_build_without_a_set_an_unknown_size_and_a_closed_wakfu_get_a_404(self):
        self.assertEqual(404, self.client.get(self.url('huge')).status_code)
        self.assertEqual(404, self.client.get(self.url('mini', 'xx')).status_code)
        self.assertEqual(404, self.client.get(self.url()[len('/wakfu'):]).status_code)
        with wakfu_flag(False):
            self.assertEqual(404, self.client.get(self.url()).status_code)
        set_minimal_solution(self.char, None)
        self.assertEqual(404, self.client.get(self.url()).status_code)

    def test_a_second_request_reads_the_disk(self):
        with mock.patch.object(build_card, 'render', wraps=build_card.render) as render:
            self.client.get(self.url())
            self.assertEqual(200, self.client.get(self.url()).status_code)
        self.assertEqual(1, render.call_count)
        self.assertEqual(1, len(self.files()))

    def test_a_spent_budget_answers_busy_before_the_set_is_read(self):
        with mock.patch.object(build_card, 'RENDERS_PER_MINUTE', 0), \
                mock.patch.object(wakfu_solution, 'read') as read:
            response = self.client.get(self.url())
        self.assertEqual(503, response.status_code)
        self.assertEqual('30', response['Retry-After'])
        read.assert_not_called()

    def test_a_new_name_or_new_game_data_gives_a_new_card(self):
        token = build_card.card_token(self.char)
        with mock.patch('chardata.data_versions.stored_data_version', return_value='9.9.9.9'):
            self.assertNotEqual(token, build_card.card_token(self.char))
        self.client.get(self.url())
        before = self.files()
        self.char.char_name = 'Cendre'
        self.char.save()
        self.client.get(self.url())
        self.assertEqual(1, len(self.files()))
        self.assertNotEqual(before, self.files())

    def test_the_end_of_the_share_deletes_the_cards(self):
        self.client.get(self.url())
        self.assertEqual(1, len(self.files()))
        self.assertEqual(200, self.client.post(self.path('hidesharinglink')).status_code)
        self.assertEqual([], self.files())
        self.assertEqual(404, self.client.get(self.url()).status_code)

    def test_an_address_kept_by_a_forum_follows_the_build_and_never_shows_a_lost_set(self):
        page = shared_build_path(self.char)
        kept = build_card_view.card_urls(self.char, *build_card_view.card_facts_for(self.char))
        first = {size: self.client.get(url).content for size, url in kept.items()}
        self.client.logout()

        def answers():
            return {size: self.client.get(url) for size, url in kept.items()}

        set_minimal_solution(self.char, make_solution(
            self.char, life=2718, item_per_slot=pieces(positions=('HEAD', 'NECK'))))
        for size, answer in answers().items():
            self.assertEqual(200, answer.status_code, size)
            self.assertEqual('public, no-cache', answer['Cache-Control'], size)
            self.assertNotEqual(first[size], b''.join(answer), size)
        found = bytes(self.char.minimal_solution)
        lost = ({'minimal_solution': b''}, {'link_shared': False}, {'deleted': True})
        for fields in lost:
            with self.subTest(fields=fields):
                self.char.minimal_solution, self.char.link_shared, self.char.deleted = (
                    found, True, False)
                self.char.save()
                self.assertEqual({200}, {one.status_code for one in answers().values()})
                for name, value in fields.items():
                    setattr(self.char, name, value)
                self.char.save()
                self.assertEqual({404}, {one.status_code for one in answers().values()})
                self.assertNotEqual(200, self.client.get(page).status_code)


class AWakfuCardSaysWhatThePageSaysTests(WakfuCardCase):

    def test_its_stats_have_the_names_and_the_figures_of_the_page_in_every_language(self):
        from chardata import wakfu_solution_page
        for language in LANGUAGES:
            with self.subTest(language=language), translation.override(language):
                facts = self.facts()
                page = wakfu_solution_page.build(
                    get_structure('wakfu'), make_solution(self.char), language)
                self.assertEqual([(one['name'], one['fight']) for one in page['headline']],
                                 [(one['label'], one['value']) for one in facts['core']])
                resists = next(group for group in page['stat_groups']
                               if group['rows'] and group['rows'][0]['key'].startswith('res_'))
                self.assertEqual([one['fight_percent'] for one in resists['rows']],
                                 [one['percent'] for one in facts['resists']])
                rows = {row['key']: row for group in page['stat_groups'] for row in group['rows']}
                for one in facts['masteries']:
                    self.assertEqual(rows[one['key']]['name'].strip('% '), one['label'])
                    self.assertEqual(rows[one['key']]['fight'], one['value'])

    def test_the_first_element_is_the_one_of_the_mastery_shown(self):
        facts = self.facts(elements=('air', 'water'),
                           totals={'dmg_water_percent': 300, 'dmg_air_percent': 20,
                                   'dmg_fire_percent': 900, 'melee_dmg': 80})
        self.assertEqual(['water', 'air'], [one['key'] for one in facts['elements']])
        self.assertEqual(['dmg_water_percent', 'melee_dmg'],
                         [one['key'] for one in facts['masteries']])

    def test_a_healer_shows_its_healing_and_a_mule_or_a_tank_no_figure(self):
        found = mock.Mock(goal='heal')
        with mock.patch('chardata.wakfu_page_turn.turn_of_set', return_value=found), \
                mock.patch('chardata.wakfu_page_turn.whole', return_value=777):
            self.assertEqual(('Best turn', 777), self._turn(preset='damage_melee_single'))
            self.assertEqual(('Healing done', 777), self._turn(preset='heal'))
            self.assertEqual(('', None), self._turn(preset='mule'))
            self.assertEqual(('', None), self._turn(preset='tank'))

    def _turn(self, **fields):
        facts = self.facts(**fields)
        return facts['best_turn_label'], facts['best_turn']

    def test_every_slot_is_drawn_but_the_hand_a_two_handed_weapon_takes(self):
        worn = pieces()
        shown = self.facts(item_per_slot=worn)['items']
        self.assertEqual(len(SOLVED_SLOTS), len(shown))
        self.assertEqual(len(worn), sum(one is not None for one in shown))
        weapon = next(item for item in get_structure('wakfu').get_available_items_list()
                      if TWO_HANDED_FLAG in (item.flags or ()))
        shown = self.facts(item_per_slot=dict(worn, FIRST_WEAPON=weapon.id))['items']
        self.assertEqual(len(SOLVED_SLOTS) - 1, len(shown))
        self.assertIn(weapon.rarity, [one['rarity'] for one in shown if one])
        self.assertEqual([7, 6], build_card.mini_rows(len(shown)))

    def test_it_names_the_alias_of_the_author_and_never_the_account(self):
        UserAlias.objects.update_or_create(user=self.owner, defaults={'alias': 'Lune Rousse'})
        Supporter.objects.create(user=self.owner, since=datetime.date(2026, 12, 1))
        shown = wakfu_build_card.card_facts(self.char, self.stored,
                                            *build_card_view.card_facts_for(self.char))
        self.assertEqual(('Lune Rousse', True), (shown['author'], shown['supporter']))
        self.assertNotIn(self.owner.username, repr(shown))

    def test_no_word_or_number_of_the_mini_is_too_small_to_read(self):
        for language in LANGUAGES:
            with self.subTest(language=language), translation.override(language):
                facts = self.facts(life=48765, preset='heal')
                words = [gettext(word) for word in ('Best turn', 'Damage', 'Heals', 'Armor')]
                facts['best_turn_word'] = max(
                    words, key=lambda word: build_card.text_width(word, 'semibold', 11))
                facts['best_turn'] = 69703
                facts['masteries'][0]['value'] = 3547
                sizes = []
                real = build_card.draw_text

                def spy(draw, x, baseline, text, face, size, *args, **kwargs):
                    sizes.append((size, face, text))
                    return real(draw, x, baseline, text, face, size, *args, **kwargs)
                with mock.patch.object(build_card, 'draw_text', side_effect=spy):
                    wakfu_build_card.draw_mini(facts)
                self.assertGreaterEqual(min(one for one in sizes if one[1] == 'num')[0], 13)
                self.assertGreaterEqual(min(sizes)[0], 10, min(sizes))
                self.assertIn(facts['best_turn_word'], [text for _size, _face, text in sizes])

    def test_long_texts_stay_inside_every_card(self):
        facts = self.facts()
        facts.update(name='W' * 200, author='W' * 200, class_name='W' * 60, supporter=True,
                     best_turn=1234567, best_turn_label='W' * 60, best_turn_word='W' * 60)
        real = build_card.draw_text
        for size, (width, height) in build_card.SIZES.items():
            ends = []

            def spy(draw, x, baseline, *args, **kwargs):
                ends.append((real(draw, x, baseline, *args, **kwargs), baseline))
                return ends[-1][0]
            with self.subTest(size=size), \
                    mock.patch.object(build_card, 'draw_text', side_effect=spy):
                wakfu_build_card.DRAWERS[size](facts)
                self.assertLessEqual(max(end for end, _baseline in ends), width)
                self.assertLessEqual(max(baseline for _end, baseline in ends), height - 5)


class TheWakfuPageOffersItsCardsTests(WakfuCardCase):

    def button(self, html):
        return re.search(r'<button[^>]*id="?build_card_toggle"?[^>]*>', html).group(0)

    def picture(self, html):
        [tag] = re.findall(r'<meta[^>]*property="?og:image\b(?!:)[^>]*>', html)
        return re.search(r'content="?([^">\s]*)', tag).group(1)

    def test_the_page_of_a_shared_build_offers_the_three_cards_and_its_picture(self):
        self.client.logout()
        html = self.text(shared_build_path(self.char))
        self.assertNotIn('hidden', self.button(html))
        for size in build_card.SIZES:
            self.assertIn('data-size="%s"' % size, html)
        image = self.picture(html)
        self.assertTrue(image.startswith('https://dofusfashionista.gg/wakfu/s/'), image)
        self.assertIn('/card-large-', image)
        self.assertEqual(200, self.client.get(image.split('.gg', 1)[1]).status_code)

    def test_opening_the_page_draws_nothing(self):
        self.text()
        self.text(shared_build_path(self.char))
        self.assertEqual([], self.files())

    def test_the_owner_of_a_private_build_sees_no_button_and_no_picture(self):
        self.char.link_shared = False
        self.char.save()
        html = self.text()
        self.assertIn('hidden', self.button(html))
        self.assertNotIn('/card-', self.picture(html))

    def test_a_stranger_gets_nothing_of_a_private_build(self):
        self.char.link_shared = False
        self.char.save()
        self.client.force_login(get_user_model().objects.create_user('stranger', password='x'))
        for path in (shared_build_path(self.char), self.path('solution')):
            html = self.client.get(path, follow=True).content.decode('utf-8', 'replace')
            self.assertNotIn('build_card_toggle', html)
            self.assertNotIn('card-large', html)
