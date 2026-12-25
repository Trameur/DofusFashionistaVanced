# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A report belongs to the submitted comment, even after the dialog is used again."""

from django.test import SimpleTestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts


class ReportDialogTests(SimpleTestCase):

    _node = scripts.FailedChangeTests._node

    def test_the_first_report_only_removes_its_own_comment(self):
        source = scripts._read('templates', 'chardata', 'solution.html')
        start = source.index('var _reportTarget')
        handler = source[start:source.index("$(document).on('keydown'", start)]
        self.assertEqual([['[data-comment-id="1"]'], True, ''], self._node("""
            var document = {}, apiBase = '', visible, error, submit, posts = [], removed = [];
            function $(name) {
                return {on: function(event, key, fn) { submit = fn; }, val: function() {}, prop: function() {},
                        text: function(t) { if (name === '#report_error') error = t; return '2'; },
                        show: function() { visible = true; }, hide: function() { visible = false; },
                        remove: function() { removed.push(name); }};
            }
            $.ajax = function(call) { posts.push(call); };
        """ + handler + """
            openReportModal(null, 1); submit(); closeReportModal();
            openReportModal(null, 2); submit(); closeReportModal();
            openReportModal(null, 2);
            posts[0].success({success: true, auto_hidden: true, comment_id: 1});
            posts[1].error({responseJSON: {error: 'old'}});
            console.log(JSON.stringify([removed, visible, error]));"""))
