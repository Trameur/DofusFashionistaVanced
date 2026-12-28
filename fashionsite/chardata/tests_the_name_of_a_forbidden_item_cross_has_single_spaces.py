from django.test import TestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts


class CrossNameTests(TestCase):

    _node = scripts.FailedChangeTests._node

    def test_the_name_read_aloud_has_no_double_space_in_any_language(self):
        cross = scripts._function(scripts._read('static', 'chardata', 'setup.js'), 'crossFor')
        for language in ('de', 'en', 'es', 'fr', 'pt'):
            with self.subTest(language=language):
                catalogue = self.client.get('/jsi18n/', headers={'accept-language': language})
                label = self._node(catalogue.content.decode('utf-8') + """
                    var cross = 'icon', label, gettext = globalThis.gettext || django.gettext;
                    function $() { return {
                        attr(key, value) { if (key === 'aria-label') label = value; return this; },
                        append() { return this; }, on() { return this; }
                    }; }
                """ + cross + """
                    crossFor({id: 4, name: 'Cloud hood'});
                    console.log(JSON.stringify(label));
                """)
                self.assertTrue(label.endswith(' Cloud hood'), label)
                self.assertNotIn('  ', label)
