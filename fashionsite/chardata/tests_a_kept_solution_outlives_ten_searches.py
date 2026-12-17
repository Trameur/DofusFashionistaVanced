# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Starred solutions outlive new searches, three at most, and only their owner names or sees them."""
from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import connection
from django.test import Client, TestCase

from chardata import solution_history
from chardata import tests as history_tests
from chardata.encoded_char_id import encode_char_id
from chardata.models import Char, SolutionGeneration
from chardata.solution_history import record_solution_generation

SECRET = 'Xelor tank draft'


class _HistoryCase(TestCase):

    _build_char_with_items = history_tests.SolutionGenerationHistoryTests._build_char_with_items
    _base_input = staticmethod(history_tests.SolutionGenerationHistoryTests._base_input)

    def setUp(self):
        self.owner, self.char, self.hats = self._build_char_with_items()
        self.searches = 0
        self.client.force_login(self.owner)

    def search(self, times=1):
        from fashionistapulp.modelresult import ModelResultMinimal
        rows = []
        for _ in range(times):
            self.searches += 1
            rows.append(record_solution_generation(self.char, ModelResultMinimal(
                {'hat': self.hats[0].id}, self._base_input(), {'str': self.searches})))
        return rows

    def keep(self, generation, kept='true', client=None, prefix=''):
        return (client or self.client).post(
            '%s/keepgeneration/%d/%d/' % (prefix, generation.char_id, generation.pk), {'kept': kept})

    def rename(self, generation, name, client=None, prefix=''):
        return (client or self.client).post(
            '%s/namegeneration/%d/%d/' % (prefix, generation.char_id, generation.pk), {'name': name})

    def page(self, path=None):
        response = self.client.get(path or '/solution/%d/' % self.char.pk)
        self.assertEqual(200, response.status_code)
        return response

    def ids(self):
        return set(SolutionGeneration.objects.filter(char=self.char).values_list('id', flat=True))


class AKeptSolutionOutlivesNewSearchesTests(_HistoryCase):

    def test_a_kept_solution_survives_twelve_searches_beside_the_ten_recent_ones(self):
        kept, = self.search()
        self.assertEqual({'kept': True}, self.keep(kept).json())
        recent = self.search(12)
        self.assertEqual({kept.pk} | {row.pk for row in recent[-10:]}, self.ids())

    def test_the_page_lists_the_kept_solution_and_the_ten_recent_ones(self):
        kept, = self.search()
        self.keep(kept)
        self.search(12)
        entries = self.page().context['generation_history']
        self.assertEqual(11, len(entries))
        self.assertEqual([kept.pk], [entry['id'] for entry in entries if entry['kept']])

    def test_a_solution_no_longer_kept_stays_until_the_next_search_then_goes(self):
        kept, = self.search()
        self.keep(kept)
        self.search(10)
        self.assertEqual({'kept': False}, self.keep(kept, 'false').json())
        self.assertIn(kept.pk, self.ids())
        self.assertIn(kept.pk, [entry['id'] for entry in self.page().context['generation_history']])
        self.search()
        self.assertNotIn(kept.pk, self.ids())
        self.assertEqual(10, len(self.ids()))

    def test_a_search_finding_the_same_set_prunes_too(self):
        kept, = self.search()
        self.keep(kept)
        last = self.search(10)[-1]
        self.keep(kept, 'false')
        record_solution_generation(self.char, bytes(last.minimal_solution))
        self.assertNotIn(kept.pk, self.ids())

    def test_a_star_landing_while_the_old_rows_are_picked_is_respected(self):
        oldest = self.search(10)[0]
        manager = SolutionGeneration.objects
        filter_rows = manager.filter

        def star_then_filter(*args, **kwargs):
            if 'id__in' in kwargs:
                filter_rows(pk=oldest.pk).update(kept=True)
            return filter_rows(*args, **kwargs)

        with patch.object(manager, 'filter', side_effect=star_then_filter):
            self.search()
        self.assertIn(oldest.pk, self.ids())

    def test_renaming_alone_does_not_keep(self):
        named, = self.search()
        self.rename(named, SECRET)
        self.search(10)
        self.assertNotIn(named.pk, self.ids())


class AtMostThreeSolutionsAreKeptTests(_HistoryCase):

    def test_the_fourth_is_refused_with_a_message_until_one_is_let_go(self):
        rows = self.search(4)
        for row in rows[:3]:
            self.assertEqual(200, self.keep(row).status_code)
        refused = self.keep(rows[3])
        self.assertEqual(409, refused.status_code)
        self.assertIn('3', refused.json()['error'])
        self.assertFalse(SolutionGeneration.objects.get(pk=rows[3].pk).kept)
        self.keep(rows[0], 'false')
        self.assertEqual(200, self.keep(rows[3]).status_code)

    def test_keeping_a_kept_one_again_is_accepted_at_the_limit(self):
        rows = self.search(3)
        for row in rows:
            self.keep(row)
        self.assertEqual(200, self.keep(rows[0]).status_code)

    def test_the_count_is_taken_once_the_build_row_is_locked(self):
        rows = self.search(4)
        for row in rows[:2]:
            self.keep(row)
        lock = Char.objects.select_for_update

        def lock_after_the_other_request():
            SolutionGeneration.objects.filter(pk=rows[2].pk).update(kept=True)
            return lock()

        with patch.object(solution_history.Char.objects, 'select_for_update',
                          side_effect=lock_after_the_other_request) as locked:
            self.assertEqual(409, self.keep(rows[3]).status_code)
        locked.assert_called_once_with()

    def test_the_kept_ones_of_another_version_take_no_place(self):
        other = [SolutionGeneration.objects.create(char=self.char, game_version='beta', kept=True,
                                                   minimal_solution=b'x') for _ in range(3)]
        row, = self.search()
        self.assertEqual(200, self.keep(row).status_code)
        self.search(12)
        self.assertEqual(3, SolutionGeneration.objects.filter(
            pk__in=[generation.pk for generation in other]).count())

    def test_a_solution_of_another_version_is_not_found(self):
        other = SolutionGeneration.objects.create(char=self.char, game_version='beta',
                                                  minimal_solution=b'x')
        self.assertEqual(404, self.keep(other).status_code)
        self.assertEqual(404, self.rename(other, SECRET).status_code)
        self.assertEqual(404, self.keep(other, prefix='/beta').status_code)


class ASolutionNameTests(_HistoryCase):

    def test_a_name_replaces_the_default_label_and_an_empty_one_restores_it(self):
        row, = self.search()
        self.assertEqual({'name': SECRET}, self.rename(row, '  Xelor \n tank  draft ').json())
        self.assertContains(self.page(), SECRET)
        self.assertEqual({'name': ''}, self.rename(row, '   ').json())
        self.assertNotContains(self.page(), SECRET)

    def test_a_name_stops_at_sixty_characters(self):
        row, = self.search()
        self.assertEqual('a' * 60, self.rename(row, 'a' * 61).json()['name'])

    def test_a_name_with_html_is_shown_as_text(self):
        row, = self.search()
        self.rename(row, '<img src=x onerror=alert(1)>')
        page = self.page()
        self.assertNotContains(page, '<img src=x')
        self.assertContains(page, '&lt;img src=x onerror=alert(1)&gt;')


class OnlyTheOwnerSeesAndChangesNamesAndStarsTests(_HistoryCase):

    def setUp(self):
        super().setUp()
        self.row, = self.search()
        self.rename(self.row, SECRET)

    def assert_untouched(self):
        self.row.refresh_from_db()
        self.assertEqual((SECRET, False), (self.row.name, self.row.kept))

    def test_a_visitor_never_reads_a_name(self):
        visitor = Client()
        shared = visitor.get('/s/x/%s/' % encode_char_id(self.char.pk))
        self.assertEqual(200, shared.status_code)
        self.assertNotContains(shared, SECRET)
        self.assertNotContains(shared, 'solution-history-keep')
        snapshot = visitor.get('/solutiongeneration/%d/%d/' % (self.char.pk, self.row.pk))
        self.assertNotContains(snapshot, SECRET, status_code=403)

    def test_the_export_carries_no_name(self):
        export = self.client.get('/export/fashionista/%d/' % self.char.pk)
        self.assertEqual(200, export.status_code)
        self.assertNotIn(SECRET.encode(), export.content)

    def test_a_visitor_and_another_account_are_refused(self):
        stranger = Client()
        stranger.force_login(User.objects.create_user('passerby', 'passerby@test.local', 'pw-42-solid'))
        for client in (Client(), stranger):
            self.assertEqual(403, self.keep(self.row, client=client).status_code)
            self.assertEqual(403, self.rename(self.row, 'taken', client=client).status_code)
        self.assert_untouched()

    def test_a_solution_of_another_build_is_not_found(self):
        mine = Char.objects.create(
            name='Other', char_name='Other', char_class='Iop', char_build='', level=200,
            minimum_stats=b'', minimum_crits=b'', stats_weight=b'', options=b'', inclusions=b'',
            exclusions=b'', owner=self.owner, link_shared=False, game_version='dofus3')
        for action in ('keepgeneration', 'namegeneration'):
            answer = self.client.post('/%s/%d/%d/' % (action, mine.pk, self.row.pk),
                                      {'kept': 'true', 'name': 'taken'})
            self.assertEqual(404, answer.status_code)
        self.assert_untouched()

    def test_a_guest_owner_keeps_and_names_a_solution(self):
        Char.objects.filter(pk=self.char.pk).update(owner=None)
        guest = Client()
        guest.get('/')
        session = guest.session
        session['char_ids'] = {'dofus3': self.char.pk}
        session.save()
        guest.cookies['sessionid'] = session.session_key
        self.assertEqual({'kept': True}, self.keep(self.row, client=guest).json())
        self.assertEqual({'name': 'Mine'}, self.rename(self.row, 'Mine', client=guest).json())
        self.assertContains(guest.get('/solution/%d/' % self.char.pk), 'aria-pressed="true"')

    def test_a_get_or_a_post_without_a_token_writes_nothing(self):
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.owner)
        for action in ('keepgeneration', 'namegeneration'):
            url = '/%s/%d/%d/' % (action, self.char.pk, self.row.pk)
            self.assertEqual(405, self.client.get(url, {'kept': 'true', 'name': 'x'}).status_code)
            self.assertEqual(403, strict.post(url, {'kept': 'true', 'name': 'x'}).status_code)
        self.assert_untouched()


class ARowInsertedByThePreviousReleaseTests(_HistoryCase):

    def test_a_row_inserted_without_the_new_columns_takes_the_database_defaults(self):
        with connection.cursor() as cursor:
            cursor.execute(
                'INSERT INTO chardata_solutiongeneration '
                '(char_id, game_version, minimal_solution, created_time, data_version) '
                'VALUES (%s, %s, %s, %s, %s)',
                [self.char.pk, 'dofus3', b'x', '2026-01-01 00:00:00', ''])
        row = SolutionGeneration.objects.get(char=self.char)
        self.assertEqual((False, ''), (row.kept, row.name))
