# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import pickle
import re
from unittest import mock

from django.core.cache import cache
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext

from chardata import shared_builds_view as gallery
from chardata.char_blobs import read_char_blob
from chardata.models import CHAR_BLOBS, Char
from chardata.tests_a_build_shows_the_update_it_was_last_changed_on import (
    IN_AUGUST, VERSIONS, _Pages, _build)


@override_settings(SITE_VERSIONS=VERSIONS)
class TheGalleryReadsSavedSetsOnlyForMissingCardsTests(_Pages, TestCase):

    def cards(self, opened):
        with mock.patch.object(gallery, '_open_build', wraps=gallery._open_build) as draw, \
                CaptureQueriesContext(connection) as queries:
            answer = self.client.get('/sharedbuilds/', HTTP_ACCEPT_LANGUAGE='en')
        self.assertEqual(200, answer.status_code)
        self.assertEqual(opened, draw.call_count)
        selects = [q['sql'].split(' FROM ')[0] for q in queries if Char._meta.db_table in q['sql']]
        for field in CHAR_BLOBS:
            column = connection.ops.quote_name(field)
            direct = re.compile(r'\.' + re.escape(column) + r'(?=,|$| AS )')
            self.assertEqual(int(opened > 0), sum(bool(direct.search(sql)) for sql in selects), field)
        grid = answer.content.split(b'<div class="builds-grid">', 1)[1]
        return grid[:grid.index(b'</a>', grid.rindex(b'class="build-link"')) + 4]

    def test_a_mixed_page_draws_just_the_misses_without_changing_the_cards_or_order(self):
        chars = [_build(self.owner, 'Cobalt%d' % n) for n in range(3)]
        cold = self.cards(3)
        self.assertEqual(3, cold.count(b'class="build-card"'))
        self.assertEqual(cold, self.cards(0))
        for char in chars[::2]:
            cache.delete(gallery._get_shared_build_meta_cache_key(char))
        self.assertEqual(cold, self.cards(2))
        Char.objects.filter(pk=chars[1].pk).update(stuff_time=IN_AUGUST)
        older = self.cards(0)
        self.assertEqual(1, older.count(b'build-patch-badge-old'))
        self.assertIn(b'3.6', older)

    def test_a_continued_search_and_a_forge_change_refresh_the_card_without_a_new_date(self):
        char = _build(self.owner, 'Indigo')
        before = self.cards(1)
        self.assertEqual(before, self.cards(0))
        minimal = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
        minimal.proven = False
        char.minimal_solution = pickle.dumps(minimal)
        char.save(update_fields=['minimal_solution'])
        after = self.cards(1)
        self.assertNotEqual(before, after)
        self.assertIn(b'build-proof-badge-limit', after)
        self.assertEqual(after, self.cards(0))
        char.weapon_forge = '{}'
        char.save(update_fields=['weapon_forge'])
        self.assertEqual(after, self.cards(1))
        self.assertEqual(after, self.cards(0))
