import re

from django.test import SimpleTestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts
from chardata.modern_sheets import SHEETS
from chardata.tests_removing_a_build_from_the_basket_by_keyboard_keeps_the_focus_in_the_basket import _STUBS


class ComparisonMessageColourTests(SimpleTestCase):

    _node = scripts.FailedChangeTests._node

    def test_the_failed_class_comes_with_the_failure_and_goes_with_the_next_success(self):
        source = scripts._read('static', 'chardata', 'compare_tray.js')
        self.assertEqual(['cc-toast cc-toast-failed', 'cc-toast'], self._node(_STUBS + """
            var toast, seen = [], write = localStorage.setItem, find = document.getElementById;
            document.getElementById = function(id) { return id === 'cc-toast' ? toast : find(id); };
            document.body.appendChild = function(one) { toast = one; };
            function setTimeout() {}
        """ + source + """
            localStorage.setItem = function() { throw Error('full'); };
            window.FashionCompareTray.add({id: 13});
            seen.push(toast.className);
            localStorage.setItem = write;
            window.FashionCompareTray.add({id: 13});
            console.log(JSON.stringify(seen.concat(toast.className)));
        """))

    def test_the_sheet_of_every_page_colours_the_failure_after_the_success(self):
        sheet = scripts._read('static', 'chardata', SHEETS['shell'])
        colours = re.findall(r'\.cc-toast(?:-failed)?\{[^}]*?background:(#\w+)', sheet)
        self.assertEqual(2, len(colours))
        self.assertNotEqual(*colours)
