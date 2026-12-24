# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A page that shows an effect says when the optimizer or the totals leave it out."""
import collections
import html
import os

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase

from chardata import wakfu_catalogue_data as catalogue_data
from chardata import wakfu_counted
from chardata import wakfu_encyclopedia_data as data
from chardata import wakfu_spells_data as spells
from chardata.wakfu_encyclopedia_links import detail_path
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_invented_sublimations import block, state, use_block
from chardata.wakfu_spells_view import passive_effects
from fashionistapulp import wakfu_sublimations

NEITHER = 'The optimizer and the totals of a build do not count this effect.'
PARTLY = 'The optimizer and the totals of a build count only part of this effect.'
TOTALS_ONLY = 'The totals of a build count this effect, the optimizer does not.'
NEVER = 'The optimizer never proposes this sublimation.'
SCROLL, PIECE, STATE = 10, 20, 30
LINE = ('dmg_in_percent', 5, 0, ())
CHAOS, TERRESTRIAL_TRANSFER, LEGWHAT = 7878, 2636, 1348

Line = collections.namedtuple('Line', 'text')


class TheNotesFollowTheBlockTests(SimpleTestCase):
    def notes(self, entry, *lines, sublimation=True, **more):
        held = block(states={STATE: entry} if entry else {},
                     sublimations={SCROLL: (STATE, 1, 'normal', ())} if sublimation else {},
                     gear={} if sublimation else {PIECE: ((STATE, 1),)})
        held.UNRECORDED_SCROLLS = more.get('unrecorded', ())
        use_block(self, held)
        return wakfu_counted.state_notes(STATE, [Line(one) for one in lines])

    def test_an_effect_counted_line_by_line_says_nothing(self):
        self.assertEqual([], self.notes(state([LINE]), 'Once in combat:', '5 mastery'))

    def test_an_effect_with_nothing_counted_says_so(self):
        self.assertEqual([NEITHER], self.notes(state(), '5 armor at the start of the turn'))

    def test_a_line_nothing_is_held_for_makes_it_a_part(self):
        self.assertEqual([PARTLY], self.notes(state([LINE]), '5 mastery', '<b>3</b> range'))

    def test_a_flagged_part_makes_it_a_part(self):
        entry = dict(state([LINE]), uncounted=[('E', 1, 'depends on the fight')])
        self.assertEqual([PARTLY], self.notes(entry, '5 mastery'))

    def test_a_worn_piece_with_a_condition_is_in_the_totals_only(self):
        entry = state([LINE], conditions=[('GetLevel', None, '>=', 5)])
        self.assertEqual([TOTALS_ONLY], self.notes(entry, '5 mastery', sublimation=False))
        self.assertEqual([], self.notes(entry, '5 mastery'))

    def test_a_scroll_the_client_has_no_record_of_is_never_proposed(self):
        self.assertEqual([NEVER], self.notes(state([LINE]), '5 mastery', unrecorded=(SCROLL,)))

    def test_a_state_no_scroll_and_no_piece_gives_says_nothing(self):
        use_block(self, block(states={STATE: state()}))
        self.assertEqual([], wakfu_counted.state_notes(STATE, [Line('5 armor')]))


class ThePagesCarryTheNotesTests(TestCase):
    def setUp(self):
        cache.clear()
        if not os.path.exists(data.database_path()) or wakfu_sublimations.load() is None:
            self.skipTest('no Wakfu database or block built; run update_data_wakfu.py')
        self.enterContext(wakfu_flag(True))
        self.held = catalogue_data.catalogue('en')

    def page(self, path):
        response = self.client.get(path, follow=True)
        self.assertEqual(200, response.status_code, path)
        return html.unescape(response.content.decode('utf-8'))

    def test_a_sublimation_page_says_it_and_a_counted_one_does_not(self):
        chaos = self.held.sublimations_by_id[CHAOS]
        page = self.page(detail_path('encyclopedia_sublimation', CHAOS, chaos.name))
        self.assertIn(PARTLY, page)
        self.assertIn(NEVER, page)
        counted = next(one for one in self.held.sublimations if not wakfu_counted.state_notes(
            one.id, catalogue_data.sublimation_detail(one.id, 'en').steps[-1].lines))
        page = self.page(detail_path('encyclopedia_sublimation', counted.id, counted.name))
        for note in (NEITHER, PARTLY, TOTALS_ONLY, NEVER):
            self.assertNotIn(note, page)

    def test_a_state_page_and_the_page_of_the_piece_that_gives_it_say_it(self):
        for ident, note in ((TERRESTRIAL_TRANSFER, TOTALS_ONLY), (LEGWHAT, NEITHER)):
            entry = self.held.states_by_id[ident]
            self.assertIn(note, self.page(detail_path('encyclopedia_state', ident, entry.name)))
            pieces = [item for item, held in wakfu_sublimations.load().GEAR_STATES.items()
                      if ident in dict(held) and item in data.index('en').by_id]
            self.assertTrue(pieces)
            page = self.page('/wakfu/encyclopedia/item/equipment/%d-x/' % pieces[0])
            self.assertIn(note, page)
            self.assertIn('<b>%s</b>' % entry.name, ' '.join(page.split()))

    def test_a_passive_counted_in_part_always_gives_a_reason(self):
        found, idx, silent = wakfu_sublimations.load().PASSIVES, spells.index('en'), []
        for ident, entry in found.items():
            if ident in idx.spells:
                _added, (shown,) = passive_effects(
                    (ident,), {'ap': 12, 'mp': 6}, 245, max(entry['breed'], 1), idx)
                share = wakfu_counted.counted(entry, idx.spells[ident].lines)
                if share == wakfu_counted.PART and not shown['not_counted']:
                    silent.append(ident)
        self.assertEqual([], silent)
