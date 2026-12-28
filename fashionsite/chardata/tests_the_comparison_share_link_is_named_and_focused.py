import re
from unittest import skipIf

from django.template import Context, Template
from django.test import TestCase
from django.utils.translation import gettext, override

from chardata.node_for_tests import NODE, run_node
from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _function, _read


HARNESS = """
var events = [], hidden = true, value = '', link;
var field = {
    focus: function () { events.push(['focus', hidden, value]); },
    select: function () { events.push(['select', hidden, value]); }};
var document = {getElementById: function () { return field; }};
var window = {location: {search: '?made=1'}};
function $(selector) {
    return {hide: function () {}, show: function () { hidden = false; },
        val: function (text) { value = text; }, select: field.select};
}
$.post = function (url, body, done) {
    done('/compare/one-two/');
    return {fail: function () {}};
};
new Function('$', 'window', 'document', 'link', process.argv[1] + '\\nsetLinkSharing();')($, window, document, link);
console.log(JSON.stringify(events));
"""


class TheComparisonShareLinkIsNamedAndFocusedTests(TestCase):

    def test_the_read_only_share_field_has_a_translated_name(self):
        page = _read('templates', 'chardata', 'compare_sets.html')
        field = re.search(r'<input[^>]*id="link_sharing_url_text"[^>]*>', page).group()
        with override('fr'):
            rendered = Template('{% load i18n %}' + field).render(Context())
            self.assertIn('aria-label="%s"' % gettext('Public link'), rendered)
            self.assertIn('readonly', rendered)

    @skipIf(NODE is None, 'node is not installed')
    def test_the_new_url_is_focused_before_it_is_selected(self):
        page = _read('templates', 'chardata', 'compare_sets.html')
        source = _function(page, 'initLinkSharing') + '\n' + _function(page, 'setLinkSharing')
        self.assertEqual([['focus', False, '/compare/one-two/'],
                          ['select', False, '/compare/one-two/']], run_node(HARNESS, source, None))
