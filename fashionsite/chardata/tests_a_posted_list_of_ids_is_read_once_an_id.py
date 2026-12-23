# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The deletion of builds and the save of forbidden items read each posted id once."""

import json
import pickle
from unittest import mock

from chardata.char_blobs import read_char_blob
from chardata.models import Char
from chardata.tests_a_piece_its_build_cannot_wear_is_refused_at_every_door import _Build
from fashionistapulp.structure import get_structure

UNKNOWN_ID = 987654321
STORED_UNKNOWN_ID = 987654322


class APostedListOfIdsTests(_Build):

    def test_a_build_named_several_times_is_deleted_once(self):
        char = self._char('dofus3')
        with mock.patch.object(Char, 'save', autospec=True, side_effect=Char.save) as save:
            answer = self.client.post('/deleteprojects/', {
                'projects': json.dumps([char.pk, str(char.pk), '0%d' % char.pk] * 5)})
        self.assertEqual(b'ok', answer.content)
        self.assertEqual(1, save.call_count)
        self.assertTrue(Char.objects.get(pk=char.pk).deleted)

    def test_two_builds_are_both_deleted(self):
        first = self._char('dofus3')
        second = Char.objects.get(pk=first.pk)
        second.pk = None
        second.save()
        self.client.post('/deleteprojects/', {'projects': json.dumps([first.pk, second.pk])})
        self.assertEqual(2, Char.objects.filter(pk__in=[first.pk, second.pk], deleted=True).count())

    def _saved(self, char, posted):
        answer = self.client.post('/exclusionspost/%d/' % char.pk, {'exclusions': json.dumps(posted)})
        self.assertEqual(200, answer.status_code)
        fresh = Char.objects.get(pk=char.pk)
        return read_char_blob(fresh.exclusions, [], 'exclusions', fresh)

    def test_an_id_no_piece_has_is_not_stored_and_a_repeated_one_is_stored_once(self):
        char = self._char('dofus3')
        hat, cloak = [get_structure().get_unique_items_by_type_and_level(name, 200)[0].id
                      for name in ('Hat', 'Cloak')]
        self.assertEqual([hat, cloak], self._saved(char, [hat, UNKNOWN_ID, cloak, hat]))

    def test_an_unknown_id_already_stored_is_kept(self):
        char = self._char('dofus3')
        hat = get_structure().get_unique_items_by_type_and_level('Hat', 200)[0].id
        Char.objects.filter(pk=char.pk).update(exclusions=pickle.dumps([STORED_UNKNOWN_ID]))
        self.assertEqual({hat, STORED_UNKNOWN_ID}, set(self._saved(char, [hat])))
