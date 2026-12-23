# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The compare page and its later answer still come when the folder of the kept turns refuses reads and writes, and the worker then remembers them itself."""
import os
import tempfile
from unittest import mock

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import caches
from django.test import TestCase, override_settings

from chardata.tests_the_character_tab_of_the_target_picker import _make_build
from chardata.tests_the_compare_page_shows_what_the_target_deals_to_each_set import every_turn
from chardata.turn_limits import SearchStopped, at_most, checkpoint, kept_answer, until


class UnwritableFolderTests(TestCase):

    def setUp(self):
        blocked = tempfile.NamedTemporaryFile(delete=False)
        blocked.close()
        self.addCleanup(os.remove, blocked.name)
        kept = {'BACKEND': 'django.core.cache.backends.filebased.FileBasedCache',
                'LOCATION': os.path.join(blocked.name, 'fights')}
        changed = override_settings(CACHES=dict(settings.CACHES, fights=kept))
        changed.enable()
        self.addCleanup(changed.disable)
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)

    def test_the_folder_of_these_tests_refuses_a_write(self):
        with self.assertRaises(OSError):
            caches['fights'].set('key', 'value', 60)

    def test_the_page_opens_and_every_row_is_answered(self):
        owner = User.objects.create_user('owner', 'o@x.test', 'pw-42-solid')
        self.client.force_login(owner)
        self.client.defaults['HTTP_USER_AGENT'] = 'Mozilla/5.0'
        pair = [_make_build(owner, 'dofus3', name, char_class) for name, char_class in (('A', 'Iop'), ('B', 'Eniripsa'))]
        path = '/'.join(str(build.pk) for build in pair)
        target = '?target=b%d' % pair[0].pk
        self.assertEqual(200, self.client.get('/compare_sets/%s/%s' % (path, target)).status_code)
        answer = every_turn(self.client, '/compare_turns/%s/%s' % (path, target))
        self.assertEqual(200, answer.status_code)
        self.assertFalse(answer.json()['waiting'])
        self.assertIn('defense', [row['key'] for row in answer.context['fight_rows']])
        self.assertGreater(answer.context['best_turn_by_char'][pair[0].pk], 0)

    def test_a_turn_is_searched_once_and_a_slow_one_is_not_begun_again(self):
        search = mock.Mock(return_value='turn')
        for _request in range(2):
            with until(2.0):
                self.assertEqual('turn', kept_answer('quick', search, 60))
        self.assertEqual(1, search.call_count)

        now = [0.0]

        def slow():
            now[0] += 5
            checkpoint()

        begun = mock.Mock(side_effect=slow)
        with mock.patch('chardata.turn_limits.cpu_clock', lambda: now[0]):
            for _request in range(2):
                with self.assertRaises(SearchStopped), at_most(1.0):
                    kept_answer('slow', begun, 60)
        self.assertEqual(1, begun.call_count)
