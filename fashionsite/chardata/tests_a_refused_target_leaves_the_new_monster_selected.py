from django.test import TestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts


class MonsterChoiceTests(TestCase):

    _node = scripts.FailedChangeTests._node

    def test_a_refusal_during_the_delay_only_clears_its_own_target(self):
        page = scripts._read('templates', 'chardata', 'spells.html')
        functions = '\n'.join(scripts._function(page, name) for name in (
            'sendBestCombo', 'showCombo', 'setTarget', 'forgetTarget'))
        self.assertEqual([['m7.1'] * 3, [''] * 3], self._node(functions + """
            var comboTarget = 'b8', comboPending = null, comboRequest, comboTimer, reply, url, saved;
            var document = {dispatchEvent() {}};
            function Event() {}
            function rememberTarget(token) { saved = token; }
            function showTargetInUrl(token) { url = token; }
            function refreshBestCombo() { comboTimer = 1; }
            function comboPayload() { return {target: comboTarget}; }
            function comboSignature(data) { return data.target; }
            function askForTurn(request, success) { reply = success; }
            function getCsrfToken() { return ''; }
            function setComboBusy() {}
            function figure(value) { return value; }
            function showTurnUnfinished() {}
            function showSaved() {}
            function showTargetMode() {}
            function showTheirTurn() {}
            function $() { return {
                length: 1, show() {}, hasClass() { return false; }, data() { return ''; },
                text() { return this; }, attr() { return this; }, removeAttr() { return this; },
                children() { return this; }, find() { return this; }, empty() { return this; }
            }; }
            $.each = function() {};
            var refused = {best_combo: {}, target_refused: true};
            sendBestCombo();
            setTarget('m7.1');
            reply(refused);
            var first = [comboTarget, url, saved];
            sendBestCombo();
            reply(refused);
            console.log(JSON.stringify([first, [comboTarget, url, saved]]));
        """))
