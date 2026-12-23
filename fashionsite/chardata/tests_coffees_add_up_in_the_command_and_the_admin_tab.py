# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Coffees are set or added by the owner only, by command or admin tab, one row per donor."""
import datetime
import io

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, TestCase
from django.utils import timezone

from chardata import kofi, supporters
from chardata.models import KofiName, Supporter, UserAlias

ACTION = '/admin-supporter-action/'


def _account(alias, username):
    user = User.objects.create_user(username, username if '@' in username else None, 'pw-42-solid')
    UserAlias.objects.create(user=user, alias=alias)
    return user


class TheCommandCountsCoffeesTests(TestCase):

    def setUp(self):
        self.donor = _account('Amberleaf', 'amber@example.test')

    def _run(self, *args):
        out = io.StringIO()
        call_command('supporter', *args, stdout=out)
        return out.getvalue()

    def _coffees(self):
        return Supporter.objects.get(user=self.donor).coffees

    def test_coffees_sets_the_total_and_add_coffees_adds(self):
        self._run('add', 'Amberleaf', '--coffees', '5', '--go')
        self.assertEqual(5, self._coffees())
        self._run('add', 'Amberleaf', '--add-coffees', '3', '--go')
        self.assertEqual(8, self._coffees())
        self._run('add', 'Amberleaf', '--coffees', '2', '--go')
        self.assertEqual(2, self._coffees())

    def test_flagging_again_adds_one_coffee_to_the_same_row(self):
        self._run('add', 'Amberleaf', '--go')
        self._run('add', 'Amberleaf', '--go')
        self.assertEqual(1, Supporter.objects.count())
        self.assertEqual(2, self._coffees())

    def test_without_go_nothing_changes(self):
        self._run('add', 'Amberleaf', '--coffees', '4', '--go')
        self.assertIn('would be flagged', self._run('add', 'Amberleaf', '--add-coffees', '3'))
        self.assertEqual(4, self._coffees())

    def test_a_count_that_is_not_a_positive_whole_number_is_refused(self):
        for bad in ('0', '-2', '1.5', 'many', str(supporters.MAX_COFFEES + 1)):
            with self.subTest(bad=bad), self.assertRaises(CommandError):
                self._run('add', 'Amberleaf', '--coffees', bad, '--go')
        self.assertFalse(Supporter.objects.exists())

    def test_set_and_add_together_are_refused(self):
        with self.assertRaises(CommandError):
            self._run('add', 'Amberleaf', '--coffees', '2', '--add-coffees', '1', '--go')

    def test_an_earlier_since_applies_to_a_flagged_account_with_or_without_a_total(self):
        self._run('add', 'Amberleaf', '--coffees', '5', '--since', '2026-12-10', '--go')
        for since, options, expected in (('2026-11-01', ('--coffees', '5'), '2026-11-01'),
                                         ('2026-12-12', ('--coffees', '5'), '2026-11-01'),
                                         ('2026-10-01', (), '2026-10-01')):
            with self.subTest(since=since, options=options):
                self._run('add', 'Amberleaf', '--since', since, *options, '--go')
                self.assertEqual(expected, Supporter.objects.get().since.isoformat())

    def test_a_since_before_2015_is_refused(self):
        with self.assertRaises(CommandError):
            self._run('add', 'Amberleaf', '--since', '2014-12-31', '--go')
        self.assertFalse(Supporter.objects.exists())

    def test_adding_past_the_cap_says_so(self):
        self._run('add', 'Amberleaf', '--coffees', str(supporters.MAX_COFFEES), '--go')
        self.assertIn('stopped at the cap', self._run('add', 'Amberleaf', '--go'))
        self.assertEqual(supporters.MAX_COFFEES, self._coffees())

    def test_a_kofi_name_is_remembered_only_with_go(self):
        self.assertIn('would be remembered', self._run('add', 'Amberleaf', '--kofi-name', 'Willowfern'))
        self.assertFalse(KofiName.objects.exists())
        self.assertIn('is remembered', self._run('add', 'Amberleaf', '--kofi-name', 'Willowfern', '--go'))
        self.assertEqual(self.donor.pk, kofi.sure_account('WILLOWFERN', ''))

    def test_a_refused_kofi_name_notes_nothing(self):
        kofi.remember('Willowfern', _account('Reed', 'reed@example.test'))
        for name, said in (('Willowfern', 'goes to Reed '), ('Anonymous', 'one donor'),
                           ('someone@example.test', 'one donor')):
            with self.subTest(name=name), self.assertRaisesRegex(CommandError, said):
                self._run('add', 'Amberleaf', '--kofi-name', name, '--go')
        self.assertFalse(Supporter.objects.exists())

    def test_the_list_shows_coffees_and_entries_without_an_account(self):
        self._run('add', 'Amberleaf', '--coffees', '6', '--go')
        supporters.add_anonymous(4, datetime.date(2026, 12, 2))
        listing = self._run('list')
        self.assertIn('Amberleaf\t6 coffees', listing)
        self.assertIn('-\tAnonymous\t4 coffees', listing)
        self.assertNotIn('@', listing)


class TheAdminTabCountsCoffeesTests(TestCase):

    def setUp(self):
        self.donor = _account('Amberleaf', 'amber@example.test')
        self.admin = User.objects.create_superuser('boss', 'boss@example.test', 'pw-42-solid')
        self.client.force_login(self.admin)

    def _post(self, **data):
        return self.client.post(ACTION, data)

    def test_add_adds_and_set_replaces_on_one_row(self):
        self.assertEqual(3, self._post(account='Amberleaf', action='add', coffees='3').json()['coffees'])
        self.assertEqual(5, self._post(account='Amberleaf', action='add', coffees='2').json()['coffees'])
        self.assertEqual(12, self._post(account='Amberleaf', action='set', coffees='12').json()['coffees'])
        self.assertEqual(1, Supporter.objects.count())

    def test_a_kofi_name_noted_with_a_donation_makes_the_next_one_recognised(self):
        for action in ('add', 'set'):
            KofiName.objects.all().delete()
            with self.subTest(action=action):
                answer = self._post(account='Amberleaf', action=action, coffees='2', kofi_name=' Willowfern ')
                self.assertTrue(answer.json()['remembered'])
                self.assertEqual([(self.donor.pk, True)], list(KofiName.objects.values_list('user_id', 'by_hand')))
                self.assertEqual(self.donor.pk, kofi.sure_account('willowf\u00e9rn', '', private=True))
        self.assertFalse(self._post(account='Amberleaf', action='add').json()['remembered'])

    def test_a_name_linked_by_itself_becomes_one_linked_by_hand(self):
        KofiName.objects.create(key=kofi.name_key('Willowfern'), user=self.donor)
        self._post(account='Amberleaf', action='add', kofi_name='Willowfern')
        self.assertTrue(KofiName.objects.get().by_hand)

    def test_a_kofi_name_of_another_account_stays_there_and_nothing_is_noted(self):
        holder = _account('holder@example.test', 'holder')
        kofi.remember('Willowfern', holder)
        for action in ('add', 'set'):
            with self.subTest(action=action):
                answer = self._post(account='Amberleaf', action=action, coffees='2', kofi_name='Willowfern')
                self.assertEqual(400, answer.status_code)
                self.assertIn('goes to Player%d (#%d)' % (holder.pk, holder.pk), answer.json()['error'])
                self.assertNotIn('@', answer.json()['error'])
        self.assertEqual(holder, KofiName.objects.get().user)
        self.assertFalse(Supporter.objects.exists())

    def test_a_generic_kofi_name_or_an_address_notes_nothing(self):
        for name in ('Ko-fi Supporter', 'Anonymous', '???', 'someone@example.test'):
            with self.subTest(name=name):
                self.assertEqual(400, self._post(account='Amberleaf', action='add', kofi_name=name).status_code)
        self.assertFalse(Supporter.objects.exists() or KofiName.objects.exists())

    def test_the_date_given_with_a_donation_starts_the_badge(self):
        self.assertEqual('2026-11-05', self._post(account='Amberleaf', action='add',
                                                  since='2026-11-05').json()['since'])
        self.assertEqual('2026-11-02', self._post(account='Amberleaf', action='set', coffees='4',
                                                  since='2026-11-02').json()['since'])
        for bad in ('2999-01-01', '2014-12-31', 'soon'):
            with self.subTest(bad=bad):
                self.assertEqual(400, self._post(account='Amberleaf', action='add', since=bad).status_code)
        self.assertEqual(4, Supporter.objects.get().coffees)

    def test_a_bad_count_changes_nothing(self):
        for bad in ('0', '-1', 'x', '2.5'):
            with self.subTest(bad=bad):
                self.assertEqual(400, self._post(account='Amberleaf', action='add', coffees=bad).status_code)
        self.assertFalse(Supporter.objects.exists())

    def test_a_total_needs_a_count_while_add_defaults_to_one(self):
        Supporter.objects.create(user=self.donor, coffees=40, since=datetime.date(2026, 12, 1))
        for data in ({}, {'coffees': ''}):
            with self.subTest(data=data):
                self.assertEqual(400, self._post(account='Amberleaf', action='set', **data).status_code)
                self.assertEqual(40, Supporter.objects.get().coffees)
        self.assertEqual(41, self._post(account='Amberleaf', action='add').json()['coffees'])

    def test_adding_or_linking_past_the_cap_says_so(self):
        cap = supporters.MAX_COFFEES
        self.assertFalse(self._post(account='Amberleaf', action='set', coffees=str(cap - 1)).json()['capped'])
        self.assertFalse(self._post(account='Amberleaf', action='add', coffees='1').json()['capped'])
        answer = self._post(account='Amberleaf', action='add', coffees='1').json()
        self.assertEqual((True, cap, cap), (answer['capped'], answer['coffees'], answer['cap']))
        entry = supporters.add_anonymous(2)
        self.assertTrue(self._post(action='link', entry=str(entry.pk), account='Amberleaf').json()['capped'])

    def test_a_number_too_long_for_an_id_is_refused(self):
        entry = supporters.add_anonymous(2)
        for digits in (19, 30, 5000):
            with self.subTest(digits=digits):
                self.assertEqual(404, self._post(account='#' + '9' * digits, action='add').status_code)
                self.assertEqual(404, self._post(account='Player' + '9' * digits, action='add').status_code)
                for action in ('link', 'remove_entry'):
                    self.assertEqual(404, self._post(action=action, entry='9' * digits,
                                                     account='Amberleaf').status_code)
        self.assertEqual([entry.pk], list(Supporter.objects.values_list('pk', flat=True)))

    def test_an_anonymous_entry_before_2015_is_refused(self):
        self.assertEqual(400, self._post(action='anonymous', since='2014-12-31').status_code)
        self.assertFalse(Supporter.objects.exists())
        self.assertEqual(200, self._post(action='anonymous', since='2015-01-01').status_code)

    def test_linking_onto_an_ended_row_brings_it_back(self):
        Supporter.objects.create(user=self.donor, coffees=5, since=datetime.date(2026, 1, 1),
                                 until=datetime.date(2026, 6, 1))
        entry = supporters.add_anonymous(2, datetime.date(2026, 12, 1))
        self._post(action='link', entry=str(entry.pk), account='Amberleaf')
        row = Supporter.objects.get()
        self.assertEqual((7, datetime.date(2026, 1, 1), None), (row.coffees, row.since, row.until))

    def test_linking_to_an_unknown_account_keeps_the_entry(self):
        entry = supporters.add_anonymous(2)
        answer = self._post(action='link', entry=str(entry.pk), account='Nobody')
        self.assertEqual(404, answer.status_code)
        self.assertEqual([(entry.pk, None, 2)],
                         list(Supporter.objects.values_list('pk', 'user_id', 'coffees')))

    def test_an_anonymous_entry_holds_only_coffees_and_a_date(self):
        answer = self._post(action='anonymous', coffees='4', since='2026-12-03', account='Amberleaf')
        self.assertEqual(200, answer.status_code)
        row = Supporter.objects.get()
        self.assertIsNone(row.user_id)
        self.assertEqual((4, datetime.date(2026, 12, 3)), (row.coffees, row.since))
        self.assertFalse(row.show_badge)
        self.assertFalse(row.show_on_list)

    def test_an_anonymous_entry_in_the_future_is_refused(self):
        tomorrow = timezone.localdate() + datetime.timedelta(days=1)
        self.assertEqual(400, self._post(action='anonymous', coffees='1', since=tomorrow.isoformat()).status_code)
        self.assertFalse(Supporter.objects.exists())

    def test_linking_an_entry_creates_the_account_row_and_drops_the_entry(self):
        entry = supporters.add_anonymous(4, datetime.date(2026, 11, 20))
        answer = self._post(action='link', entry=str(entry.pk), account='Amberleaf')
        self.assertEqual(200, answer.status_code)
        row = Supporter.objects.get()
        self.assertEqual((self.donor.pk, 4, datetime.date(2026, 11, 20)),
                         (row.user_id, row.coffees, row.since))
        self.assertNotIn('amber@example.test', answer.content.decode())

    def test_linking_merges_into_the_existing_row_keeping_the_earliest_day(self):
        Supporter.objects.create(user=self.donor, coffees=5, since=datetime.date(2026, 12, 10),
                                 show_badge=False, show_on_list=True)
        early = supporters.add_anonymous(2, datetime.date(2026, 11, 1))
        late = supporters.add_anonymous(3, datetime.date(2026, 12, 15))
        self._post(action='link', entry=str(early.pk), account='Amberleaf')
        self._post(action='link', entry=str(late.pk), account='#%d' % self.donor.pk)
        row = Supporter.objects.get()
        self.assertEqual((10, datetime.date(2026, 11, 1)), (row.coffees, row.since))
        self.assertEqual((False, True), (row.show_badge, row.show_on_list))

    def test_only_an_entry_without_an_account_can_be_linked_or_removed(self):
        flagged = Supporter.objects.create(user=self.donor, coffees=5, since=datetime.date(2026, 12, 1))
        other = _account('Birchleaf', 'birch@example.test')
        self.assertEqual(404, self._post(action='link', entry=str(flagged.pk), account='Birchleaf').status_code)
        self.assertEqual(404, self._post(action='remove_entry', entry=str(flagged.pk)).status_code)
        self.assertEqual(404, self._post(action='link', entry='999999', account='Birchleaf').status_code)
        self.assertEqual([self.donor.pk], list(Supporter.objects.values_list('user_id', flat=True)))
        self.assertFalse(Supporter.objects.filter(user=other).exists())

    def test_removing_an_entry_deletes_it(self):
        entry = supporters.add_anonymous(2)
        self.assertEqual(200, self._post(action='remove_entry', entry=str(entry.pk)).status_code)
        self.assertFalse(Supporter.objects.exists())

    def test_the_tab_lists_coffees_and_entries_without_an_account(self):
        Supporter.objects.create(user=self.donor, coffees=9, since=datetime.date(2026, 12, 1))
        entry = supporters.add_anonymous(4, datetime.date(2026, 12, 2))
        html = self.client.get('/admin-tools/', {'tab': 'supporters'}).content.decode()
        self.assertIn('<td data-label="Name">Amberleaf</td><td data-label="Coffees">9</td>', html)
        self.assertIn('<td data-label="Name">No account</td><td data-label="Coffees">4</td>', html)
        self.assertIn('data-entry="%d"' % entry.pk, html)
        self.assertIn('id="admin-anonymous-form"', html)


class OnlyASuperuserNotesCoffeesTests(TestCase):

    def test_every_new_action_answers_others_with_a_404(self):
        donor = _account('Amberleaf', 'amber@example.test')
        staff = User.objects.create_user('helper', 'helper@example.test', 'pw-42-solid', is_staff=True)
        entry = supporters.add_anonymous(2)
        posts = ({'action': 'add', 'account': 'Amberleaf', 'coffees': '5'},
                 {'action': 'set', 'account': 'Amberleaf', 'coffees': '5'},
                 {'action': 'anonymous', 'coffees': '5'},
                 {'action': 'link', 'entry': str(entry.pk), 'account': 'Amberleaf'},
                 {'action': 'remove_entry', 'entry': str(entry.pk)})
        for who in (None, donor, staff):
            client = Client()
            if who is not None:
                client.force_login(who)
            for data in posts:
                with self.subTest(who=who and who.username, action=data['action']):
                    self.assertEqual(404, client.post(ACTION, data).status_code)
        self.assertEqual([(None, 2)], list(Supporter.objects.values_list('user_id', 'coffees')))


class AnEntryWithoutAnAccountNeverGivesABadgeTests(TestCase):

    def test_an_entry_numbered_like_an_account_gives_that_account_no_badge(self):
        reader = _account('Cloverleaf', 'cloverleaf')
        flagged = _account('Amberleaf', 'amberleaf')
        Supporter.objects.create(user=flagged, since=datetime.date(2026, 12, 1))
        Supporter.objects.create(pk=reader.pk + 1000, user=None, coffees=3,
                                 since=datetime.date(2026, 12, 1), show_badge=True)
        namesake = User.objects.create_user('sorrelleaf', id=reader.pk + 1000)
        self.assertEqual({flagged.pk},
                         supporters.supporter_ids([None, reader.pk, namesake.pk, flagged.pk]))
        self.assertFalse(supporters.shows_badge(namesake))
        self.assertIsNone(supporters.own_row(namesake))
