# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A locked piece the game wants worn with another brings it, whatever option leaves that one out."""
import time
from types import SimpleNamespace

from django.utils.html import escape

from chardata import wakfu_build_options as options
from chardata import wakfu_search
from chardata.wakfu_create_view import MESSAGES
from chardata.wakfu_form_for_tests import wakfu_form
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char
from fashionistapulp.structure import get_structure
from fashionistapulp.wakfu_model import WakfuBuild
from fashionistapulp.wakfu_slots import LEGACY_RARITY, RARITIES

BARE = {'runes': options.OFF, 'sublimations': options.OFF, 'passives': 'none',
        'aptitudes': options.APTITUDES_OFF}


class LockedPieceBringsItsPairTests(ResultPageCase):

    def setUp(self):
        super().setUp()
        self.structure = get_structure('wakfu')
        self.items = self.structure.get_available_items_list()
        self.piece = next(item for item in self.items if getattr(item, 'worn_with', ()))
        self.pair = self.structure.get_item_by_id(self.piece.worn_with[0])
        self.level = max(self.piece.level, self.pair.level)
        self.char = make_char(self.owner, self.level)

    def search(self, folder=None, **choices):
        options.change(self.char, **{**BARE, 'locked': ((self.piece.id, None),), **choices})
        if folder is not None:
            self.char._solution_inventory = ('only', SimpleNamespace(
                _solution_items=[SimpleNamespace(item_id=ident) for ident in folder]))
        return wakfu_search.Search(self.char)

    def worn(self, asked):
        build = WakfuBuild(self.structure, self.level, {'hp': 1}, asked.arguments['forbidden'],
                           locked=asked.arguments['locked'], class_id=8)
        return {item.id for item in build.build().solve(time.monotonic() + 30).values()}

    def test_the_pair_is_worn_and_the_rest_the_option_names_stays_out(self):
        epics = {item.id for item in self.items if RARITIES.get(item.rarity) == 'epic'}
        self.assertIn(self.pair.id, epics)
        low = {item.id for item in self.items if item.level <= self.level}
        for changes, family in (
                ({'budget': options.ACCESSIBLE}, epics),
                ({'rarities_out': (LEGACY_RARITY, self.pair.rarity)}, epics),
                ({'min_item_level': self.level + 1}, {self.piece.id, self.pair.id}),
                ({'folder': ()}, low)):
            with self.subTest(option=sorted(changes)):
                asked = self.search(**changes)
                allowed = family - set(asked.arguments['forbidden'])
                self.assertEqual({self.piece.id, self.pair.id} & family, allowed)
                self.assertLessEqual({self.piece.id, self.pair.id}, self.worn(asked))

    def test_the_search_of_a_build_kept_to_its_inventory_gives_a_set(self):
        found = self.search(folder=()).run(time.monotonic() + 60)
        self.assertEqual({self.piece.id, self.pair.id}, set(found.item_per_slot.values()))

    def test_an_unlocked_piece_brings_nothing(self):
        asked = self.search(locked=(), budget=options.ACCESSIBLE)
        self.assertIn(self.pair.id, asked.arguments['forbidden'])

    def refusal(self, **changes):
        response = self.client.post(self.path('saveproject'), wakfu_form(
            level=str(self.level), **changes))
        self.assertEqual(400, response.status_code)
        return response.content.decode('utf-8').split(
            str(MESSAGES[options.LOCK_CLASH]))[1].split('</li>')[0]

    def test_a_pair_forbidden_by_hand_stays_forbidden_and_the_lock_is_named(self):
        asked = self.search(forbidden=(self.pair.id,))
        self.assertIn(self.pair.id, asked.arguments['forbidden'])
        with self.assertRaises(wakfu_search.NoSet) as none:
            asked.run(time.monotonic() + 60)
        self.assertEqual(wakfu_search.CHOICES, none.exception.cause)
        self.assertIn(escape(self.piece.name), self.refusal(
            locked=[str(self.piece.id)], forbidden=[str(self.pair.id)]))

    def test_a_second_epic_locked_beside_the_piece_is_refused_by_name(self):
        other = next(item for item in self.items
                     if 'epic' in (item.flags or ()) and item.level <= self.level
                     and item.type not in (self.piece.type, self.pair.type)
                     and not options.lock_clash(self.structure, self.level, options.WakfuChoices(
                         class_id=8, locked=((item.id, None),))))
        line = self.refusal(locked=[str(self.piece.id), str(other.id)])
        self.assertIn(escape(self.piece.name), line)
        self.assertIn(escape(other.name), line)

    def test_a_forbidden_piece_locked_against_another_is_told_of_the_clash(self):
        heads = [item for item in self.items if item.stats
                 and (item.type, 'HEAD') in self.structure.get_type_positions()
                 and not options.lock_clash(self.structure, self.level, options.WakfuChoices(
                     class_id=8, locked=((item.id, None),)))][:2]
        options.change(self.char, locked=((heads[0].id, None),), forbidden=(heads[1].id,))
        self.assertIn('done=lock_clash', self.client.post(self.path('setitemlocked'), {
            'locked': 'true', 'item_id': heads[1].id, 'slot': 'HEAD'}).url)
