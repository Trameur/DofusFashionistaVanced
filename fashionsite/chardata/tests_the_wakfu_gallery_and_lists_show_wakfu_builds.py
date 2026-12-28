# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The gallery, the build list, the profile and the feed of Wakfu show the shared Wakfu builds."""

from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.utils import translation

from chardata.encoded_char_id import encode_char_id
from chardata.gallery_visibility import refusal_reason
from chardata.models import BuildComment, BuildTag, Char, UserFollow
from chardata.projects_view import COPY_SUFFIXES
from chardata.shared_builds_view import _get_shared_build_meta
from chardata.solution import set_minimal_solution
from chardata.wakfu_builds import class_label, display_name, filter_facts, gallery_facts, renamed
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char, make_solution
from fashionistapulp.structure import get_structure


class SharedWakfuCase(ResultPageCase):
    def setUp(self):
        super().setUp()
        self.char.link_shared = True
        self.char.name, self.char.char_name = 'Iop 110', ''
        self.char.save()

    def tank(self):
        char = make_char(self.owner, preset='tank')
        char.link_shared = True
        char.name = 'Mur'
        char.save()
        set_minimal_solution(char, make_solution(char, preset='tank'))
        return char


class GalleryTests(SharedWakfuCase):
    def test_a_shared_build_is_listed_with_its_link_its_role_and_its_figures(self):
        page = self.text('/wakfu/sharedbuilds/')
        self.assertIn('/wakfu/s/iop-110/%s/' % encode_char_id(self.char.id), page)
        self.assertIn('Iop 110', page)
        self.assertIn('Damage, Melee, Single target', page)
        self.assertIn('>2,000<', page)
        self.assertIn('max="245"', page)
        self.assertNotIn('check_str', page)

    def test_one_comment_is_counted_in_the_singular(self):
        for label in ('Comment', 'Comments'):
            BuildComment.objects.create(build=self.char, user=self.owner, content='Good')
            self.assertIn('<div class="stat-label">%s</div>' % label,
                          self.text('/wakfu/sharedbuilds/'))

    def test_no_build_of_dofus_is_listed_and_the_gallery_of_dofus_lists_none_of_wakfu(self):
        Char.objects.create(
            owner=self.owner, name='DofusOne', char_name='DofusOne', char_class='Iop',
            char_build='', level=110, minimum_stats=b'', minimum_crits=b'', stats_weight=b'',
            options=b'', inclusions=b'', exclusions=b'', minimal_solution=b'x',
            link_shared=True, game_version='dofus3')
        self.assertNotIn('DofusOne', self.text('/wakfu/sharedbuilds/'))
        self.assertNotIn(encode_char_id(self.char.id), self.text('/sharedbuilds/'))

    def test_the_role_filter_keeps_the_builds_of_that_role(self):
        self.tank()
        page = self.text('/wakfu/sharedbuilds/?role=tank')
        self.assertIn('>Mur<', page)
        self.assertNotIn('>Iop 110<', page)
        self.assertIn('>Iop 110<', self.text('/wakfu/sharedbuilds/?role=nothing'))

    def test_the_figures_of_a_card_take_the_thousands_mark_of_the_reader(self):
        for prefix, figure in (('/fr', r'2\s000'), ('/de', r'2\.000'), ('', '2,000')):
            self.assertRegex(self.text(prefix + '/wakfu/sharedbuilds/'), '>%s<' % figure)

    def test_a_card_shows_the_life_of_the_fight_and_says_so(self):
        stored = make_solution(self.char)
        self.assertNotEqual(stored.life, stored.sheet_life)
        facts = gallery_facts(self.char)
        shown = {one['key']: one['value'] for one in facts['compact_stats']}
        self.assertEqual('{:,}'.format(stored.life), shown['hp'])
        self.assertTrue(facts['stats_in_fight'])
        self.assertInHTML('<div class="build-compact-stat">Fight</div>',
                          self.client.get('/wakfu/sharedbuilds/').content.decode())

    def test_a_class_has_its_own_page(self):
        page = self.text('/wakfu/sharedbuilds/iop/')
        self.assertIn('>Iop 110<', page)
        self.assertEqual(302, self.client.get('/wakfu/sharedbuilds/cra/').status_code)

    def test_a_piece_the_database_lost_marks_the_build(self):
        self.stored.item_per_slot['HEAD'] = 999999999
        set_minimal_solution(self.char, self.stored)
        meta = _get_shared_build_meta(self.char)
        self.assertTrue(meta['has_missing_items'] and meta['is_invalid'])
        self.assertNotIn('>Iop 110<', self.text('/wakfu/sharedbuilds/?hide_invalid=1'))

    def test_the_filters_read_the_same_role_and_validity_as_the_card(self):
        self.tank()
        lost = self.tank()
        stored = make_solution(lost, preset='tank')
        stored.item_per_slot['HEAD'] = 999999999
        set_minimal_solution(lost, stored)
        empty = make_char(self.owner)
        for char in (self.char, lost, empty):
            card = _get_shared_build_meta(char)
            facts = filter_facts(char)
            self.assertEqual((card.get('role'), card['is_invalid']),
                             (facts.get('role'), facts['is_invalid']))
        self.assertTrue(filter_facts(lost)['is_invalid'])

    def test_a_piece_the_game_removed_is_invalid_for_the_filter_as_on_the_card(self):
        structure = get_structure('wakfu')
        gone = next(item.id for item in structure.items_list if item.removed)
        self.stored.item_per_slot['HEAD'] = gone
        set_minimal_solution(self.char, self.stored)
        self.assertTrue(_get_shared_build_meta(self.char)['is_invalid'])
        self.assertTrue(filter_facts(self.char)['is_invalid'])

    def test_the_list_tells_why_a_build_is_hidden_without_building_its_card(self):
        lost = self.tank()
        stored = make_solution(lost, preset='tank')
        stored.item_per_slot['HEAD'] = 999999999
        set_minimal_solution(lost, stored)
        unread = self.tank()
        Char.objects.filter(pk=unread.pk).update(minimal_solution=b'x')
        unread.refresh_from_db()
        with mock.patch('chardata.wakfu_builds.gallery_facts') as card:
            reasons = [refusal_reason(char) for char in (self.char, lost, unread)]
        card.assert_not_called()
        self.assertEqual([None, 'missing_items', 'no_solution'], reasons)

    def test_a_filter_builds_the_cards_of_its_page_only(self):
        self.tank()
        cache.clear()
        with mock.patch('chardata.wakfu_builds.gallery_facts', wraps=gallery_facts) as card:
            page = self.text('/wakfu/sharedbuilds/?role=tank')
        self.assertIn('>Mur<', page)
        self.assertIn('build-compact-stat-value', page)
        self.assertEqual(1, card.call_count)

    def test_the_gallery_answers_404_with_the_flag_off(self):
        with wakfu_flag(False):
            self.assertEqual(404, self.client.get('/wakfu/sharedbuilds/').status_code)

    def test_a_random_build_is_one_of_wakfu(self):
        answer = self.client.get('/wakfu/random/')
        self.assertIn('/wakfu/s/', answer['Location'])


class NameTests(TestCase):
    def test_a_name_the_site_made_up_follows_the_language_and_the_level(self):
        char = Char(game_version='wakfu', char_class='Sacrier', level=80, name='Sacrieur 110')
        with translation.override('es'):
            self.assertEqual('Sacrógrito 80', display_name(char))
        char.name = 'Sacrier 110 copy'
        with translation.override('fr'):
            self.assertEqual('Sacrieur 80 copie', display_name(char))
        char.name = 'Mon Sacrieur 110'
        self.assertEqual('Mon Sacrieur 110', display_name(char))
        char.name = ''
        with translation.override('en'):
            self.assertEqual('Sacrier 80', display_name(char))

    def test_a_copy_made_in_any_language_follows_the_language_and_the_level(self):
        for suffix in COPY_SUFFIXES.values():
            name = 'Sacrier 110' + suffix
            with self.subTest(name=name), translation.override('de'):
                char = Char(game_version='wakfu', char_class='Sacrier', level=80, name=name)
                self.assertEqual('%s 80 Kopie' % class_label('Sacrier'), display_name(char))
                self.assertEqual('%s 80%s' % (class_label('Sacrier'), suffix),
                                 renamed(name, 'Sacrier', 80))


class ListTests(SharedWakfuCase):
    def test_a_level_changed_without_a_search_leaves_every_page_at_the_level_of_the_set(self):
        self.client.post('/wakfu/follow/%d/' % self.owner.id)
        self.client.force_login(self.owner)
        self.char.level = 183
        self.char.save()
        for path in ('/wakfu/loadprojects/', '/wakfu/sharedbuilds/',
                     '/wakfu/spells/%d/' % self.char.id,
                     '/wakfu/user/wakfu_owner/', '/wakfu/solution/%d/' % self.char.id):
            with self.subTest(path=path):
                page = self.text(path)
                self.assertIn('Iop 110', page)
                for mark in ('Iop 183', '>183<', 'lvl 183', 'data-build-level="183"'):
                    self.assertNotIn(mark, page)

    def test_the_level_filter_of_the_gallery_reads_the_level_its_cards_show(self):
        self.char.level = 183
        self.char.save()
        for more in ('', '&hide_invalid=on'):
            for asked, there in (('min_level=110&max_level=110', True), ('min_level=111', False),
                                 ('max_level=109', False), ('min_level=183', False),
                                 ('min_level=abc', True)):
                with self.subTest(asked=asked + more):
                    page = self.text('/wakfu/sharedbuilds/?' + asked + more)
                    self.assertEqual(there, 'data-build-level="110"' in page)

    def test_the_list_shows_the_builds_of_wakfu_only_with_their_role(self):
        page = self.text('/wakfu/loadprojects/')
        self.assertIn('/wakfu/loadproject/%d/' % self.char.id, page)
        self.assertIn('Damage, Melee, Single target', page)
        self.assertNotIn('/loadproject/%d/' % self.char.id, self.text('/loadprojects/'))

    def test_opening_a_build_goes_to_its_set_or_to_its_choices(self):
        opened = self.client.get('/wakfu/loadproject/%d/' % self.char.id)
        self.assertEqual('/wakfu/solution/%d/' % self.char.id, opened['Location'])
        bare = make_char(self.owner)
        opened = self.client.get('/wakfu/loadproject/%d/' % bare.id)
        self.assertEqual('/wakfu/project/%d/' % bare.id, opened['Location'])

    def test_a_build_is_duplicated_then_deleted(self):
        answer = self.client.post('/wakfu/duplicateproject/', {'project_id': str(self.char.id)})
        self.assertEqual(b'ok', answer.content)
        copy = Char.objects.get(name='Iop 110 copy')
        self.assertEqual(('wakfu', False), (copy.game_version, copy.link_shared))
        self.assertEqual(self.char.minimal_solution, copy.minimal_solution)
        self.client.post('/wakfu/deleteprojects/', {'projects': '[%d]' % copy.id})
        copy.refresh_from_db()
        self.assertTrue(copy.deleted)

    def test_a_copy_link_followed_by_a_robot_copies_nothing(self):
        path = '/wakfu/duplicatesomeonesproject/%s/' % encode_char_id(self.char.id)
        before = Char.objects.count()
        self.assertEqual(302, self.client.get(path).status_code)
        self.assertEqual(before, Char.objects.count())
        self.client.post(path)
        self.assertEqual(before + 1, Char.objects.count())


class CommunityTests(SharedWakfuCase):
    def setUp(self):
        super().setUp()
        self.reader = get_user_model().objects.create_user('wakfu_reader', password='x')
        self.client.force_login(self.reader)

    def test_a_reader_votes_comments_tags_and_follows(self):
        voted = self.client.post('/wakfu/votebuild/%d/' % self.char.id,
                                 {'vote_type': 'like', 'action': 'add'})
        self.assertEqual(1, voted.json()['like_count'])
        said = self.client.post('/wakfu/postcomment/%d/' % self.char.id, {'content': 'Solide'})
        self.assertEqual(200, said.status_code)
        self.client.force_login(self.owner)
        self.client.post('/wakfu/addtag/%d/' % self.char.id, {'tag': 'donjon'})
        self.assertTrue(BuildTag.objects.filter(char=self.char).exists())
        page = self.text('/wakfu/sharedbuilds/?tag=donjon')
        self.assertIn('>Iop 110<', page)

    def test_the_feed_and_the_profile_list_the_builds_of_wakfu(self):
        self.client.post('/wakfu/follow/%d/' % self.owner.id)
        self.assertTrue(UserFollow.objects.filter(follower=self.reader).exists())
        link = '/wakfu/s/iop-110/%s/' % encode_char_id(self.char.id)
        self.assertIn(link, self.text('/wakfu/feed/'))
        self.assertIn(link, self.text('/wakfu/user/wakfu_owner/'))
        self.assertNotIn(link, self.text('/feed/'))

    def test_a_build_hidden_by_its_owner_leaves_every_public_page(self):
        self.client.post('/wakfu/follow/%d/' % self.owner.id)
        code = encode_char_id(self.char.id)
        pages = ('/wakfu/sharedbuilds/', '/wakfu/sharedbuilds/iop/', '/wakfu/feed/',
                 '/wakfu/user/wakfu_owner/', '/sitemap-pages.xml')
        for page in pages[:4]:
            self.assertIn(code, self.text(page), page)
        self.client.force_login(self.owner)
        self.assertIn('data-visibility-build', self.text('/wakfu/loadprojects/'))
        self.client.post('/wakfu/hidesharinglink/%d/' % self.char.id)
        self.client.force_login(self.reader)
        for page in pages:
            cache.clear()
            self.assertNotIn(code, self.client.get(page, follow=True).content.decode(), page)
        self.assertEqual(403, self.client.get('/wakfu/s/shared/%s/' % code).status_code)
        self.char.refresh_from_db()
        self.assertEqual((False, False), (self.char.link_shared, self.char.auto_publish))
