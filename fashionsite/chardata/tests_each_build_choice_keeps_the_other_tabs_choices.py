# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from itertools import permutations
from unittest.mock import patch
from urllib.parse import parse_qs

from chardata.tests_the_build_details_page_edits_the_locked_items import _Locks, slot_fields
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script


class IndependentChoicesTests(_Locks):

    def test_preview_and_save_mark_only_the_choice_that_moved(self):
        rows = run_script(self, """
            return [{className: 'Cra'}, {boxes: ['int']}, {priority: 'defense'},
                    {playMode: 'koli_1v1', boxes: ['str', 'pvp', 'duel']}].map(function(change) {
                var form = {className: 'Iop', boxes: ['str'], priority: 'balanced', playMode: 'general', level: 100};
                var page = setupDetailTracker(function() { return setupDetailGroups(form); });
                Object.assign(form, change);
                return [page.query(form), page.sending()];
            });
        """)
        for key, row in zip(('class', 'aspects', 'priority', 'play_mode'), rows, strict=True):
            for fields in row:
                self.assertEqual(['v1', key], parse_qs(fields)['setup_details'])

    def test_either_order_of_two_saves_keeps_both_choices(self):
        old = {'class': 'Iop', 'check_str': 'on', 'priority': 'balanced', 'play_mode': 'general'}
        changes = {'class': {'class': 'Cra'}, 'aspects': {'check_str': 'off', 'check_int': 'on'},
                   'priority': {'priority': 'defense'}, 'play_mode': {'play_mode': 'koli_1v1'}}
        for first, last in permutations(changes, 2):
            with self.subTest(first=first, last=last):
                char = self.create('dofus3', 100)
                url = '/saveproject/%d/' % char.pk
                self.client.post(url, dict(old, level=100, setup_details=['v1', 'build'], reapply='reapply'))
                for key in (first, last):
                    fields = dict(old, level=100, setup_details=['v1', key], **changes[key])
                    preview = self.client.get('/setuppreview/%d/' % char.pk, fields).json()
                    saved = self.client.post(url, dict(fields, reapply='reapply')).json()
                    self.assertEqual(preview['weights'], saved['weights']['weights'])
                wanted = old | changes[first] | changes[last]
                self.assertEqual(wanted['class'], saved['char_class'])
                self.assertEqual(wanted['priority'], saved['priority'])
                self.assertEqual(wanted['play_mode'], saved['play_mode'])
                self.assertEqual('aspects' in (first, last), saved['char_build_aspects']['int'])
                self.assertEqual('play_mode' in (first, last), saved['char_build_aspects']['pvp'])

    def test_a_priority_edit_keeps_a_class_specific_lock(self):
        char = self.create('dofus3')
        hat = self.wearable(char, 'hat')
        self.save(char, slot_fields({'hat': hat.id}))
        stale = 'Cra' if char.char_class != 'Cra' else 'Iop'
        with patch('chardata.lock_forbid.fits_the_class', side_effect=lambda item, name: name == char.char_class):
            result = self.save(char, [('class', stale), ('setup_details', 'v1'), ('setup_details', 'priority'),
                                      ('priority', 'defense')]).json()
        self.assertEqual('defense', result['priority'])
        self.assertEqual(hat.id, self.locks(char)['hat'])
