from django.test import TestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts
from chardata.tests_removing_a_build_from_the_basket_by_keyboard_keeps_the_focus_in_the_basket import _STUBS


class ComparisonWriteTests(TestCase):

    _node = scripts.FailedChangeTests._node

    def test_a_full_store_leaves_the_cart_empty_and_reports_failure(self):
        source = scripts._read('static', 'chardata', 'compare_tray.js')
        self.assertEqual(['failed', True, 'added', False], self._node(_STUBS + """
            var toast, write = localStorage.setItem;
            window.COMPARE_TRAY_CONFIG.i18n = {failed: 'failed', added: 'added'};
            document.body.appendChild = function(one) { toast = one; };
            function setTimeout() {}
        """ + source + """
            localStorage.setItem = function() { throw Error('full'); };
            window.FashionCompareTray.add({id: 13});
            var seen = [toast.textContent, cart.hidden];
            localStorage.setItem = write;
            window.FashionCompareTray.add({id: 13});
            console.log(JSON.stringify(seen.concat([toast.textContent, cart.hidden])));
        """))
