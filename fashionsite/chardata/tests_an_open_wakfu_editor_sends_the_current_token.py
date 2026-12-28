# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from django.test import SimpleTestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts


class CurrentTokenTests(SimpleTestCase):
    def sent(self, script, name, call):
        page = """
            var document = {cookie: 'csrftoken=first', addEventListener: function() {},
                            querySelectorAll: function() { return []; }};
            var window = {addEventListener: function() {}}, $ = {ajaxPrefilter: function() {}};
        """ + scripts._read('static', 'chardata', 'fresh_token.js')
        source = scripts._read('static', 'chardata', script)
        return scripts.FailedChangeTests._node(self, page + scripts._function(source, name) + """
            var csrf = 'page', token = 'page', seen = [];
            function FormData() { this.append = function(key, value) { this[key] = value; }; }
            function fetch(url, options) {
                seen.push(options.headers ? options.headers['X-CSRFToken'] : options.body.csrfmiddlewaretoken);
                return new Promise(function() {});
            }
            %s; document.cookie = 'theme=dark; csrftoken=second'; %s; document.cookie = ''; %s;
            console.log(JSON.stringify(seen));""" % (call, call, call))

    def test_each_request_reads_the_cookie_and_falls_back_to_the_page(self):
        for script, name, call in (('wakfu-enchant.js', 'send', "send('/', {})"),
                                   ('wakfu-inventory.js', 'post', "post('/', {})")):
            with self.subTest(script=script):
                self.assertEqual(['first', 'second', 'page'], self.sent(script, name, call))
