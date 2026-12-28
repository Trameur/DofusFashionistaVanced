# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Wakfu lists preserve vote order and undo without extra queries per build."""

import json

from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext

from chardata.encoded_char_id import encode_char_id
from chardata.models import BuildVote, Char, InventoryFolder, InventoryItem, UserAlias
from chardata.proof import shown_proof
from chardata.shared_builds_view import _get_shared_build_meta
from chardata.solution import set_minimal_solution
from chardata.tests_a_deleted_build_can_be_brought_back import undo_form
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char, make_solution


class SharedCase(ResultPageCase):
    def shared(self, name):
        char = make_char(self.owner)
        char.link_shared, char.name, char.char_name = True, name, name
        char.save()
        set_minimal_solution(char, make_solution(char))
        return char


class VoteOrderTests(SharedCase):
    def test_the_most_voted_come_first_whatever_the_filter(self):
        chars = [self.shared(name) for name in ('Ash', 'Oak', 'Elm')]
        BuildVote.objects.create(user=self.owner, build=chars[0], vote_type='like')
        BuildVote.objects.create(user=self.owner, build=chars[1], vote_type='favorite')
        for asked in ('', '&role=damage_melee_single', '&min_level=100', '&hide_invalid=1'):
            for order, first in (('likes', 'Ash'), ('favorites', 'Oak')):
                with self.subTest(asked=asked, order=order):
                    page = self.client.get('/wakfu/sharedbuilds/?order_by=%s%s' % (order, asked))
                    shown = [one['char'].name for one in page.context['builds']]
                    self.assertEqual(3, len(shown))
                    self.assertEqual(first, shown[0])


class UndoTests(SharedCase):
    def test_a_removed_wakfu_build_comes_back_from_the_wakfu_list(self):
        self.char.name = self.char.char_name = 'Iop 200'
        self.char.save()
        self.client.post('/wakfu/deleteprojects/', {'projects': json.dumps([self.char.pk])})
        self.assertNotIn('undo-delete', self.text('/loadprojects/'))
        page = self.text('/wakfu/loadprojects/')
        self.assertIn('action="/wakfu/restoreprojects/"', page)
        self.assertIn('Deleted: Iop 110', page)
        self.assertRedirects(self.client.post('/wakfu/restoreprojects/', undo_form(self.client)),
                             '/wakfu/loadprojects/', fetch_redirect_response=False)
        self.char.refresh_from_db()
        self.assertFalse(self.char.deleted)

    def test_the_question_before_a_removal_does_not_say_it_is_final(self):
        self.assertNotIn('cannot be restored', self.text('/wakfu/loadprojects/'))


class ReadsOfAPageTests(SharedCase):
    def reads(self, path):
        cache.clear()
        with CaptureQueriesContext(connection) as queries:
            self.assertEqual(200, self.client.get(path).status_code)
        return len(queries)

    def test_one_more_build_costs_no_query(self):
        UserAlias.objects.update_or_create(user=self.owner, defaults={'alias': 'Aube'})
        self.shared('Ash')
        paths = ('/wakfu/user/Aube/', '/api/v1/shared-builds/?game_version=wakfu')
        for path in paths:
            self.reads(path)
        before = [self.reads(path) for path in paths]
        self.shared('Oak')
        self.shared('Elm')
        self.assertEqual(before, [self.reads(path) for path in paths])

    def test_a_folder_says_how_many_items_it_holds(self):
        folder = InventoryFolder.objects.create(user=self.owner, name='Bag', game_version='wakfu')
        for item_id in list(self.stored.item_per_slot.values())[:2]:
            InventoryItem.objects.create(folder=folder, item_id=item_id)
        page = self.client.get('/wakfu/inventory/')
        self.assertEqual([2], [one['count'] for one in page.context['folders']])


class ProofTests(SharedCase):
    def test_a_finished_wakfu_search_is_never_said_to_be_a_proof(self):
        char = self.shared('Ash')
        with self.assertNoLogs('chardata.proof'):
            self.assertEqual((False, None), shown_proof(char, make_solution(char)))
            self.assertEqual((None, None), shown_proof(char, make_solution(char, status=None)))
        self.assertIsNone(_get_shared_build_meta(char)['solver_proven'])
        self.assertNotIn('build-proof-badge"', self.text('/wakfu/sharedbuilds/'))
        said = self.client.get('/api/v1/shared-builds/%s/' % encode_char_id(char.pk)).json()
        self.assertIs(False, said['solver']['proven'])


class SignInTests(SharedCase):
    def test_a_signed_out_reader_gets_the_sign_in_page_of_their_language(self):
        self.client.logout()
        answer = self.client.get('/fr/wakfu/inventory/')
        self.assertEqual(302, answer.status_code)
        self.assertEqual('/fr/login_page/?next=/fr/wakfu/inventory/', answer['Location'])
        self.assertEqual(200, self.client.get(answer['Location']).status_code)
        self.assertEqual(1, Char.objects.count())
