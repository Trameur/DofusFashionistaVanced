# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Stored imports and screenshots go once past the days the privacy page gives, without anybody running a command."""

import datetime
import io
from unittest import mock

from django.core.cache import cache
from django.core.management import call_command
from django.db.utils import OperationalError
from django.test import TestCase
from django.utils import timezone

from chardata import import_capture
from chardata.models import ImportAttempt, ImportAttemptImage
BROWSER = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:130.0) Gecko/20100101 Firefox/130.0'


class AnExpiredImportGoesWithTheNextOne(TestCase):

    def setUp(self):
        cache.clear()

    def _attempt(self, nonce, days):
        attempt = ImportAttempt.objects.create(nonce=nonce, source='text', page_version='dofus3', text='x')
        shot = ImportAttemptImage.objects.create(attempt=attempt, image=b'x', size=1, width=1, height=1)
        created = timezone.now() - datetime.timedelta(days=days)
        ImportAttempt.objects.filter(pk=attempt.pk).update(created=created)
        ImportAttemptImage.objects.filter(pk=shot.pk).update(created=created)
        return attempt

    def test_the_next_import_drops_what_is_too_old_and_keeps_the_rest(self):
        self._attempt('old', import_capture.CONTENT_DAYS + 1)
        self._attempt('middle', import_capture.IMAGE_DAYS + 1)
        self._attempt('recent', import_capture.IMAGE_DAYS - 1)
        self.client.post('/import/text/', {'text': 'Gelano'}, HTTP_USER_AGENT=BROWSER)
        kept = set(ImportAttempt.objects.values_list('nonce', flat=True))
        self.assertNotIn('old', kept)
        self.assertLessEqual({'middle', 'recent'}, kept)
        self.assertEqual(3, len(kept), 'the new import is stored')
        self.assertEqual(['recent'], list(ImportAttemptImage.objects.values_list('attempt__nonce', flat=True)))

    def test_one_import_drops_a_bounded_number(self):
        for number in range(3):
            self._attempt('old%d' % number, import_capture.CONTENT_DAYS + 1)
        with mock.patch.object(import_capture, 'PURGE_PER_IMPORT', 2):
            import_capture._drop_the_expired()
        self.assertEqual(1, ImportAttempt.objects.count())

    def test_an_attempt_waits_for_its_last_screenshot(self):
        attempt = self._attempt('old', import_capture.CONTENT_DAYS + 1)
        for _more in range(3):
            shot = ImportAttemptImage.objects.create(attempt=attempt, image=b'x', size=1, width=1, height=1)
            ImportAttemptImage.objects.filter(pk=shot.pk).update(created=attempt.created
                                                                 - datetime.timedelta(days=365))
        with mock.patch.object(import_capture, 'PURGE_PER_IMPORT', 3):
            import_capture._drop_the_expired()
            self.assertEqual((1, 1), (ImportAttempt.objects.count(), ImportAttemptImage.objects.count()))
            import_capture._drop_the_expired()
        self.assertEqual(0, ImportAttempt.objects.count())

    def test_an_import_is_recorded_when_the_old_ones_cannot_be_dropped(self):
        self._attempt('old', import_capture.CONTENT_DAYS + 1)
        broken = mock.Mock(atomic=mock.Mock(side_effect=OperationalError('lock wait timeout')))
        with (mock.patch.object(import_capture, 'transaction', broken),
              self.assertLogs('chardata.import_capture', 'WARNING')):
            page = self.client.post('/import/text/', {'text': 'Gelano'}, HTTP_USER_AGENT=BROWSER)
        self.assertEqual(200, page.status_code)
        self.assertEqual(2, ImportAttempt.objects.count())

    def test_the_command_keeps_the_attempt_of_a_recent_screenshot(self):
        attempt = self._attempt('old', import_capture.CONTENT_DAYS + 1)
        ImportAttemptImage.objects.create(attempt=attempt, image=b'y', size=1, width=1, height=1)
        call_command('purge_import_attempts', '--apply', stdout=io.StringIO())
        self.assertEqual([b'y'], [bytes(shot.image) for shot in ImportAttemptImage.objects.all()])

    def test_a_build_made_while_the_screenshot_was_read_keeps_it_out(self):
        attempt = ImportAttempt.objects.create(nonce='busy', source='text', page_version='dofus3')

        def read(_upload):
            import_capture.confirm('busy')
            return b'x', 1, 1

        with mock.patch.object(import_capture, '_png', side_effect=read):
            self.assertEqual((0, False), import_capture.store_images(attempt.pk, ['shot']))
        self.assertEqual(0, ImportAttemptImage.objects.count())

    def test_an_import_already_made_takes_no_screenshot(self):
        attempt = ImportAttempt.objects.create(nonce='done', source='text', page_version='dofus3',
                                               confirmed_at=timezone.now())
        with mock.patch.object(import_capture, '_png', return_value=(b'x', 1, 1)):
            self.assertEqual((0, False), import_capture.store_images(attempt.pk, ['shot']))
            ImportAttempt.objects.update(confirmed_at=None)
            self.assertEqual((1, False), import_capture.store_images(attempt.pk, ['shot']))
