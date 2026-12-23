# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An import attempt keeps what was pasted when it fails or leaves something out, never who pasted it, and counts once across workers."""

import datetime
import io
import json

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, override_settings
from django.utils import timezone

from chardata import fashionista_build, import_capture, text_build_view
from chardata.models import Char, ImportAttempt, ImportAttemptImage, ImportSourceHit
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import (
    ALL_SITES, BROWSER, LINK, _ImportPage, _hidden, _names)


def _png_with_a_secret():
    from PIL import Image
    from PIL.PngImagePlugin import PngInfo
    info = PngInfo()
    info.add_text('Author', 'secret-author-name')
    out = io.BytesIO()
    Image.new('RGB', (40, 30), (200, 10, 10)).save(out, format='PNG', pnginfo=info)
    return SimpleUploadedFile('shot.png', out.getvalue(), content_type='image/png')


def _jpeg_with_a_profile_and_exif(size=(40, 30)):
    from PIL import Image
    exif = Image.Exif()
    exif[0x010e] = 'secret-camera-note'
    out = io.BytesIO()
    Image.new('RGB', size, (10, 200, 10)).save(
        out, format='JPEG', icc_profile=b'secret-icc-profile' * 8, exif=exif.tobytes())
    return SimpleUploadedFile('shot.jpg', out.getvalue(), content_type='image/jpeg')


def _png_chunks(data):
    chunks, at = [], 8
    while at < len(data):
        length = int.from_bytes(data[at:at + 4], 'big')
        chunks.append(data[at + 4:at + 8])
        at += 12 + length
    return chunks


def _attempt():
    return ImportAttempt.objects.get()


def _imported():
    return sorted((row.source, row.attempts, row.imported)
                  for row in ImportSourceHit.objects.all())


@override_settings(BUILD_SITES_ENABLED=ALL_SITES)
class AFailedImportKeepsWhatWasPastedTests(_ImportPage):

    def test_a_paste_with_no_item_keeps_its_text_and_its_unread_lines(self):
        text = 'Nothing here matches any item at all\nqqqq zzzz wwww'
        self._post({'text': text})
        row = _attempt()
        self.assertEqual(('text', 'error', 'no_item'), (row.source, row.outcome, row.reason))
        self.assertEqual(text, row.text)
        self.assertIn('qqqq zzzz wwww', row.unread['ignored'])
        self.assertEqual('dofus3', row.page_version)
        self.assertEqual('en', row.language)

    def test_a_refused_link_keeps_the_link_and_its_reason(self):
        self._read_build_returns(reason='not_found')
        self._post({'text': LINK + '#fragment'})
        row = _attempt()
        self.assertEqual(('link_failed', 'dofusbook.net', 'not_found'),
                         (row.source, row.host, row.reason))
        self.assertEqual(LINK, row.link)

    def test_a_link_we_cannot_read_keeps_the_link(self):
        self._post({'text': 'https://unknown-builds.example.net/b/42'})
        row = _attempt()
        self.assertEqual(('link_unknown', 'not_a_link'), (row.source, row.reason))
        self.assertEqual(['https://unknown-builds.example.net/b/42'], row.unread['links'])

    def test_a_full_import_keeps_no_text(self):
        text = '\n'.join(_names(2))
        self._preview_then_confirm(text)
        row = _attempt()
        self.assertEqual(('imported', '', ''), (row.outcome, row.text, row.link))
        self.assertIsNotNone(row.confirmed_at)

    def test_a_partial_import_keeps_its_text_and_the_lines_it_left_out(self):
        text = '\n'.join(_names(2) + ['Some line that is no item qqqq'])
        self._preview_then_confirm(text)
        row = _attempt()
        self.assertEqual('partial', row.outcome)
        self.assertEqual(text, row.text)
        self.assertEqual(['Some line that is no item qqqq'], row.unread['ignored'])
        self.assertEqual(2, row.summary['items'])

    def test_with_capture_off_the_attempt_is_counted_without_what_was_pasted(self):
        with self.settings(IMPORT_CAPTURE_CONTENT=False):
            self._post({'text': 'Nothing here matches any item at all'})
        row = _attempt()
        self.assertEqual(('', '', {}), (row.text, row.link, row.unread))
        self.assertEqual('no_item', row.reason)

    def test_no_address_user_agent_or_account_is_stored(self):
        member = User.objects.create_user('member', 'm@example.com', 'pw')
        self.client.force_login(member)
        self._post({'text': 'Nothing here matches any item at all'},
                   agent=BROWSER)
        columns = {field.name for field in ImportAttempt._meta.get_fields()}
        for forbidden in ('ip', 'address', 'user', 'user_id', 'user_agent', 'agent',
                          'session', 'session_key'):
            self.assertNotIn(forbidden, columns)
        row = _attempt()
        stored = json.dumps([str(getattr(row, field.attname))
                             for field in ImportAttempt._meta.concrete_fields])
        for piece in (BROWSER, 'Chrome', '127.0.0.1', 'member', 'm@example.com'):
            self.assertNotIn(piece, stored)
        self.assertTrue(row.logged_in)


@override_settings(BUILD_SITES_ENABLED=ALL_SITES)
class AnImportIsCountedOnceAcrossWorkersTests(_ImportPage):

    def test_a_repeated_preview_on_another_worker_is_one_attempt(self):
        text = '\n'.join(_names(2))
        self._open()
        self._post({'text': text})
        cache.clear()
        self._post({'text': text})
        self.assertEqual([('text', 1, 0)], _imported())
        self.assertEqual(1, ImportAttempt.objects.count())

    def test_a_second_confirm_on_another_worker_imports_nothing_more(self):
        text = '\n'.join(_names(2))
        _preview, token = self._preview_then_confirm(text)
        cache.clear()
        again = self._post({'text': text, 'confirm': '1', 'char_class': 'Iop',
                            'level': '200', 'count_token': token})
        self.assertEqual(302, again.status_code)
        self.assertEqual([('text', 1, 1)], _imported())

    def _confirm(self, text):
        self._open()
        preview = self._post({'text': text})
        return {'text': text, 'confirm': '1', 'char_class': 'Iop', 'level': '200',
                'count_token': _hidden(preview, 'count_token')[0]}

    def test_a_second_confirm_with_the_same_class_and_level_opens_the_first_build(self):
        text = '\n'.join(_names(2))
        confirm = self._confirm(text)
        first = self._post(confirm)
        second = self._post(confirm)
        self.assertEqual(1, Char.objects.count())
        self.assertEqual(first['Location'], second['Location'])

    def test_a_second_confirm_with_another_class_makes_a_new_build_counted_once(self):
        text = '\n'.join(_names(2))
        confirm = self._confirm(text)
        first = self._post(confirm)
        second = self._post(dict(confirm, char_class='Cra',
                                 replace_guest_build=str(Char.objects.get().pk)))
        self.assertEqual(302, second.status_code)
        self.assertNotEqual(first['Location'], second['Location'])
        self.assertEqual(['Cra', 'Iop'], sorted(Char.objects.values_list('char_class', flat=True)))
        self.assertEqual([('text', 1, 1)], _imported())

    def test_a_second_confirm_with_another_level_makes_a_new_build_counted_once(self):
        text = '\n'.join(_names(2))
        confirm = self._confirm(text)
        self._post(confirm)
        self._post(dict(confirm, level='199', replace_guest_build=str(Char.objects.get().pk)))
        self.assertEqual([199, 200], sorted(Char.objects.values_list('level', flat=True)))
        self.assertEqual([('text', 1, 1)], _imported())

    def test_a_build_of_another_game_version_is_not_reopened(self):
        text = '\n'.join(_names(2))
        confirm = self._confirm(text)
        self._post(confirm)
        Char.objects.update(game_version='dofus2')
        self._post(dict(confirm, replace_guest_build=str(Char.objects.get().pk)))
        self.assertEqual(2, Char.objects.count())
        self.assertEqual([('text', 1, 1)], _imported())

    def test_another_visitor_with_the_token_gets_no_one_elses_build(self):
        text = '\n'.join(_names(2))
        _preview, token = self._preview_then_confirm(text)
        other = Client()
        other.get('/import/text/', HTTP_USER_AGENT=BROWSER)
        other.post('/import/text/', {'text': text, 'confirm': '1', 'char_class': 'Iop',
                                     'level': '200', 'count_token': token},
                   HTTP_USER_AGENT=BROWSER)
        self.assertEqual(2, Char.objects.count())
        self.assertEqual([('text', 1, 1)], _imported())


class TheDeveloperPageExamplesAreNotPartnerSendsTests(_ImportPage):

    def test_an_example_link_counts_under_api_example(self):
        data = fashionista_build.encode_link_data(fashionista_build.example_payload('dofus3'))
        self.client.get('/import/build/', {'data': data}, HTTP_USER_AGENT=BROWSER)
        self.assertEqual([('api_example', '', 'dofus3')],
                         [(row.source, row.host, row.game_version)
                          for row in ImportSourceHit.objects.all()])

    def test_a_refused_sent_build_keeps_its_code_and_what_was_sent(self):
        try:
            fashionista_build.decode_link_data('!!!not-base64!!!')
            expected = None
        except fashionista_build.FormatError as error:
            expected = error.reason
        self.assertIsNotNone(expected)
        self.client.get('/import/build/', {'data': '!!!not-base64!!!'},
                        HTTP_USER_AGENT=BROWSER)
        row = _attempt()
        self.assertEqual(('api', 'error', expected), (row.source, row.outcome, row.reason))
        self.assertEqual('!!!not-base64!!!', row.text)


class ARetroDofusCreatorLinkKeepsItsHostTests(_ImportPage):

    def test_the_counter_tells_the_retro_subdomain_from_the_main_site(self):
        self.assertEqual('retro.dofuscreator.com',
                         text_build_view._site_name('https://retro.dofuscreator.com/projet/abc'))
        self.assertEqual('dofuscreator.com',
                         text_build_view._site_name('https://www.dofuscreator.com/projets'))
        self.assertEqual('github.io', text_build_view._site_name('https://alice.github.io/b'))


class TheScreenshotIsSentOnlyWithTheBoxTickedTests(_ImportPage):

    TEXT = 'qqqq misread line'

    def _send(self, shots=None, **data):
        return self._post(dict({'text': self.TEXT, 'used_screenshot': '1',
                                'ocr_language': 'fr',
                                'shot': shots or [_png_with_a_secret()]}, **data))

    def test_without_the_ticked_box_no_image_is_stored(self):
        self._send()
        self.assertEqual(('screenshot', 'fr', self.TEXT),
                         (_attempt().source, _attempt().ocr_language, _attempt().text))
        self.assertEqual(0, ImportAttemptImage.objects.count())

    def test_with_capture_off_no_image_is_stored(self):
        with self.settings(IMPORT_CAPTURE_CONTENT=False):
            self._send(shot_consent='1')
        self.assertEqual(0, ImportAttemptImage.objects.count())

    def test_a_paste_that_is_no_screenshot_stores_no_image(self):
        self._post({'text': self.TEXT, 'shot_consent': '1', 'shot': _png_with_a_secret()})
        self.assertEqual(0, ImportAttemptImage.objects.count())

    def test_the_ticked_box_stores_the_image_on_the_attempt_of_the_same_post(self):
        self._send(shot_consent='1')
        row = _attempt()
        self.assertEqual(('screenshot', 'fr', self.TEXT), (row.source, row.ocr_language, row.text))
        self.assertEqual([row.pk], [shot.attempt_id for shot in ImportAttemptImage.objects.all()])

    def test_an_image_cannot_exist_without_its_attempt(self):
        self.assertFalse(ImportAttemptImage._meta.get_field('attempt').null)
        self.assertNotIn('report', {field.name for field in ImportAttemptImage._meta.get_fields()})

    def test_the_old_separate_upload_address_is_gone(self):
        self.assertEqual(404, self.client.post('/import/screenshot-report/', {
            'consent': '1', 'shot': _png_with_a_secret()}).status_code)
        self.assertEqual(0, ImportAttemptImage.objects.count())

    def test_no_more_than_three_images_are_kept_per_attempt(self):
        self._send([_png_with_a_secret() for _shot in range(5)], shot_consent='1')
        self.assertEqual(import_capture.MAX_IMAGES, ImportAttemptImage.objects.count())

    def test_something_that_is_no_image_is_refused(self):
        self._send([SimpleUploadedFile('x.png', b'<svg onload=alert(1)>', 'image/png')],
                   shot_consent='1')
        self.assertEqual(0, ImportAttemptImage.objects.count())

    def test_an_unknown_ocr_language_is_not_stored(self):
        self._post({'text': self.TEXT, 'used_screenshot': '1', 'ocr_language': '<script>'})
        self.assertEqual('', _attempt().ocr_language)

    def test_a_complete_import_deletes_its_screenshots(self):
        text = '\n'.join(_names(2))
        self._open()
        preview = self._post({'text': text, 'used_screenshot': '1', 'shot_consent': '1',
                              'shot': _png_with_a_secret()})
        self.assertEqual(1, ImportAttemptImage.objects.count())
        self._post({'text': text, 'used_screenshot': '1', 'confirm': '1',
                    'char_class': 'Iop', 'level': '200',
                    'count_token': _hidden(preview, 'count_token')[0]})
        self.assertEqual('imported', _attempt().outcome)
        self.assertEqual(0, ImportAttemptImage.objects.count())

    def test_a_partial_import_keeps_its_screenshots(self):
        text = '\n'.join(_names(2) + [self.TEXT])
        self._open()
        preview = self._post({'text': text, 'used_screenshot': '1', 'shot_consent': '1',
                              'shot': _png_with_a_secret()})
        self._post({'text': text, 'used_screenshot': '1', 'confirm': '1',
                    'char_class': 'Iop', 'level': '200',
                    'count_token': _hidden(preview, 'count_token')[0]})
        self.assertEqual('partial', _attempt().outcome)
        self.assertEqual(1, ImportAttemptImage.objects.count())


class TheSiteKeepsADailyCeilingOfScreenshotsTests(_ImportPage):

    NOTICE = 'We already have all the screenshots we can keep today'

    def _send(self, text):
        return self._post({'text': text, 'used_screenshot': '1', 'shot_consent': '1',
                           'shot': _png_with_a_secret()})

    def test_past_the_daily_image_count_nothing_more_is_stored_and_the_page_says_so(self):
        with self.settings(IMPORT_SHOTS_PER_DAY=1):
            self.assertNotContains(self._send('qqqq first misread line'), self.NOTICE)
            page = self._send('qqqq second misread line')
        self.assertEqual(200, page.status_code)
        self.assertContains(page, self.NOTICE)
        self.assertEqual(1, ImportAttemptImage.objects.count())
        self.assertEqual(2, ImportAttempt.objects.count())

    def test_past_the_daily_bytes_nothing_more_is_stored(self):
        self._send('qqqq first misread line')
        stored = ImportAttemptImage.objects.get().size
        with self.settings(IMPORT_SHOT_BYTES_PER_DAY=stored + 1):
            page = self._send('qqqq second misread line')
        self.assertContains(page, self.NOTICE)
        self.assertEqual(1, ImportAttemptImage.objects.count())

    def test_images_older_than_a_day_leave_room_again(self):
        with self.settings(IMPORT_SHOTS_PER_DAY=1):
            self._send('qqqq first misread line')
            ImportAttemptImage.objects.update(
                created=timezone.now() - datetime.timedelta(hours=25))
            self.assertNotContains(self._send('qqqq second misread line'), self.NOTICE)
        self.assertEqual(2, ImportAttemptImage.objects.count())

    def test_the_ceilings_are_settings(self):
        from django.conf import settings
        self.assertGreater(settings.IMPORT_SHOTS_PER_DAY, 0)
        self.assertGreater(settings.IMPORT_SHOT_BYTES_PER_DAY, 0)


class AStoredScreenshotCarriesNoMetadataTests(_ImportPage):

    def _stored(self, upload):
        self._open()
        self._post({'text': 'qqqq misread line', 'used_screenshot': '1',
                    'shot_consent': '1', 'shot': upload})
        return bytes(ImportAttemptImage.objects.get().image)

    def test_a_png_text_chunk_is_dropped(self):
        from PIL import Image
        stored = self._stored(_png_with_a_secret())
        self.assertNotIn(b'secret-author-name', stored)
        with Image.open(io.BytesIO(stored)) as image:
            self.assertEqual(('PNG', (40, 30)), (image.format, image.size))
            self.assertEqual({}, {key: value for key, value in image.info.items()
                                  if key not in ('dpi',)})

    def test_an_icc_profile_and_exif_are_dropped(self):
        stored = self._stored(_jpeg_with_a_profile_and_exif())
        self.assertNotIn(b'secret-icc-profile', stored)
        self.assertNotIn(b'secret-camera-note', stored)
        chunks = _png_chunks(stored)
        for chunk in (b'iCCP', b'eXIf', b'tEXt', b'iTXt', b'zTXt'):
            self.assertNotIn(chunk, chunks)

    def test_a_quantized_png_carries_no_profile_either(self):
        from PIL import Image
        noise = Image.effect_noise((1600, 1200), 120).convert('RGB')
        out = io.BytesIO()
        noise.save(out, format='JPEG', quality=95, icc_profile=b'secret-icc-profile' * 8)
        upload = SimpleUploadedFile('noise.jpg', out.getvalue(), 'image/jpeg')
        png = import_capture._png(upload)
        if png is not None:
            self.assertNotIn(b'iCCP', _png_chunks(png[0]))
            self.assertNotIn(b'secret-icc-profile', png[0])


class TheImageReaderRefusesWhatItShouldNotDecodeTests(_ImportPage):

    def _upload(self, image, image_format, name='shot.img'):
        out = io.BytesIO()
        image.save(out, format=image_format)
        return SimpleUploadedFile(name, out.getvalue(), 'application/octet-stream')

    def test_an_image_over_sixteen_million_pixels_is_refused(self):
        from PIL import Image
        self.assertLessEqual(import_capture.MAX_IMAGE_PIXELS, 16 * 1000 * 1000)
        self.assertIsNone(import_capture._png(
            self._upload(Image.new('L', (5000, 3300)), 'PNG')))

    def test_a_format_outside_the_list_is_refused(self):
        from PIL import Image
        self.assertIsNone(import_capture._png(
            self._upload(Image.new('RGB', (40, 30)), 'TIFF')))

    def test_a_large_jpeg_is_stored_within_the_side_limit(self):
        from PIL import Image
        png = import_capture._png(self._upload(Image.new('RGB', (3200, 2400), (9, 9, 9)), 'JPEG'))
        self.assertIsNotNone(png)
        self.assertLessEqual(max(png[1], png[2]), import_capture.MAX_IMAGE_SIDE)


class ALinkSecretIsNeverStoredTests(_ImportPage):

    def test_secret_looking_parameters_and_the_fragment_are_dropped_from_the_link(self):
        self._read_build_returns(reason='not_found')
        self._post({'text': LINK + '?id=5&Access_Token=abc&APIKEY=k&sig=s&lang=fr#frag'})
        row = _attempt()
        self.assertEqual(LINK + '?id=5&lang=fr', row.link)
        for secret in ('abc', 'APIKEY', 'sig=', 'frag'):
            self.assertNotIn(secret, row.link)
            self.assertNotIn(secret, row.text)

    def test_the_same_rule_holds_inside_a_pasted_text(self):
        text = ('Nothing here matches any item at all\n'
                'see https://unknown-builds.example.net/b/42?session_id=zz&b=1#x and '
                'dofusbook.net/fr/equipement/1?authCode=yy&password=pw&code=c')
        self._post({'text': text})
        row = _attempt()
        self.assertIn('https://unknown-builds.example.net/b/42?b=1 and', row.text)
        self.assertIn('dofusbook.net/fr/equipement/1', row.text)
        stored = row.text + json.dumps(row.unread) + row.link
        for secret in ('zz', 'yy', 'pw', 'code=c', '#x', 'session_id', 'password'):
            self.assertNotIn(secret, stored)

    def test_a_link_without_secrets_is_kept_as_it_was(self):
        self.assertEqual('https://d-bk.net/fr/d/abc?x=1&y=2',
                         import_capture.scrub('https://d-bk.net/fr/d/abc?x=1&y=2'))
        self.assertEqual('Gelano, Coiffe du Bouftou',
                         import_capture.scrub('Gelano, Coiffe du Bouftou'))


class ThePasteFingerprintLastsAnHourTests(_ImportPage):

    def test_the_fingerprint_is_kept_one_hour(self):
        self.assertEqual(1, import_capture.HASH_HOURS)

    def test_a_fingerprint_over_an_hour_old_is_blanked_by_the_next_attempt(self):
        self._post({'text': 'Nothing here matches any item at all'})
        ImportAttempt.objects.update(created=timezone.now() - datetime.timedelta(minutes=61))
        self._post({'text': 'Something else that matches nothing qqqq'})
        old, new = ImportAttempt.objects.order_by('created')
        self.assertEqual('', old.paste_hash)
        self.assertNotEqual('', new.paste_hash)
        self.assertNotEqual('', old.text)


class ThePurgeIsADryRunByDefaultTests(_ImportPage):

    def _old_rows(self):
        self._post({'text': 'Nothing here matches any item at all'})
        long_ago = timezone.now() - datetime.timedelta(days=import_capture.CONTENT_DAYS + 1)
        ImportAttempt.objects.update(created=long_ago)
        ImportAttemptImage.objects.create(attempt=_attempt(), image=b'x', size=1,
                                          width=1, height=1)
        ImportAttemptImage.objects.update(
            created=timezone.now() - datetime.timedelta(days=import_capture.IMAGE_DAYS + 1))

    def test_without_apply_nothing_is_deleted(self):
        self._old_rows()
        out = io.StringIO()
        call_command('purge_import_attempts', stdout=out)
        self.assertIn('dry run', out.getvalue())
        self.assertEqual(1, ImportAttempt.objects.count())
        self.assertEqual(1, ImportAttemptImage.objects.count())

    def test_with_apply_what_is_past_retention_goes(self):
        self._old_rows()
        call_command('purge_import_attempts', '--apply', stdout=io.StringIO())
        self.assertEqual(0, ImportAttempt.objects.count())
        self.assertEqual(0, ImportAttemptImage.objects.count())

    def test_a_screenshot_past_thirty_days_goes_while_its_attempt_stays(self):
        self._post({'text': 'Nothing here matches any item at all'})
        ImportAttemptImage.objects.create(attempt=_attempt(), image=b'x', size=1,
                                          width=1, height=1)
        ImportAttemptImage.objects.update(
            created=timezone.now() - datetime.timedelta(days=import_capture.IMAGE_DAYS + 1))
        call_command('purge_import_attempts', '--apply', stdout=io.StringIO())
        self.assertEqual(0, ImportAttemptImage.objects.count())
        self.assertEqual(1, ImportAttempt.objects.count())

    def test_a_recent_attempt_stays_and_its_hour_old_hash_is_blanked(self):
        self._post({'text': 'Nothing here matches any item at all'})
        ImportAttempt.objects.update(created=timezone.now() - datetime.timedelta(hours=2))
        call_command('purge_import_attempts', '--apply', stdout=io.StringIO())
        row = _attempt()
        self.assertEqual('', row.paste_hash)
        self.assertNotEqual('', row.text)


class TheImportFailuresTabIsStaffOnlyTests(_ImportPage):

    def _superuser(self):
        return User.objects.create_superuser('boss', 'b@example.com', 'pw')

    def test_a_visitor_and_a_member_get_a_404_everywhere(self):
        self._post({'text': 'Nothing here matches any item at all'})
        row = _attempt()
        shot = ImportAttemptImage.objects.create(attempt=row, image=b'x', size=1,
                                                 width=1, height=1)
        member = Client()
        member.force_login(User.objects.create_user('member', 'm@example.com', 'pw'))
        for client in (Client(), member):
            self.assertEqual(404, client.get('/admin-tools/', {'tab': 'import_failures'}).status_code)
            self.assertEqual(404, client.post(
                '/admin-tools/import-failures/%d/reread/' % row.pk).status_code)
            self.assertEqual(404, client.post(
                '/admin-tools/import-failures/%d/delete/' % row.pk).status_code)
            self.assertEqual(404, client.get(
                '/admin-tools/import-failures/image/%d.png' % shot.pk).status_code)
        self.assertEqual(1, ImportAttempt.objects.count())

    def test_the_tab_shows_the_paste_and_filters_by_reason(self):
        self._post({'text': 'Nothing here matches any item at all'})
        self._post({'text': 'https://unknown-builds.example.net/b/42'})
        today = timezone.localdate().isoformat()
        admin = Client()
        admin.force_login(self._superuser())
        page = admin.get('/admin-tools/', {'tab': 'import_failures', 'to': today})
        self.assertContains(page, 'Nothing here matches any item at all')
        self.assertContains(page, 'unknown-builds.example.net')
        filtered = admin.get('/admin-tools/', {'tab': 'import_failures', 'to': today,
                                               'reason': 'no_item'})
        self.assertContains(filtered, 'Nothing here matches any item at all')
        self.assertNotContains(filtered, 'https://unknown-builds.example.net/b/42')

    def test_re_read_runs_the_current_reader_and_creates_nothing(self):
        text = '\n'.join(_names(2) + ['qqqq misread line'])
        self._post({'text': text})
        row = _attempt()
        admin = Client()
        admin.force_login(self._superuser())
        answer = admin.post('/admin-tools/import-failures/%d/reread/' % row.pk)
        self.assertEqual(200, answer.status_code)
        result = answer.json()
        self.assertEqual(2, len(result['matched']))
        self.assertEqual(['qqqq misread line'], result['ignored'])
        self.assertEqual(0, Char.objects.count())
        self.assertEqual(1, ImportAttempt.objects.count())

    def test_a_sent_screenshot_is_served_as_a_png_that_cannot_be_sniffed(self):
        self._post({'text': 'Nothing here matches any item at all'})
        shot = ImportAttemptImage.objects.create(attempt=_attempt(), image=b'png-bytes',
                                                 size=9, width=1, height=1)
        admin = Client()
        admin.force_login(self._superuser())
        answer = admin.get('/admin-tools/import-failures/image/%d.png' % shot.pk)
        self.assertEqual('image/png', answer['Content-Type'])
        self.assertEqual('nosniff', answer['X-Content-Type-Options'])
        self.assertIn('no-store', answer['Cache-Control'])
