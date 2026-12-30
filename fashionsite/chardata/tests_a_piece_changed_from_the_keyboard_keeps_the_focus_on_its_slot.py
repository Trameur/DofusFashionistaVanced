# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""After a change of piece made from the keyboard, the reloaded build page puts the focus back on that slot."""
from django.test import SimpleTestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts


class KeyboardSlotTests(SimpleTestCase):

    _node = scripts.FailedChangeTests._node

    def focus_after_reload(self, from_keyboard):
        page = scripts._read('templates', 'chardata', 'solution.html')
        start = page.index('changePiece = function(')
        writes = page[start:page.index('function waitForSlotChanges', start)]
        self.assertIn('returnToKeyboardSlot();', page.replace(writes, ''))
        return self._node("""
            var focused = null, kept = {}, changePiece, apiBase = '';
            var sessionStorage = {
                getItem: function(key) { return key in kept ? kept[key] : null; },
                setItem: function(key, value) { kept[key] = value; },
                removeItem: function(key) { delete kept[key]; }
            };
            var card = {id: 'item-container-hat',
                        querySelector: function() { return {focus: function() { focused = 'hat'; }}; }};
            var document = {
                activeElement: {matches: function() { return %s; }},
                getElementById: function(id) { return id === card.id ? card : null; }
            };
            var location = {reload: function() { returnToKeyboardSlot(); }};
            var $ = {post: function(request) {
                return {fail: function() { return this; }, always: function(fn) { fn(); return this; }};
            }};
        """ % ('true' if from_keyboard else 'false') + writes + """
            changePiece('/remove/1/', {slot: 'hat'}, function() {});
            console.log(JSON.stringify([focused, Object.keys(kept).length]));
        """)

    def test_the_focus_comes_back_to_the_slot_changed_from_the_keyboard(self):
        self.assertEqual(['hat', 0], self.focus_after_reload(True))

    def test_a_pointer_change_leaves_the_focus_alone(self):
        self.assertEqual([None, 0], self.focus_after_reload(False))
