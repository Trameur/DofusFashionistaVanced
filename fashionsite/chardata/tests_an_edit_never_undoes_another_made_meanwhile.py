# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Two requests on one build at the same moment both keep their change: a swap, a lock, a deletion, a build hidden."""
import json
import pickle
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import Client, TestCase

from chardata import item_exchange, solution_view
from chardata import tests as history_tests
from chardata.fashion_action import _store_set
from chardata.lock_forbid import get_all_exclusions_ids, get_empty_slots, get_inclusions_dict
from chardata.models import Char, CharBaseStats, SolutionGeneration
from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.modelresult import ModelResultMinimal


class _TwoRequests(TestCase):

    _build_char_with_items = history_tests.SolutionGenerationHistoryTests._build_char_with_items
    _base_input = staticmethod(history_tests.SolutionGenerationHistoryTests._base_input)

    def setUp(self):
        self.owner, self.char, self.hats = self._build_char_with_items()
        self.client.force_login(self.owner)
        self.other_tab = Client()
        self.other_tab.force_login(self.owner)

    def post(self, client, name, **fields):
        answer = client.post('/%s/%d/' % (name, self.char.pk), fields)
        self.assertEqual(200, answer.status_code, name)

    def swap(self, client=None, hat=1):
        self.post(client or self.client, 'exchange', itemName=self.hats[hat].id, slot='hat')

    def during(self, module, name, other):
        """The other request runs whole at the first call of module.name, once the view holds its build."""
        real, pending = getattr(module, name), [other]

        def meanwhile(*args, **kwargs):
            if pending:
                pending.pop()()
            return real(*args, **kwargs)
        return patch.object(module, name, side_effect=meanwhile)

    def before_the_lock(self, other):
        """The other request ends while this one waits for the row of the build."""
        real, pending = Char.objects.select_for_update, [other]

        def wait(*args, **kwargs):
            if pending:
                pending.pop()()
            return real(*args, **kwargs)
        return patch.object(Char.objects, 'select_for_update', side_effect=wait)

    def worn_hat(self):
        self.char.refresh_from_db()
        return pickle.loads(bytes(self.char.minimal_solution)).item_per_slot['hat']


class AStaleBuildWritesOnlyWhatItChangedTests(_TwoRequests):

    def test_a_swap_keeps_a_lock_a_ban_and_an_empty_slot_set_meanwhile(self):
        def other():
            self.post(self.other_tab, 'setitemforbidden', slot='hat', equip=self.hats[2].name,
                      forbidden='true')
            self.post(self.other_tab, 'setslotlockempty', slot='boots', locked='true')
            self.post(self.other_tab, 'setitemlocked', slot='hat', equip=self.hats[0].name,
                      locked='true')
        with self.during(item_exchange, 'get_solution', other):
            self.swap()
        self.assertEqual(self.hats[1].id, self.worn_hat())
        self.assertEqual(self.hats[0].id, get_inclusions_dict(self.char)['hat'])
        self.assertIn(self.hats[2].id, get_all_exclusions_ids(self.char))
        self.assertEqual(['boots'], list(get_empty_slots(self.char)))

    def test_a_build_deleted_during_a_swap_stays_deleted(self):
        def other():
            self.other_tab.post('/deleteprojects/', {'projects': json.dumps([self.char.pk])})
        with self.during(item_exchange, 'get_solution', other):
            self.swap()
        self.char.refresh_from_db()
        self.assertTrue(self.char.deleted)

    def test_a_build_hidden_during_a_swap_stays_hidden(self):
        with self.during(item_exchange, 'get_solution', lambda: self.post(self.other_tab, 'hidesharinglink')):
            self.swap()
        self.char.refresh_from_db()
        self.assertFalse(self.char.link_shared)

    def test_a_build_published_while_it_is_being_hidden_ends_hidden(self):
        Char.objects.filter(pk=self.char.pk).update(link_shared=False, auto_publish=True)
        real = solution_view.get_char_or_raise

        def loaded_then_published(request, char_id):
            char = real(request, char_id)
            Char.objects.filter(pk=char_id).update(link_shared=True)
            return char
        with patch.object(solution_view, 'get_char_or_raise', side_effect=loaded_then_published):
            self.post(self.client, 'hidesharinglink')
        self.char.refresh_from_db()
        self.assertFalse(self.char.link_shared)
        self.assertFalse(self.char.auto_publish)

    def test_a_save_without_change_still_dates_the_build(self):
        before = self.char.modified_time
        Char.objects.get(pk=self.char.pk).save()
        self.char.refresh_from_db()
        self.assertGreater(self.char.modified_time, before)

    def test_a_copy_and_a_column_read_late_are_saved_whole(self):
        char = Char.objects.defer('options', 'name').get(pk=self.char.pk)
        char.options = b'changed'
        self.assertEqual('HistoryBuild', char.name)
        char.save()
        copy = Char.objects.get(pk=self.char.pk)
        self.assertEqual(b'changed', bytes(copy.options))
        copy.pk = None
        copy.save()
        self.assertNotEqual(self.char.pk, copy.pk)
        self.assertEqual(b'changed', bytes(Char.objects.get(pk=copy.pk).options))


class TheRowIsLockedBeforeItIsReadTests(_TwoRequests):

    def test_two_locks_clicked_at_once_both_stay(self):
        def other():
            self.post(self.other_tab, 'setitemforbidden', slot='hat', equip=self.hats[2].name,
                      forbidden='true')
        with self.before_the_lock(other):
            self.post(self.client, 'setitemforbidden', slot='hat', equip=self.hats[3].name,
                      forbidden='true')
        self.char.refresh_from_db()
        self.assertLessEqual({self.hats[2].id, self.hats[3].id}, set(get_all_exclusions_ids(self.char)))

    def test_every_edit_of_what_a_build_already_holds_locks_its_row_first(self):
        edits = ('exchange', 'remove', 'setitemlocked', 'setitemforbidden', 'setslotlockempty',
                 'setpieceadditions', 'setweaponforge', 'exclusionspost', 'exclusionsreset', 'inclusionspost',
                 'setitemstatoverride', 'optionspost', 'minstatspost', 'statspost', 'weightsminspost',
                 'wizardpost', 'saveproject')
        stranger = Client()
        for edit in edits:
            with self.subTest(edit=edit), patch.object(
                    Char.objects, 'select_for_update', wraps=Char.objects.select_for_update) as locked:
                stranger.post('/%s/%d/' % (edit, self.char.pk))
                self.assertEqual(1, locked.call_count)

    def test_a_search_keeps_the_points_entered_by_hand_while_it_ran(self):
        searching = Char.objects.get(pk=self.char.pk)
        Char.objects.filter(pk=self.char.pk).update(allow_points_distribution=False)
        points = CharBaseStats.objects.create(char=self.char, stat=STATS_NAMES[0][0], total_value=83)
        _store_set(searching, {key: 0 for _name, key in STATS_NAMES},
                   ModelResultMinimal({'hat': self.hats[2].id}, self._base_input(), {}))
        points.refresh_from_db()
        self.assertEqual(83, points.total_value)
        self.assertEqual(self.hats[2].id, self.worn_hat())
        self.assertFalse(self.char.allow_points_distribution)

    def test_a_search_that_ends_after_a_swap_keeps_that_swap_in_the_history(self):
        searching = Char.objects.get(pk=self.char.pk)
        self.swap()
        _store_set(searching, {key: 0 for _name, key in STATS_NAMES},
                   ModelResultMinimal({'hat': self.hats[2].id}, self._base_input(), {}))
        kept = [pickle.loads(bytes(row.minimal_solution)).item_per_slot['hat']
                for row in SolutionGeneration.objects.filter(char=self.char).order_by('id')]
        self.assertEqual([self.hats[1].id, self.hats[2].id], kept)
