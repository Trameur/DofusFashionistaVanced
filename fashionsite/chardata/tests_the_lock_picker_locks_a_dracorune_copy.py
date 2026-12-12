# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The lock picker lists Dracorune copies when asked, and locking one stores the rune as a lock that follows a rune does."""

import json
import os
import pickle
from types import SimpleNamespace

from django.contrib.auth.models import User
from django.core.cache import cache
from django.http import QueryDict
from django.test import SimpleTestCase, TestCase
from django.utils import translation

from chardata.char_blobs import read_char_blob
from chardata.dracorune_fixtures import OPTIONS, element_key, element_move, eligible_items, runes, structure
from chardata.dracorune_locks import rune_slots
from chardata.inclusions_view import apply_edit_lock_group, lock_section, lock_section_state
from chardata.lock_forbid import get_inclusions_dict, the_build_can_wear
from chardata.models import Char
from fashionistapulp import dracorune_terms
from fashionistapulp.dofus_constants import STATS_NAMES, slots_for
from fashionistapulp.modelresult import ModelResultMinimal
from fashionistapulp.structure import set_current_game_version

WEARER = SimpleNamespace(char_class='Iop', level=200, gender=0, char_name='lockpick')


class _LockPicker(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.addCleanup(cache.clear)
        cache.clear()
        set_current_game_version('beta')
        self.owner = User.objects.create_user('lock-picker', 'lp@x.test', 'pw-42-solid')
        self.client.force_login(self.owner)
        self.source, self.target = element_move()
        self.key = element_key(self.source, self.target)
        self.hat, self.other_hat = [item for item in eligible_items('Hat')
                                    if dracorune_terms.offers(item, self.key, structure(), runes())
                                    and self.wearable(item)][:2]
        self.plain_hat = next(item for item in eligible_items('Hat')
                              if not dracorune_terms.item_variants(item, runes(), structure())
                              and self.wearable(item))

    def wearable(self, item):
        return (item.level <= 200 and structure().get_item_by_name(item.name).id == item.id
                and the_build_can_wear(WEARER, item))

    def char(self, worn=None, runes_on=None, options=None, inclusions=None, weights=None):
        minimal = ModelResultMinimal(
            dict({slot: None for slot in slots_for('beta')}, **(worn or {})),
            {'options': dict(OPTIONS), 'char_level': 200,
             'base_stats_by_attr': {name: 0 for name, _key in STATS_NAMES}}, None)
        if runes_on:
            minimal.dracorunes = dict(runes_on)
        return Char.objects.create(
            name='Lockpick', char_name='lockpick', char_class='Iop', char_build='build', level=200,
            minimum_stats=pickle.dumps({}), minimum_crits=b'',
            stats_weight=pickle.dumps(weights or {}), options=pickle.dumps(options or {}),
            inclusions=pickle.dumps(inclusions or {}), exclusions=pickle.dumps([]),
            minimal_solution=pickle.dumps(minimal),
            owner=self.owner, link_shared=False, game_version='beta')

    def lock(self, char, slot, value):
        post = QueryDict(mutable=True)
        post.setlist('setup_locks', ['slots'])
        post.setlist('setup_locks_slot', [slot])
        post['lock_' + slot] = value
        fresh = Char.objects.get(id=char.id)
        answer = apply_edit_lock_group(fresh, post)
        fresh.save()
        return answer

    def stored(self, char):
        fresh = Char.objects.get(id=char.id)
        return (get_inclusions_dict(fresh).get('hat'),
                read_char_blob(fresh.options, {}, 'options').get('dracorune_locks'))


class ThePickerListTests(_LockPicker):

    def picker(self, **posted):
        data = {'slot': 'hat', 'page': '1', 'stat_filters_json': '[]', 'order_by_stat': 'true'}
        data.update(posted)
        response = self.client.post('/beta/itemadd/%d/' % self.char_id, data)
        self.assertEqual(200, response.status_code)
        return json.loads(response.content.decode('utf-8'))

    def setUp(self):
        super().setUp()
        self.char_id = self.char(weights={self.source: 1, self.target: 3, 'vit': 1}).id

    def test_asked_the_list_holds_copies_keyed_by_their_row(self):
        copies = [item for item in self.picker(dracorune_variants='true')['items']
                  if item.get('row_key')]
        self.assertTrue(copies, 'no copy on the first page, this proves nothing')
        for item in copies:
            self.assertEqual('%d|%s' % (item['id'], item['dracorune']['key']), item['row_key'])
            self.assertTrue(item['dracorune_label'])

    def test_not_asked_the_list_is_the_list_it_was(self):
        without = self.picker()
        cache.clear()
        self.assertEqual(without, self.picker(dracorune_variants='false'))
        self.assertEqual([], [item for item in without['items'] if 'row_key' in item])

    def test_a_slot_no_rune_goes_on_lists_no_copy(self):
        found = self.picker(slot='dofus1', dracorune_variants='true')
        self.assertEqual([], [item for item in found['items'] if 'row_key' in item])


class LockingACopyTests(_LockPicker):

    def test_locking_a_copy_stores_the_piece_and_its_rune(self):
        char = self.char()
        self.lock(char, 'hat', '%d|%s' % (self.hat.id, self.key))
        self.assertEqual((self.hat.id, {'hat': self.key}), self.stored(char))

    def test_the_stored_lock_is_the_one_a_followed_rune_leaves(self):
        picked = self.char()
        self.lock(picked, 'hat', '%d|%s' % (self.hat.id, self.key))
        followed = self.char(worn={'hat': self.hat.id}, runes_on={'hat': (self.hat.id, self.key)})
        self.lock(followed, 'hat', str(self.hat.id))
        self.assertEqual(self.stored(followed), self.stored(picked))

    def test_a_key_the_piece_does_not_take_locks_the_piece_alone(self):
        for item, key in ((self.hat, 'element:no>such'), (self.plain_hat, self.key)):
            with self.subTest(item=item.id, key=key):
                char = self.char()
                self.lock(char, 'hat', '%d|%s' % (item.id, key))
                self.assertEqual((item.id, None), self.stored(char))

    def test_a_plain_copy_of_the_piece_locked_with_a_rune_drops_the_rune(self):
        char = self.char()
        self.lock(char, 'hat', '%d|%s' % (self.hat.id, self.key))
        self.lock(char, 'hat', '%d|' % self.hat.id)
        self.assertEqual((self.hat.id, None), self.stored(char))

    def test_the_bare_piece_picked_again_keeps_the_rune_a_solve_left_on_it(self):
        char = self.char(worn={'hat': self.hat.id}, runes_on={'hat': (self.hat.id, self.key)})
        self.lock(char, 'hat', str(self.hat.id))
        self.assertEqual((self.hat.id, {'hat': self.key}), self.stored(char))
        self.lock(char, 'hat', str(self.hat.id))
        self.assertEqual((self.hat.id, {'hat': self.key}), self.stored(char))

    def test_a_plain_copy_of_a_piece_not_locked_before_follows_the_solution(self):
        char = self.char(worn={'hat': self.hat.id}, runes_on={'hat': (self.hat.id, self.key)})
        self.lock(char, 'hat', '%d|' % self.hat.id)
        self.assertEqual((self.hat.id, {'hat': self.key}), self.stored(char))

    def test_a_plain_new_piece_still_follows_the_rune_of_the_solution(self):
        char = self.char(worn={'hat': self.hat.id}, runes_on={'hat': (self.hat.id, self.key)},
                         inclusions={'hat': self.other_hat.id})
        self.lock(char, 'hat', str(self.hat.id))
        self.assertEqual((self.hat.id, {'hat': self.key}), self.stored(char))

    def test_another_piece_drops_the_rune(self):
        char = self.char()
        self.lock(char, 'hat', '%d|%s' % (self.hat.id, self.key))
        self.lock(char, 'hat', str(self.other_hat.id))
        self.assertEqual((self.other_hat.id, None), self.stored(char))

    def test_the_builds_rune_count_is_left_as_it_is(self):
        for options in ({}, {'dracorunes': 0}, {'dracorunes': 3}):
            with self.subTest(options=options):
                char = self.char(options=options)
                self.lock(char, 'hat', '%d|%s' % (self.hat.id, self.key))
                blob = read_char_blob(Char.objects.get(id=char.id).options, {}, 'options')
                self.assertEqual(options.get('dracorunes'), blob.get('dracorunes'))


class TheLockSectionTests(_LockPicker):

    def test_the_section_shows_the_locked_rune(self):
        char = self.char()
        self.lock(char, 'hat', '%d|%s' % (self.hat.id, self.key))
        with translation.override('en'):
            piece = lock_section_state(Char.objects.get(id=char.id))['pieces']['hat']
        self.assertEqual(self.key, piece['dracorune'])
        self.assertTrue(piece['dracorune_label'])

    def test_a_plain_lock_shows_no_rune(self):
        char = self.char(inclusions={'hat': self.hat.id})
        piece = lock_section_state(Char.objects.get(id=char.id))['pieces']['hat']
        self.assertNotIn('dracorune', piece)

    def test_the_section_lists_the_slots_a_rune_goes_on(self):
        request = SimpleNamespace(COOKIES={}, session={}, user=self.owner)
        found = lock_section(request, Char.objects.get(id=self.char().id))
        self.assertEqual(rune_slots('beta'), found['data']['dracorune_slots'])
        self.assertEqual([], rune_slots('dofus2'))


class ThePageScriptTests(SimpleTestCase):

    def script(self, name):
        with open(os.path.join(os.path.dirname(__file__), 'static', 'chardata', name),
                  encoding='utf-8') as handle:
            return handle.read()

    def test_the_lock_section_turns_the_box_on_and_tells_a_copy_from_its_piece(self):
        script = self.script('setup.js')
        self.assertIn('window.popupDracoruneLocks = true;', script)
        self.assertIn("String(piece.id) + (piece.dracorune ? '|' + piece.dracorune : (piece.plain_copy ? '|' : ''))", script)
        self.assertIn('plain_copy: !dracorune && popupDracoruneVariantsOn(slot, true)', script)

    def test_a_pending_draft_matches_its_slot_by_the_piece_without_the_rune(self):
        self.assertIn("String(baseline[entry[0]] || '').split('|')[0] === String(entry[1] || '').split('|')[0]",
                      self.script('setup.js'))

    def test_the_picker_asks_for_copies_only_for_the_lock_section(self):
        script = self.script('solution_popup.js')
        self.assertIn('if (popupDracoruneLockPicker() && popupDracoruneVariantsOn(', script)
