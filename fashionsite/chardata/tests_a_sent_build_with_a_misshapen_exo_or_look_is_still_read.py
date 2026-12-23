# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A build another site sends with an exo or a look of the wrong shape is read without it, and says so."""
import json

from django.core.cache import cache
from django.test import TestCase

from chardata.tests_the_build_validator_answers_with_documented_codes import URL, _good

MISSHAPEN = ([], ['ap'], {}, {'ap': True}, 1, 1.5, True, 'nope')


class AMisshapenFieldIsLeftOutTests(TestCase):

    def _answer(self, payload):
        cache.clear()
        answer = self.client.post(URL + '?lang=en', json.dumps(payload), content_type='application/json')
        self.assertEqual(200, answer.status_code)
        report = answer.json()
        self.assertTrue(report['valid'])
        return report

    def test_an_exo_that_is_no_name_is_refused_on_its_piece(self):
        for value in MISSHAPEN:
            payload = _good()
            first = payload['items'][0]
            payload['items'][0] = dict(first if isinstance(first, dict) else {'id': first}, exo=value)
            with self.subTest(value=value):
                self.assertIn({'code': 'exo_not_on_piece', 'path': 'items[0].exo'},
                              [{key: one[key] for key in ('code', 'path')} for one in self._answer(payload)['warnings']])

    def test_colors_or_slots_that_are_no_list_are_ignored(self):
        for field in ('colors', 'hidden'):
            for value in (1, 1.5, True, 'hat', {'hat': True}):
                with self.subTest(field=field, value=value):
                    report = self._answer(dict(_good(), look={field: value}))
                    self.assertIn({'code': 'look_ignored', 'path': 'look.' + field},
                                  [{key: one[key] for key in ('code', 'path')} for one in report['warnings']])
                    self.assertIsNone(report['look'])
