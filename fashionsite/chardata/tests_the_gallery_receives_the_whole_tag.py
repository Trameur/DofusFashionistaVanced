# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The gallery gets the same complete tag from a new chip and from a saved one."""
import re

from django.template import Context, Template
from django.test import SimpleTestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts


class GalleryTagTests(SimpleTestCase):

    _node = scripts.FailedChangeTests._node

    def test_an_ampersand_is_part_of_the_normalized_tag(self):
        for page in ('solution.html', 'shared_builds.html'):
            source = scripts._read('templates', 'chardata', page)
            link = re.search(r'\?tag={{[^}]+}}', source).group(0)
            self.assertEqual('?tag=a%26b', Template(link).render(Context({'tag': {'slug': 'a&b'}})))
        source = scripts._read('templates', 'chardata', 'solution.html')
        self.assertEqual('/retro/sharedbuilds/?tag=a%26b', self._node("""
            var apiBase = '/retro', href;
            function $() {
                return {addClass: function() { return this; }, text: function() { return this; },
                        attr: function(k, v) { if (k === 'href') href = v; return this; },
                        append: function() { return this; }, before: function() {}, val: function() {}};
            }
            $.ajax = function(call) {
                call.success({success: true, tag: {id: 7, name: 'a&b', display_name: 'A&B'}});
            };
        """ + scripts._function(source, 'addBuildTag') + """
            addBuildTag('A&B');
            console.log(JSON.stringify(href));"""))
