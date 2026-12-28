from django.test import TestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts


class CopyTests(TestCase):

    _node = scripts.FailedChangeTests._node

    def test_a_denied_clipboard_leaves_the_text_selected_unless_the_fallback_copies_it(self):
        dofus = scripts._read('templates', 'chardata', 'solution.html')
        wakfu = scripts._read('static', 'chardata', 'wakfu-tools.js')
        for game, source, name in (('dofus', dofus, 'copyBuildText'), ('wakfu', wakfu, 'copy')):
            with self.subTest(game=game):
                self.assertEqual([[True, False], [True, False], [True, True]], self._node("""
                    (function() {
                    var navigator = {clipboard: {writeText() { return {then(ok, fail) { fail(); }}; }}};
                    var window = {setTimeout() {}}, selected, works, feedback = '';
                    var sheetAsked = false, copyWaits = false, savingOverrides = {};
                    var input = {value: 'code', focus() {}, removeAttribute() {}, select() { selected = true; }};
                    var button = {textContent: 'copy', getAttribute() { return 'done'; },
                                  parentNode: {querySelector() { return input; }}};
                    var document = {getElementById() { return input; }, execCommand() {
                        if (works === null) throw Error('denied');
                        return works;
                    }};
                    function $() { return {text(value) { feedback = value; }}; }
                """ + scripts._function(source, name) + """
                    console.log(JSON.stringify([false, null, true].map(function(result) {
                        selected = false; works = result;
                        """ + name + """(button);
                        return [selected, Boolean(feedback) || button.textContent === 'done'];
                    })));
                    })();
                """))

    def test_a_denied_clipboard_leaves_the_code_of_the_shared_card_selected_without_confirming(self):
        source = scripts._read('templates', 'chardata', 'build_card_script.html')
        self.assertEqual([[True, ''], [True, ''], [True, 'Copied']], self._node("""
            var navigator = {clipboard: {writeText() { return {then(ok, fail) { fail(); }}; }}};
            var window = {}, panel = {dataset: {copied: 'Copied'}}, selected, works, feedback;
            var code = {focus() {}, select() { selected = true; }};
            var document = {execCommand() {
                if (works === null) throw Error('denied');
                return works;
            }};
            function say(text) { feedback = text; }
        """ + scripts._function(source, 'copyText') + """
            console.log(JSON.stringify([false, null, true].map(function(result) {
                selected = false; works = result; feedback = 'Copied';
                copyText('link');
                return [selected, feedback];
            })));
        """))
