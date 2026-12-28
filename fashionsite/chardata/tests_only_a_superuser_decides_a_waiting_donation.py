# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Supporters tab shows what waits and what was linked, and only a superuser decides."""
from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings

from chardata import supporters
from chardata.kofi_fixtures import a_payload, an_account, send, with_webhook
from chardata.models import KofiDonation, KofiName, Supporter

ACTION = '/admin-supporter-action/'
TAB = '/admin-tools/?tab=supporters&fragment=1'


@with_webhook
class DecidingADonationTests(TestCase):

    def setUp(self):
        self.admin = User.objects.create_superuser('boss', 'boss@example.test', 'pw-42-solid')
        self.staff = User.objects.create_user('helper', 'helper@example.test', 'pw-42-solid', is_staff=True)
        self.donor = an_account('Willowfern42')
        self.client.force_login(self.admin)

    def donate(self, **changes):
        payload = a_payload(**changes)
        send(Client(), payload)
        return KofiDonation.objects.get(transaction_id=payload['kofi_transaction_id'])

    def post(self, action, donation, **data):
        return self.client.post(ACTION, dict(data, action=action, donation=donation.pk))

    def tab(self):
        return self.client.get(TAB).content.decode('utf-8')

    def test_everyone_else_gets_a_404(self):
        waiting = self.donate()
        linked = self.donate(from_name='Willowfern42')
        for user in (None, self.donor, self.staff):
            self.client.logout()
            if user:
                self.client.force_login(user)
            for action, donation in (('donation_link', waiting), ('donation_anonymous', waiting),
                                     ('donation_undo', linked)):
                with self.subTest(user=user, action=action):
                    self.assertEqual(404, self.post(action, donation,
                                                    account='#%d' % self.donor.pk).status_code)
        waiting.refresh_from_db()
        linked.refresh_from_db()
        self.assertEqual((KofiDonation.WAITING, KofiDonation.AUTOMATIC), (waiting.state, linked.state))

    def test_a_post_without_the_csrf_token_is_refused(self):
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.admin)
        answer = strict.post(ACTION, {'action': 'donation_anonymous', 'donation': self.donate().pk})
        self.assertEqual(403, answer.status_code)

    def test_the_tab_offers_the_candidates_then_the_undo(self):
        donation = self.donate(message='<b>hello</b>')
        html = self.tab()
        self.assertIn('data-account="#%d"' % self.donor.pk, html)
        self.assertIn('&lt;b&gt;hello&lt;/b&gt;', html)
        self.assertNotIn('data-donation-act="undo"', html)
        answer = self.post('donation_link', donation, account='#%d' % self.donor.pk).json()
        self.assertEqual(('Willowfern42', 1), (answer['name'], answer['coffees']))
        html = self.tab()
        self.assertIn('No donation waiting.', html)
        self.assertIn('linked by hand', html)
        self.assertIn('data-donation-act="undo"', html)
        self.assertTrue(self.post('donation_undo', donation, recipient=self.donor.pk).json()['success'])
        self.assertFalse(Supporter.objects.filter(user=self.donor).exists())
        self.assertFalse(KofiName.objects.exists())

    def test_a_name_typed_by_hand_links_and_an_unknown_one_does_not(self):
        other, donation = an_account('Reed'), self.donate()
        self.assertEqual(404, self.post('donation_link', donation, account='Neverheardof').status_code)
        self.assertEqual(404, self.post('donation_link', donation).status_code)
        self.assertEqual(200, self.post('donation_link', donation, account='reed').status_code)
        self.assertEqual(other, KofiDonation.objects.get().user)

    def test_a_decision_is_taken_once(self):
        donation = self.donate()
        self.assertEqual(200, self.post('donation_anonymous', donation).status_code)
        self.assertEqual(404, self.post('donation_anonymous', donation).status_code)
        self.assertEqual(404, self.post('donation_undo', donation).status_code)
        self.assertEqual([(None, 1)], list(Supporter.objects.values_list('user_id', 'coffees')))

    def test_a_donation_to_count_asks_for_its_coffees(self):
        for action in ('donation_link', 'donation_anonymous'):
            donation = self.donate(currency='USD')
            for bad in ('', '0', 'two'):
                with self.subTest(action=action, bad=bad):
                    self.assertEqual(400, self.post(action, donation, account='Willowfern42',
                                                    coffees=bad).status_code)
            self.assertIn('coffees to count', self.tab())
            self.assertEqual(4, self.post(action, donation, account='Willowfern42',
                                          coffees='4').json()['coffees'])

    def test_the_oldest_twenty_are_shown_with_the_total(self):
        for day in range(1, 23):
            self.donate(from_name='Reed%02dx' % day, timestamp='2026-11-%02dT10:00:00Z' % (31 - day if day > 1 else 30))
        html = self.tab()
        self.assertEqual(20, html.count('class="admin-card"'))
        self.assertIn('22 waiting, the 20 oldest shown', html)
        self.assertIn('Reed22x', html)
        self.assertNotIn('data-name="Reed01x"', html)

    def test_a_link_past_the_cap_is_refused_by_both_buttons(self):
        supporters.credit(supporters.MAX_COFFEES, user=self.donor)
        donation = self.donate()
        for posted in ({'action': 'donation_link', 'donation': donation.pk},
                       {'action': 'link', 'entry': donation.entry_id}):
            with self.subTest(posted=posted):
                answer = self.client.post(ACTION, dict(posted, account='Willowfern42'))
                self.assertEqual(400, answer.status_code)
                self.assertIn('cap', answer.json()['error'])

    def test_a_bad_donation_id_is_unknown(self):
        for posted in ('', 'x', '9' * 30, '0'):
            with self.subTest(posted=posted):
                self.assertEqual(404, self.client.post(ACTION, {
                    'action': 'donation_undo', 'donation': posted}).status_code)

    def test_the_tab_counts_what_waits_and_says_when_the_webhook_is_off(self):
        self.donate()
        page = self.client.get('/admin-tools/?tab=ads').content.decode('utf-8')
        self.assertRegex(page, r'Supporters\s*<span class="?admin-badge"?>1<')
        self.assertNotIn('webhook is off', self.tab())
        with override_settings(KOFI_WEBHOOK_TOKEN=''):
            self.assertIn('webhook is off', self.tab())
