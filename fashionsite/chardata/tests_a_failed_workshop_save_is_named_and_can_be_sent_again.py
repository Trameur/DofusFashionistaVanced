# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A failed workshop save names what is not saved and can be sent again."""

import json
import re

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase
from django.utils import translation
from django.utils.translation import gettext

from chardata.models import WorkshopItem
from chardata.tests_the_workshop_card_is_ready_only_when_every_row_is_met import (
    WorkshopJsPureFunctionTests)
from fashionistapulp.structure import get_structure

MSGIDS = (
    'Not saved: {names}',
    'The site did not answer correctly.',
    'Your session has ended. Log in again, then try again.',
    'The site refused this change.',
)

_run = WorkshopJsPureFunctionTests._run
del WorkshopJsPureFunctionTests


class SaveProblemTests(SimpleTestCase):

    _run = _run

    def _problem(self, **result):
        fields = {'ok': True, 'status': 200, 'redirected': False, 'parsed': True,
                  'data': {'success': True}}
        fields.update(result)
        return self._run('w.saveProblem(%s)' % json.dumps(fields))

    def test_an_accepted_save_has_no_problem(self):
        self.assertIsNone(self._problem())

    def test_the_login_page_and_a_403_mean_the_session_ended(self):
        self.assertEqual('session', self._problem(redirected=True, parsed=False, data={}))
        self.assertEqual('session', self._problem(ok=False, status=403, parsed=False, data={}))

    def test_a_server_failure_is_retried_and_a_refusal_is_not(self):
        self.assertEqual('network', self._problem(ok=False, status=503, parsed=False, data={}))
        self.assertEqual('network', self._problem(ok=False, status=429, parsed=False, data={}))
        self.assertEqual('refused', self._problem(ok=False, status=400, data={'error': 'x'}))
        self.assertEqual('refused', self._problem(data={}))

    def test_three_names_are_shown_and_the_rest_counted(self):
        self.assertEqual('a, b, c', self._run("w.unsavedSummary(['a', 'b', 'c'])"))
        self.assertEqual('a, b, c, +2', self._run("w.unsavedSummary(['a', 'b', 'c', 'd', 'e'])"))


class UnsavedNoticeTests(TestCase):

    def test_the_page_carries_the_hidden_notice_and_its_owner(self):
        user = User.objects.create_user('unsaved', 'unsaved@test.local', 'pw-unsaved-1')
        self.client.force_login(user)
        WorkshopItem.objects.create(
            user=user, item_id=next(iter(get_structure('dofus3').items_dict)),
            game_version='dofus3')
        html = self.client.get('/workshop/').content.decode('utf-8')
        notice = re.search(r'<div [^>]*id="?ws-unsaved"?[^>]*>', html).group(0)
        self.assertIn('hidden', notice)
        self.assertRegex(notice, 'role="?alert')
        self.assertIn('ws-unsaved-retry', html)
        wrapper = re.search(r'<div [^>]*workshop-wrapper[^>]*>', html).group(0)
        self.assertRegex(wrapper, r'data-user="?%d\b' % user.id)

    def test_its_texts_are_translated(self):
        for lang in ('fr', 'es', 'pt', 'de'):
            with translation.override(lang):
                for msgid in MSGIDS:
                    self.assertNotEqual(msgid, gettext(msgid), lang)
                self.assertIn('{names}', gettext(MSGIDS[0]))
