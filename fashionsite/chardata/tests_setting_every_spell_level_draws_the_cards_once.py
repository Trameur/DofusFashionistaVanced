# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Setting the level of many spells at once draws the damage cards one time; a click of the reader draws them at once."""
import re

from django.test import SimpleTestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts


class TheCardsAreDrawnOncePerActionTests(SimpleTestCase):

    _node = scripts.FailedChangeTests._node

    def test_a_filter_draws_once_and_a_click_on_a_level_draws_once(self):
        page = scripts._read('templates', 'chardata', 'spells.html')
        handler = re.search(r'^( *)dot\.click\(.*?^\1\}\);', page, re.S | re.M).group(0)
        functions = '\n'.join(scripts._function(page, name) for name in ('setDot', 'reloadSpells'))
        self.assertEqual({'filter': 1, 'click': 1, 'levels': {'A': 2, 'B': 2, 'C': 2}}, self._node("""
            var drawn = 0, handlers = {}, cells = {}, spells, spellLevel, buffStackForSpell;
            var spellDigests = [{name: 'A'}, {name: 'B'}, {name: 'C'}];
            var chain = {parent: () => chain, find: () => chain, removeClass: () => chain, addClass: () => chain,
                         attr: () => chain, empty: () => chain};
            var $ = () => chain;
            $.each = (list, each) => list.forEach((value, index) => each(index, value));
            function recalculateDamages() { drawn += 1; }
            function setCellContent() {}
            function canBeTicked() { return false; }
            function checkIfSpellToDisplay() { return true; }
            function detachFeedAds() {}
            function decideLevel() { return 2; }
            function click(name, extra) {
                handlers[name].call({}, {stopPropagation() {}}, ...(extra || []));
            }
            function createLines() {
                spellDigests.forEach(function(spell) {
                    var level = 2;
                    var dot = {click(handler) { handlers[spell.name] = handler; }};
                    """ + handler + """
                    cells[spell.name] = {header: {find: () => ({trigger: (_type, extra) => click(spell.name, extra)})}};
                });
            }
        """ + functions + """
            reloadSpells();
            var filter = drawn;
            click('B');
            console.log(JSON.stringify({filter: filter, click: drawn - filter, levels: spellLevel}));"""))
