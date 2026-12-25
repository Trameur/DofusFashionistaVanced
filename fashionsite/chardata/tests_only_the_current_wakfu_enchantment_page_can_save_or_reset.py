# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import json
from unittest.mock import patch

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts
from chardata import wakfu_enchant, wakfu_enchant_view
from chardata.wakfu_solution_for_tests import ResultPageCase


class ManualEnchantmentTests(ResultPageCase):
    def post(self, action, result, points=0):
        payload = {'result': result, 'aptitudes': {'1': points}}
        with patch.object(wakfu_enchant_view, '_reading', return_value={'problems': []}):
            return self.client.post(self.path('enchant') + action + '/', json.dumps(payload),
                                    content_type='application/json')

    def test_one_page_can_save_again_and_the_other_cannot_erase_it(self):
        snap = wakfu_enchant.stored_result(self.char)
        old = wakfu_enchant.revision(snap)
        first = self.post('save', old, 2)
        self.assertEqual(200, first.status_code)
        for action in ('save', 'reset'):
            stale = self.post(action, old, 3)
            self.assertEqual((409, 'stale'), (stale.status_code, stale.json()['error']))
            self.char.refresh_from_db()
            self.assertEqual({1: 2}, wakfu_enchant.choices_of(self.char, snap).aptitudes)
        token = first.json()['result']
        for action, points in (('save', 3), ('reset', 0), ('save', 4), ('save', 5)):
            answer = self.post(action, token, points)
            self.assertEqual(200, answer.status_code)
            token = answer.json()['result']
            self.char.refresh_from_db()
            self.assertEqual(wakfu_enchant.revision(snap, self.char), token)
            self.assertEqual({1: points} if points else {},
                             wakfu_enchant.choices_of(self.char, snap).aptitudes)

    def test_an_edit_after_the_request_read_is_checked_under_the_lock(self):
        snap = wakfu_enchant.stored_result(self.char)
        read = wakfu_enchant_view.get_char_or_raise

        def late(request, char_id):
            earlier = read(request, char_id)
            choices = wakfu_enchant.solver_choices(snap)._replace(aptitudes={1: 2})
            wakfu_enchant.save(self.char, snap, choices)
            return earlier

        with patch.object(wakfu_enchant_view, 'get_char_or_raise', late):
            response = self.post('reset', wakfu_enchant.revision(snap))
        self.assertEqual(409, response.status_code)
        self.char.refresh_from_db()
        self.assertEqual({1: 2}, wakfu_enchant.choices_of(self.char, snap).aptitudes)

    def test_quick_clicks_send_the_choices_at_each_click_with_the_last_answer(self):
        source = scripts._read('static', 'chardata', 'wakfu-enchant.js')
        sent = scripts.FailedChangeTests._node(
            self, scripts._function(source, 'post') + """
            var writes = Promise.resolve(), seen = [], data = {result: 'a', urls: {preview: 'p'}};
            function send(url, payload) {
                seen.push([url, payload.result, payload.points]);
                return {status: 200, result: String(seen.length)};
            }
            var body = {result: 'a', points: 2};
            post('save', body);
            body.points = 3;
            post('save', body);
            post('reset', {result: data.result});
            post('save', body).then(function () { console.log(JSON.stringify(seen)); });""")
        self.assertEqual([['save', 'a', 2], ['save', '1', 3], ['reset', '2', None],
                          ['save', '3', 3]], sent)
