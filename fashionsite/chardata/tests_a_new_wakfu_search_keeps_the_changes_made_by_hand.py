# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Wakfu result page after the player edits the build in the enchantment workshop."""
"""What a new Wakfu search does of the runes, sublimations and aptitudes set by hand."""

import copy

from django.contrib.auth import get_user_model

from chardata import wakfu_build_options, wakfu_enchant, wakfu_search, wakfu_solution
from chardata.encoded_char_id import encode_char_id
from chardata.models import Char
from chardata.solution import set_minimal_solution
from chardata.util import shared_build_path
from chardata.wakfu_enchant_for_tests import CRA, LEVEL, solved
from chardata.wakfu_solution_for_tests import ResultPageCase, make_solution
from fashionistapulp.structure import get_structure

WARNING = 'This set was changed by hand'
KEPT = 'This new set keeps the changes made by hand:'
IN_PART = 'Changes made by hand that this new set keeps:'
GONE = 'belonged to an earlier set'


class ANewSearchTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        self.structure = get_structure('wakfu')
        choices = wakfu_build_options.WakfuChoices(
            class_id=CRA, elements=('fire',), preset='damage_distance_single')
        self.char.level = LEVEL
        self.char.save()
        wakfu_build_options.store(self.char, choices)
        self.stored = wakfu_solution.from_result(self.structure, LEVEL, choices, 'key', solved())
        set_minimal_solution(self.char, self.stored)
        self.snap = wakfu_enchant.stored_result(self.char)
        self.own = wakfu_enchant.solver_choices(self.snap)
        self.runed = sorted(self.own.runes)

    def without(self, *positions, level=None, origin=None):
        """The stored set as a search would give it back with these slots empty."""
        found = copy.deepcopy(self.stored)
        for position in positions:
            for part in (found.item_per_slot, found.runes, found.sublimations, found.specials):
                part.pop(position, None)
        found.spread = tuple(
            row for row in found.spread if row[0] not in positions)
        found.level = level or found.level
        found.origin = origin or found.origin
        return found

    def edited_then(self, found, **fields):
        """The choices read on the build once `found` replaced the set edited by hand."""
        wakfu_enchant.save(self.char, self.snap, self.own._replace(**fields))
        wakfu_search.write(self.char, found)
        self.char.refresh_from_db()
        snap = wakfu_enchant.stored_result(self.char)
        return wakfu_enchant.choices_of(self.char, snap)

    def runes_without(self, position):
        """The solver's runes with those of one piece taken out, its colours left as they are."""
        return {place: tuple((colour, None, None) for colour, _rune, _tier in sockets)
                if place == position else sockets for place, sockets in self.own.runes.items()}

    def test_the_buttons_of_a_set_changed_by_hand_say_what_a_search_keeps(self):
        self.assertNotIn(WARNING, self.text())
        wakfu_enchant.save(self.char, self.snap, self.own._replace(aptitudes={}))
        self.assertIn(WARNING, self.text())

    def test_aptitudes_set_by_hand_follow_to_a_set_of_the_same_level(self):
        found = self.edited_then(self.without(self.runed[0]), aptitudes={})
        self.assertEqual({}, found.aptitudes)
        text = self.text()
        self.assertIn(KEPT + ' Characteristic points.', text)

    def test_runes_taken_off_a_piece_stay_off_it_when_the_new_set_wears_it(self):
        gone, edited = self.runed[:2]
        found = self.edited_then(self.without(gone), runes=self.runes_without(edited))
        self.assertEqual({place: sockets for place, sockets in self.runes_without(edited).items()
                          if place != gone}, found.runes)
        self.assertIn(KEPT, self.text())

    def test_the_page_says_so_when_only_a_part_is_kept(self):
        edited = self.runed[0]
        found = self.edited_then(self.without(edited), aptitudes={},
                                 runes=self.runes_without(edited))
        self.assertEqual({}, found.aptitudes)
        self.assertIn(IN_PART + ' Characteristic points.', self.text())

    def test_the_page_says_so_when_nothing_is_kept(self):
        edited = self.runed[0]
        self.edited_then(self.without(edited), runes=self.runes_without(edited))
        text = self.text()
        self.assertIn(GONE, text)
        self.assertNotIn(WARNING, text)
        self.assertIn('Les changements faits à la main allaient avec un équipement précédent',
                      self.text('/fr' + self.path('solution')))

    def test_aptitudes_do_not_follow_to_another_level(self):
        found = self.edited_then(self.without(self.runed[0], level=LEVEL - 1), aptitudes={})
        self.assertEqual(self.own.aptitudes, found.aptitudes)

    def test_the_same_set_found_again_keeps_every_change_and_says_nothing(self):
        found = self.edited_then(copy.deepcopy(self.stored), aptitudes={}, runes={})
        self.assertEqual(({}, {}), (found.aptitudes, found.runes))
        text = self.text()
        for sentence in (KEPT, IN_PART, GONE):
            self.assertNotIn(sentence, text)

    def test_a_visitor_reads_none_of_it(self):
        self.char.link_shared = True
        self.char.save()
        self.edited_then(self.without(self.runed[0]), aptitudes={})
        self.client.logout()
        text = self.text(shared_build_path(self.char))
        self.assertNotIn(KEPT, text)
        self.assertNotIn(WARNING, text)

    def copied_by_someone(self):
        """The copy a visitor makes of the build, as they read it."""
        self.char.refresh_from_db()
        self.char.link_shared = True
        self.char.save()
        self.client.force_login(get_user_model().objects.create_user('copier', password='x'))
        self.client.post('/duplicatesomeonesproject/%s/' % encode_char_id(self.char.pk))
        return Char.objects.get(owner__username='copier')

    def test_a_copy_of_someones_build_keeps_the_changes_and_not_their_story(self):
        found = self.edited_then(self.without(self.runed[0]), aptitudes={})
        self.assertIn(KEPT, self.text())
        copy_made = self.copied_by_someone()
        snap = wakfu_enchant.stored_result(copy_made)
        self.assertEqual(found, wakfu_enchant.choices_of(copy_made, snap))
        text = self.text(self.path('solution', copy_made))
        self.assertIn('Changed by hand', text)
        for sentence in (KEPT, IN_PART, GONE, 'you made', 'You changed'):
            self.assertNotIn(sentence, text)

    def test_a_copy_of_someones_build_leaves_out_the_changes_of_an_older_set(self):
        edited = self.runed[0]
        self.edited_then(self.without(edited), runes=self.runes_without(edited))
        self.assertIn(GONE, self.text())
        self.assertNotIn(GONE, self.text(self.path('solution', self.copied_by_someone())))

    def test_a_build_nobody_edited_carries_nothing(self):
        wakfu_search.write(self.char, make_solution(self.char))
        self.assertIsNone(wakfu_enchant.after_search(self.char, self.held()))
