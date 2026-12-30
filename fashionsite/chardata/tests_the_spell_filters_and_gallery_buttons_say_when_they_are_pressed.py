# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Spell groups start visible, and saved votes change only when the server accepts them."""
import re

from django.template import Context, Template
from django.test import SimpleTestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts
from chardata.tests_the_setup_stylesheet_support import declared, stylesheet


class PressedButtonTests(SimpleTestCase):
    _node = scripts.FailedChangeTests._node

    def test_each_spell_group_reports_when_it_is_hidden_and_shown_again(self):
        page = scripts._read('templates', 'chardata', 'spells.html')
        buttons = re.findall(r'<button\b[^>]*class="button-generic filter-button"[^>]*>', page)
        self.assertEqual(9, len(buttons))
        for button in buttons:
            self.assertIn('aria-pressed="true"', button)
        flags = page[page.index('var levelFilter'):page.index('var CRIT_IS_FRACTION')]
        start = page.index('$("#level-filter").on(')
        handlers = page[start:page.index('var sideBySide', start)]
        family = page.index('function familyFilter(')
        handlers += page[family:page.index('\n    });', family)]
        actual = self._node(flags + """
            var controls = {};
            function $(id) {
                if (typeof id !== 'string') return id;
                return controls[id] = {on(name, fn) { this.click = fn; },
                    attr(name, value) { if (name === 'aria-pressed') this.pressed = value; }};
            }
            function reloadSpells() {}
        """ + handlers + """
            var flags = () => [levelFilter, agiFilter, intFilter, chaFilter, strFilter, othersFilter,
                               hideDamageFamily, hideBuffFamily, hideUtilityFamily];
            var ids = ['level', 'agi', 'int', 'cha', 'str', 'other', 'damage-family',
                       'buff-family', 'utility-family'];
            console.log(JSON.stringify(ids.map((id, i) => {
                var button = controls['#' + id + '-filter'];
                button.click();
                var off = [button.pressed, flags()[i]];
                button.click();
                return off.concat([button.pressed, flags()[i]]);
            })));""")
        self.assertEqual([['false', True, 'true', False]] * 9, actual)
        selector = '#right-buttons .filter-button[aria-pressed="false"]'
        css = stylesheet('spells.css')
        self.assertEqual(('line-through', False), declared(css, selector, 'text-decoration'))
        for prop in ('width', 'padding', 'border', 'font-weight'):
            self.assertIsNone(declared(css, selector, prop))

    def test_the_saved_like_and_favorite_are_independent(self):
        source = scripts._read('templates', 'chardata', 'shared_builds.html')
        for kind in ('like', 'favorite'):
            tag = re.search(r'<button\b[^>]*data-vote-type="%s"[^>]*>' % kind, source).group()
            for liked in (True, False):
                build = {'user_liked': liked, 'user_favorited': not liked}
                rendered = Template(tag).render(Context({'build': build}))
                pressed = liked if kind == 'like' else not liked
                self.assertIn('aria-pressed="%s"' % str(pressed).lower(), rendered)

    def test_only_a_successful_vote_changes_the_pressed_state_and_count(self):
        source = scripts._read('templates', 'chardata', 'shared_builds.html')
        self.assertEqual([[False, 'false', 0], [True, 'true', 1], [True, 'true', 1],
                          [False, 'false', 0]], self._node(scripts._function(source, 'vote') + """
            var reply, count = 0, window = {groupedFigure: n => n};
            var button = {active: false, pressed: 'false', prop() {},
                hasClass() { return this.active; },
                toggleClass() { this.active = !this.active; return this; },
                attr(name, value) { if (name === 'aria-pressed') this.pressed = value; }};
            function $(el) {
                if (el === button) return el;
                return {text(n) { if (el === '#like-count-1') count = n; }};
            }
            $.ajax = options => reply = options.success;
            console.log(JSON.stringify([false, true, false, true].map(success => {
                vote(1, 'like', button);
                reply({success, like_count: button.active ? 0 : 1});
                return [button.active, button.pressed, count];
            })));"""))
