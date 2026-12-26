# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from django.test import TestCase

from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _read
from chardata.tests_tailor_saves_the_pending_edits_of_the_weights_page_first import _PAGE_STUB
from chardata.tests_the_build_details_page_edits_the_locked_items import CONTROLLER
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script


class PendingLocksTests(TestCase):

    def test_queued_saves_can_reverse_a_change_an_addition_and_a_removal(self):
        engine = _read('static', 'chardata', 'stateengine.js')
        posts = run_script(self, _PAGE_STUB + engine + CONTROLLER + """
            var posted = [];
            function send() {
                saveStateEngine('/save/', function() {
                    section.sending();
                    posted.push(log.markers.overrides);
                    return 'save';
                });
            }
            section.override(11, 118, 45);
            section.override(11, 119, 8);
            send();
            section.override(11, 118, 40);
            section.override(11, 119, '');
            send();
            pendingPost({});
            pendingPost({});
            section.restore(stored, true);
            section.override(11, 118, '');
            send();
            section.override(11, 118, 40);
            send();
            pendingPost({});
            pendingPost({});
            section.restore(stored, true);
            return [posted, log.markers.overrides];
        """)
        self.assertEqual([[['11:118:45', '11:119:8'], ['11:118:40', '11:119:'],
                           ['11:118:'], ['11:118:40']], []], posts)

    def test_a_reset_removes_the_conflict_and_keeps_other_unsaved_locks_until_discard(self):
        result = run_script(self, CONTROLLER + """
            section.pick('amulet', {id: 22});
            section.override(22, 5, 9);
            section.override(11, 118, 42);
            stored.pieces.hat = null;
            stored.overrides = {};
            var kept = section.restore(stored, false, true);
            var hat = section.piece('hat');
            section.restore(stored, false);
            return [hat, kept, section.piece('hat'), section.piece('amulet'), log.markers.overrides];
        """)
        self.assertEqual([None, {'slots': [['amulet', '22']], 'overrides': ['22:5:9']}, None, None, []], result)
