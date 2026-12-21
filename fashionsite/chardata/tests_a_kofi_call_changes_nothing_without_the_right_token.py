# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Only a call holding the configured token is read, and no call leaves its private parts behind."""
import io
import json
import logging
import time
from contextlib import contextmanager
from unittest import mock

from django.contrib.auth.models import User
from django.core import mail
from django.test import Client, SimpleTestCase, TestCase, override_settings

from chardata import kofi, kofi_view
from chardata.kofi_fixtures import HOOK, TOKEN, a_payload, an_account, send, with_webhook
from chardata.models import KofiDonation, SiteSetting, Supporter

FORM = 'application/x-www-form-urlencoded'


@contextmanager
def the_console():
    """What the handlers of the site's own LOGGING print."""
    printed = io.StringIO()
    handlers = {handler for name in ('', 'chardata.kofi', 'django.request')
                for handler in logging.getLogger(name).handlers
                if isinstance(handler, logging.StreamHandler)}
    with mock.patch.multiple('logging.StreamHandler', flush=lambda self: None):
        kept = {handler: handler.setStream(printed) for handler in handlers}
        try:
            yield printed
        finally:
            for handler, stream in kept.items():
                handler.setStream(stream)


class _NothingNoted(TestCase):

    def assertNothingNoted(self):
        self.assertFalse(KofiDonation.objects.exists())
        self.assertFalse(Supporter.objects.exists())


class NoTokenNoEndpointTests(_NothingNoted):

    @override_settings(KOFI_WEBHOOK_TOKEN='')
    def test_it_answers_404_to_every_method_and_token(self):
        self.assertEqual(404, self.client.get(HOOK).status_code)
        for token in ('', TOKEN):
            self.assertEqual(404, send(self.client, a_payload(verification_token=token)).status_code)
        self.assertNothingNoted()


@with_webhook
class ARefusedCallChangesNothingTests(_NothingNoted):

    def test_a_wrong_missing_or_odd_token_gets_a_200_and_nothing_else(self):
        for token in ('wrong', '', None, 7, [TOKEN], chr(0xd800), TOKEN + ' '):
            with self.subTest(token=ascii(token)):
                self.assertEqual(200, send(self.client, a_payload(verification_token=token)).status_code)
        without = a_payload()
        del without['verification_token']
        self.assertEqual(200, send(self.client, without).status_code)
        self.assertNothingNoted()

    def test_an_unreadable_body_gets_a_200(self):
        bodies = (b'', b'data=', b'data=%7B', b'data=[]', bytes([255, 254]), b'data=' + b'[' * 20000,
                  b'{' * 9, b'other=1', b'&'.join([b'a=1'] * 50))
        for body in bodies:
            with self.subTest(body=body[:12]):
                self.assertEqual(200, self.client.post(HOOK, body, content_type=FORM).status_code)
        self.assertNothingNoted()

    def test_a_body_past_the_limit_is_not_read(self):
        with mock.patch.object(kofi_view.json, 'loads') as loads:
            self.assertEqual(200, self.client.post(
                HOOK, b'data=' + b'a' * kofi_view.MAX_BODY, content_type=FORM).status_code)
        loads.assert_not_called()

    def test_a_verified_call_with_a_bad_field_is_dropped(self):
        for changes in ({'amount': 'three'}, {'amount': '-3'}, {'amount': 'NaN'}, {'amount': None},
                        {'amount': '1e400'}, {'kofi_transaction_id': None},
                        {'kofi_transaction_id': 'a' * 65}, {'kofi_transaction_id': 'a b'}):
            with self.subTest(changes=changes), self.assertLogs('chardata.kofi_view', 'ERROR'):
                self.assertEqual(200, send(self.client, a_payload(**changes)).status_code)
        self.assertNothingNoted()

    def test_a_read_is_refused(self):
        self.assertEqual(405, self.client.get(HOOK).status_code)


@with_webhook
class AVerifiedCallTests(TestCase):

    def test_it_needs_no_csrf_token_and_no_login(self):
        self.assertEqual(200, send(Client(enforce_csrf_checks=True), a_payload()).status_code)
        self.assertEqual(1, KofiDonation.objects.count())

    def test_a_json_body_is_read_too(self):
        self.client.post(HOOK, json.dumps(a_payload()), content_type='application/json')
        self.assertEqual(1, KofiDonation.objects.count())

    def test_only_donations_and_subscription_payments_count(self):
        for kind, counted in (('Donation', 1), ('Subscription', 1), ('Shop Order', 0),
                              ('Commission', 0), ('Something New', 0), (None, 0), ([], 0)):
            with self.subTest(kind=kind):
                before = KofiDonation.objects.count()
                self.assertEqual(200, send(self.client, a_payload(type=kind)).status_code)
                self.assertEqual(before + counted, KofiDonation.objects.count())

    def test_the_test_button_is_noted_and_counts_for_nothing(self):
        for kind in ('Donation', 'Subscription', 'Shop Order'):
            send(self.client, a_payload(type=kind, kofi_transaction_id=kofi.TEST_TRANSACTION))
        self.assertFalse(KofiDonation.objects.exists())
        self.assertFalse(Supporter.objects.exists())
        self.assertRegex(SiteSetting.objects.get(key=kofi.TEST_SETTING).value, '^20[0-9]{2}-')

    def test_no_email_no_amount_and_no_token_is_stored(self):
        send(self.client, a_payload(amount='41.37', message='write to donor@example.test please'))
        send(self.client, a_payload(from_name='donor@example.test', amount='41.37'))
        self.assertEqual(['Willowfern', ''],
                         list(KofiDonation.objects.order_by('pk').values_list('kofi_name', flat=True)))
        for row in KofiDonation.objects.values():
            for secret in ('donor@', '41.37', 'EUR', TOKEN, 'ko-fi.com'):
                self.assertNotIn(secret, repr(row))

    @override_settings(ADMINS=['errors@example.test'], DEBUG=False)
    def test_a_failure_asks_for_another_try_and_tells_nothing_private(self):
        payload = a_payload(message='a private word', amount='41.37')
        with (mock.patch.object(kofi, 'record', side_effect=RuntimeError('a private word')),
              the_console() as printed):
            self.assertEqual(503, send(self.client, payload).status_code)
        mails = [m.subject + m.body + ''.join(part for part, _type in getattr(m, 'alternatives', ()))
                 for m in mail.outbox]
        self.assertTrue(any('RuntimeError' in one for one in mails), mails)
        self.assertIn('RuntimeError', printed.getvalue())
        for secret in (TOKEN, 'donor@', '41.37', 'a private word', 'a+private', 'Willowfern'):
            self.assertNotIn(secret, printed.getvalue() + ' '.join(mails))
        self.assertEqual(200, send(self.client, payload).status_code)
        self.assertEqual(1, KofiDonation.objects.count())

    def test_no_call_logs_the_payload(self):
        an_account('Willowfern')
        with self.assertLogs('', 'DEBUG') as logs, self.assertLogs('chardata.kofi', 'DEBUG') as refusals:
            send(self.client, a_payload(message='a private word'))
            send(self.client, a_payload(message='a private word', verification_token='wrong-token'))
            send(self.client, a_payload(message='a private word', amount='bad'))
        for secret in (TOKEN, 'wrong-token', 'donor@', 'a private word', 'Willowfern'):
            self.assertNotIn(secret, ' '.join(logs.output + refusals.output))


@with_webhook
@override_settings(ADMINS=['errors@example.test'])
class ARefusedCallIsSeenByTheOwnerTests(TestCase):

    def test_each_reason_is_printed_by_the_site_logging_kept_for_the_tab_and_never_mailed(self):
        for payload, reason in ((a_payload(verification_token='wrong'), 'wrong token'),
                                (['not an object'], 'unreadable call'),
                                (a_payload(type='Shop Order'), 'payment type that does not count')):
            with self.subTest(reason=reason):
                with the_console() as printed:
                    send(self.client, payload)
                self.assertIn('WARNING [chardata.kofi', printed.getvalue())
                self.assertIn(reason, printed.getvalue())
                self.assertRegex(SiteSetting.objects.get(key=kofi.REFUSED_SETTING).value,
                                 '^20[0-9-]{8} [0-9:]{5} UTC, ' + reason + '$')
        self.assertEqual([], mail.outbox)

    def test_a_verified_donation_that_cannot_be_read_is_mailed(self):
        with the_console():
            send(self.client, a_payload(amount='bad'))
        self.assertEqual(1, len(mail.outbox))
        self.assertIn('look for it on Ko-fi', SiteSetting.objects.get(key=kofi.REFUSED_SETTING).value)

    def test_the_tab_shows_the_last_refused_call(self):
        self.client.force_login(User.objects.create_superuser('boss', 'boss@example.test', 'pw-42-solid'))
        send(Client(), a_payload(verification_token='wrong'))
        html = self.client.get('/admin-tools/?tab=supporters&fragment=1').content.decode('utf-8')
        self.assertRegex(html, r'Last refused call: 20[0-9-]{8} [0-9:]{5} UTC, wrong token\.')


class AHostileTextIsReadQuicklyTests(SimpleTestCase):

    def test_no_name_or_message_takes_long(self):
        everyone = [kofi.Account(number, name, name) for number, name in enumerate(('oakmoss', 'a b', 'aaa'))]
        for text in ('@' * 30000, 'a@' * 15000, 'a@a' * 10000, 'a.' * 15000 + '@', 'pseudo ' * 4000,
                     'pseudo' + ' site' * 6000, 'pseudo:' * 4000, '=' * 30000, 'aaa ' * 7000,
                     'dofusfashionista.gg/' * 1500, 'dofusfashionista.gg/' + 'a/' * 15000,
                     ' ' * 30000, '%' * 30000, '\ufdfa' * 30000):
            with self.subTest(text=ascii(text[:12])):
                started = time.monotonic()
                payment = kofi.read_payment(a_payload(from_name=text, message=text))
                kofi._mentions(payment.message, everyone)
                self.assertLess(time.monotonic() - started, 2)

    def test_an_address_is_dropped_wherever_it_stands(self):
        for text in ('donor@example.test', 'x donor@example.test, y', '<donor@example.test>',
                     'a@donor@example.test', 'donor@example.test@x', 'b ' * 995 + 'donor@example.test'):
            with self.subTest(text=text[-30:]):
                payment = kofi.read_payment(a_payload(from_name=text, message=text))
                self.assertNotIn('donor', payment.message + payment.name)
