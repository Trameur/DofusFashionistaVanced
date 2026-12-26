from django.test import TestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts


class DraftTests(TestCase):

    _node = scripts.FailedChangeTests._node

    def test_only_an_unchanged_submission_is_cleared(self):
        page = scripts._read('templates', 'chardata', 'solution.html')
        actions = scripts._function(page, 'postComment') + '\n' + scripts._function(page, 'addBuildTag')
        self.assertEqual(['second', '', 'second', '', 'draft'], self._node(actions + """
            var apiBase = '', reply, field, seen = [];
            function appendComment() {}
            function $() {
                return {
                    val: function(value) { if (arguments.length) field = value; return field; },
                    find() { return this; }, prop() {}, text() { return this; }, hide() {},
                    attr() { return this; }, append() { return this; }, before() {}, addClass() { return this; }
                };
            }
            $.ajax = function(request) { reply = request.success; };
            function send(tag, next) {
                field = ' first ';
                if (tag) addBuildTag('first', field);
                else postComment({preventDefault() {}});
                field = next;
                reply({success: true, tag: {id: 4, name: 'first'}});
                seen.push(field);
            }
            send(false, 'second'); send(false, ' first ');
            send(true, 'second'); send(true, ' first ');
            field = 'draft'; addBuildTag('suggestion');
            reply({success: true, tag: {id: 5, name: 'suggestion'}});
            seen.push(field);
            console.log(JSON.stringify(seen));
        """))
