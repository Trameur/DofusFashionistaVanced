# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A save of the build details page that fails half way keeps the stored build as it was; one that succeeds, like a removed piece, retires the pages kept for it."""
import pickle
from unittest import mock

from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase

from chardata.coaching_view import create_build
from chardata.models import Char
from chardata.util import get_char_cache_epoch, remove_cache_for_char
from fashionistapulp.structure import get_structure, set_current_game_version


class ASaveIsWholeTests(TestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        request = RequestFactory().get('/')
        request.user = User.objects.create_user('saver', 'saver@example.test', 'pw')
        request.game_version = 'dofus3'
        self.char = create_build(request, 'Feca', 120, {'cha'}, 'dofus3')
        self.client.force_login(request.user)
        self.client.raise_request_exception = False

    def save(self, **fields):
        return self.client.post('/saveproject/%d/' % self.char.pk, dict({
            'project': 'Renamed', 'charname': 'Moi', 'level': '60', 'class': 'Feca'}, **fields))

    def stored(self):
        return Char.objects.filter(pk=self.char.pk).values_list(
            'name', 'level', 'options', 'inclusions', 'stats_weight').get()

    def test_a_failure_in_the_last_section_undoes_the_first_ones(self):
        hat = next(item.id for item in get_structure('dofus3').types[120]['Hat'] if item.level > 60)
        Char.objects.filter(pk=self.char.pk).update(inclusions=pickle.dumps({'hat': hat}))
        before = self.stored()
        with mock.patch('chardata.create_project_view.apply_edit_weight_groups',
                        side_effect=RuntimeError):
            self.assertEqual(500, self.save().status_code)
        self.assertEqual(before, self.stored())
        self.assertEqual(200, self.save().status_code)
        self.assertEqual(('Renamed', 60), self.stored()[:2])

    def test_a_save_retires_the_kept_pages(self):
        epoch = get_char_cache_epoch(self.char.pk)
        self.save()
        self.assertGreater(get_char_cache_epoch(self.char.pk), epoch)

    def test_each_change_retires_the_pages_of_that_build_only(self):
        other = self.char.pk + 1
        seen = [get_char_cache_epoch(self.char.pk)]
        kept = get_char_cache_epoch(other)
        for _ in range(3):
            remove_cache_for_char(self.char.pk)
            seen.append(get_char_cache_epoch(self.char.pk))
        self.assertEqual(4, len(set(seen)))
        self.assertEqual(kept, get_char_cache_epoch(other))
