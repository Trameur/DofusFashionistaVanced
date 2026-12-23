# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A donation counts once, and reaches an account by itself only when one account alone fits."""
import datetime
from unittest import mock

from django.contrib.admin import site
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from chardata import kofi, supporters
from chardata.account_deletion import destroy_account
from chardata.kofi_fixtures import a_build, a_payload, an_account, send, with_webhook
from chardata.models import KofiDonation, KofiName, Supporter
from chardata.tests_a_page_counts_once_a_browser_reports_it import read_and_report


class _Donations(TestCase):

    def donate(self, **changes):
        payload = a_payload(**changes)
        self.assertEqual(200, send(self.client, payload).status_code)
        return KofiDonation.objects.get(transaction_id=payload['kofi_transaction_id'])

    def coffees_of(self, user):
        return Supporter.objects.filter(user=user).values_list('coffees', flat=True).first()

    def assertWaits(self, donation):
        self.assertEqual((KofiDonation.WAITING, None), (donation.state, donation.user))

    def assertLinked(self, user, donation):
        self.assertEqual((KofiDonation.AUTOMATIC, user, '', None),
                         (donation.state, donation.user, donation.message, donation.entry))


@with_webhook
class ADonationCountsOnceTests(_Donations):

    def test_a_replayed_transaction_counts_once(self):
        donor = an_account('Willowfern')
        payload = a_payload(amount='6')
        for _delivery in range(3):
            self.assertEqual(200, send(self.client, payload).status_code)
        self.assertEqual(1, KofiDonation.objects.count())
        self.assertEqual(2, self.coffees_of(donor))

    def test_a_delivery_landing_while_another_is_handled_counts_once(self):
        an_account('Willowfern')
        for name in ('Willowfern', 'Nobodyknown'):
            with self.subTest(name=name):
                Supporter.objects.all().delete()
                payload = a_payload(from_name=name)
                decide = kofi.sure_account

                def after_the_other_delivery(*args):
                    with mock.patch.object(kofi, 'sure_account', decide):
                        send(self.client, payload)
                    return decide(*args)

                with mock.patch.object(kofi, 'sure_account', after_the_other_delivery):
                    self.assertEqual(200, send(self.client, payload).status_code)
                self.assertEqual(1, KofiDonation.objects.filter(
                    transaction_id=payload['kofi_transaction_id']).count())
                self.assertEqual([1], list(Supporter.objects.values_list('coffees', flat=True)))


@with_webhook
class TheCoffeeCountTests(_Donations):

    def test_an_amount_buys_whole_coffees_and_at_least_one(self):
        for amount, coffees in (('3.00', 1), ('8.99', 2), ('9', 3), ('0.50', 1), (6, 2)):
            with self.subTest(amount=amount):
                self.assertEqual(coffees, self.donate(amount=amount).coffees)

    def test_the_price_setting_takes_a_comma(self):
        with override_settings(KOFI_COFFEE_PRICE='2,50'):
            self.assertEqual(2, self.donate(amount='5').coffees)

    def test_a_price_that_is_no_number_leaves_the_count_to_a_hand(self):
        for price in ('three', '0', '-1', 'NaN'):
            with self.subTest(price=price), override_settings(KOFI_COFFEE_PRICE=price):
                self.assertIsNone(self.donate().coffees)

    def test_another_currency_waits_for_a_count_even_with_a_known_name(self):
        donor = an_account('Willowfern')
        self.donate()
        waiting = self.donate(currency='USD', amount='30')
        self.assertWaits(waiting)
        self.assertIsNone(waiting.coffees)
        self.assertEqual(1, self.coffees_of(donor))
        self.assertEqual(1, Supporter.objects.count())
        with self.assertRaises(kofi.CountNeeded):
            kofi.link(waiting.pk, donor)
        kofi.link(waiting.pk, donor, 9)
        self.assertEqual(10, self.coffees_of(donor))

    def test_the_day_is_the_one_of_the_donation_and_never_in_the_future(self):
        self.assertEqual(datetime.date(2026, 12, 20), self.donate().day)
        today = timezone.localdate()
        for stamp in ('2999-01-01T00:00:00Z', '2026-13-45T00:00:00Z', 'soon', None):
            with self.subTest(stamp=stamp):
                self.assertEqual(today, self.donate(timestamp=stamp).day)


@with_webhook
class AnAccountIsLinkedOnlyWithoutDoubtTests(_Donations):

    def test_the_same_name_after_folding_links(self):
        donor = an_account('Willowférn')
        self.assertLinked(donor, self.donate(from_name=' WILLOWFERN '))
        self.assertEqual(1, self.coffees_of(donor))

    def test_a_generic_name_links_through_the_message_and_is_not_remembered(self):
        donor = an_account('Oak Moss')
        for message in ('pseudo : oak moss, merci !', 'My username on the site: "Oak Moss"',
                        'nombre en el sitio = Oak Moss', 'Benutzername: @Oak Moss',
                        'https://dofusfashionista.gg/user/Oak%20Moss/',
                        'mon profil : https://dofusfashionista.gg/fr/user/Oak Moss/'):
            with self.subTest(message=message):
                self.assertLinked(donor, self.donate(from_name='Ko-fi Supporter', message=message))
        self.assertFalse(KofiName.objects.exists())

    def test_an_ordinary_sentence_never_links_the_account_of_one_of_its_words(self):
        for alias, message in (
                ('Merci', 'Merci !'), ('GG', 'gg'), ('3', '<3'), ('sur', 'je compte sur vous'),
                ('Super', 'Le nom du site est super'), ('top', 'mon compte est top'),
                ('generator', 'Best name generator ever'), ('Great', 'The account system is great'),
                ('Thanks', 'Thanks!!!'), ('Bravo', 'bravo'), ('Moi', 'compte moi parmi les fans'),
                ('Genial', 'mi cuenta es genial'), ('Gracias', 'Gracias'), ('Legal', 'minha conta e legal'),
                ('Obrigado', 'Obrigado!'), ('Klasse', 'mein Konto ist klasse'), ('Danke', 'Danke!'),
                ('Oakmoss', 'Oakmoss'), ('GG', '@gg'), ('42', 'account 42')):
            for name in ('Jean', 'Ko-fi Supporter'):
                with self.subTest(message=message, name=name):
                    User.objects.all().delete()
                    KofiDonation.objects.all().delete()
                    an_account(alias)
                    self.assertWaits(self.donate(from_name=name, message=message))
                    self.assertFalse(KofiName.objects.exists())

    def test_a_name_that_is_the_start_of_a_longer_one_waits(self):
        for after in ('-Sasuke', '#1234', '_Sasuke', '.iop', "'Iop", '/Sasuke', ' Sasuke', ' - merci', '~', '+'):
            for name in ('Jean', 'Dark', 'Ko-fi Supporter'):
                for before in ('pseudo: ', 'login=', '@', 'https://dofusfashionista.gg/user/'):
                    with self.subTest(after=after, name=name, before=before):
                        User.objects.all().delete()
                        KofiDonation.objects.all().delete()
                        an_account('Dark')
                        self.assertWaits(self.donate(from_name=name, message=before + 'Dark' + after))

    def test_a_name_that_ends_its_word_links(self):
        donor = an_account('Dark')
        for message in ('pseudo: Dark', 'pseudo: Dark.', 'pseudo: Dark, bon jeu', '(pseudo: Dark) bon jeu',
                        'pseudo: "Dark" sur le site', 'pseudo : Dark ! Bon jeu', 'pseudo: Dark merci !',
                        'pseudo: Dark Thanks, nice site', 'https://dofusfashionista.gg/user/Dark/ bon jeu',
                        'https://dofusfashionista.gg/user/Dark.'):
            with self.subTest(message=message):
                self.assertLinked(donor, self.donate(from_name='Ko-fi Supporter', message=message))

    def test_a_longer_name_that_has_its_account_is_the_one_linked(self):
        an_account('Dark')
        for alias in ('Dark-Sasuke', 'Dark Sasuke', 'Dark.iop'):
            longer = an_account(alias)
            for before in ('pseudo: ', 'https://dofusfashionista.gg/user/'):
                with self.subTest(alias=alias, before=before):
                    self.assertLinked(longer, self.donate(from_name='Ko-fi Supporter', message=before + alias))

    def test_a_name_cut_by_the_length_limit_is_not_taken_for_a_whole_one(self):
        an_account('Dark')
        start = 'a ' * 244 + 'pseudo: Dark'
        self.assertEqual(500, len(start))
        self.assertWaits(self.donate(from_name='Jean', message=start + '-Sasuke'))

    def test_a_greeting_with_an_at_sign_is_a_candidate_not_a_link(self):
        greeted = an_account('Huzzle')
        for message in ('Merci @Huzzle pour le site', 'thanks to @Huzzle', '@Huzzle', 'gracias @Huzzle !'):
            for private in (False, True):
                with self.subTest(message=message, private=private):
                    donation = self.donate(from_name='Jean', message=message, is_public=not private)
                    self.assertWaits(donation)
                    self.assertEqual([(greeted.pk, 'Huzzle', 'named in the message')],
                                     kofi.candidates(donation, kofi.accounts()))

    def test_a_private_donation_links_only_when_told_or_linked_by_hand_before(self):
        donor = an_account('Willowfern')
        self.assertLinked(donor, self.donate(is_public=False, message='pseudo: Willowfern'))
        waiting = self.donate(is_public=False)
        self.assertWaits(waiting)
        self.assertLinked(donor, self.donate())
        kofi.link(waiting.pk, donor)
        self.assertLinked(donor, self.donate(is_public=False))
        self.assertLinked(donor, self.donate(is_public=False, message='great site'))

    def test_a_name_in_passing_is_a_candidate_not_a_link(self):
        donor = an_account('Oakmoss')
        donation = self.donate(message='say hello to Oakmoss for me')
        self.assertWaits(donation)
        self.assertEqual([(donor.pk, 'Oakmoss', 'named in the message')],
                         kofi.candidates(donation, kofi.accounts()))

    def test_two_accounts_alike_after_folding_wait(self):
        an_account('Willowfern')
        an_account('Willowférn')
        donation = self.donate()
        self.assertWaits(donation)
        self.assertEqual(2, len(kofi.candidates(donation, kofi.accounts())))

    def test_a_message_naming_another_account_or_an_unknown_one_waits(self):
        an_account('Willowfern')
        an_account('Oakmoss')
        for message in ('this is for Oakmoss', 'pseudo: Oakmoss', 'pseudo: Neverheardof'):
            with self.subTest(message=message):
                KofiDonation.objects.all().delete()
                self.assertWaits(self.donate(message=message))

    def test_a_thank_you_word_that_is_also_an_account_does_not_get_in_the_way(self):
        an_account('Merci')
        donor = an_account('Willowfern')
        self.assertLinked(donor, self.donate(message='Merci pour le site !'))

    def test_the_longest_name_in_the_message_wins_over_its_parts(self):
        an_account('Oak')
        donor = an_account('Oak Moss')
        self.assertLinked(donor, self.donate(from_name='Somebody', message='pseudo: Oak Moss'))

    def test_generic_names_never_match_nor_are_remembered(self):
        for name in ('Ko-fi Supporter', 'Somebody', 'Anonymous', '', '???', None):
            with self.subTest(name=name):
                account = an_account(name or 'Reed')
                donation = self.donate(from_name=name)
                self.assertWaits(donation)
                self.assertEqual([], kofi.candidates(donation, kofi.accounts()))
                kofi.link(donation.pk, account)
                self.assertFalse(KofiName.objects.exists())

    def test_a_private_login_is_neither_matched_nor_shown(self):
        an_account('Reed', username='Willowfern')
        an_account(None, username='willowfern@example.test')
        donation = self.donate()
        self.assertWaits(donation)
        self.assertEqual([], kofi.candidates(donation, kofi.accounts()))

    def test_candidates_are_the_close_names_best_first_and_few(self):
        best = an_account('Willowfern42')
        for number in range(8):
            an_account('Willow%dx' % number)
        an_account('Zugzwang')
        ranked = kofi.candidates(self.donate(), kofi.accounts())
        self.assertEqual(best.pk, ranked[0][0])
        self.assertEqual(kofi.CANDIDATES, len(ranked))
        self.assertNotIn('Zugzwang', [name for _pk, name, _why in ranked])

    def test_a_waiting_donation_counts_as_anonymous_on_the_public_list(self):
        self.donate(amount='21')
        html = self.client.get('/supporters/').content.decode('utf-8')
        self.assertIn('7 coffees', html)
        self.assertNotIn('Willowfern', html)

    def test_a_linked_name_shows_on_the_list_only_once_its_owner_agrees(self):
        donor = an_account('Willowfern')
        self.donate()
        self.assertNotIn('Willowfern', self.client.get('/supporters/').content.decode('utf-8'))
        Supporter.objects.filter(user=donor).update(show_on_list=True)
        self.assertIn('Willowfern', self.client.get('/supporters/').content.decode('utf-8'))


@with_webhook
class ALinkStaysUntilItIsUndoneTests(_Donations):

    def test_a_name_linked_by_hand_is_followed_at_once(self):
        donor = an_account('Oakmoss')
        kofi.link(self.donate().pk, donor)
        an_account('Willowfern')
        self.assertLinked(donor, self.donate(from_name='willowfern'))
        self.assertEqual(2, self.coffees_of(donor))

    def test_two_donors_of_the_same_kofi_name_are_told_apart_by_their_message(self):
        first, second = an_account('Oakmoss'), an_account('Reedling')
        self.assertLinked(first, self.donate(from_name='Alex', message='pseudo: Oakmoss'))
        for message in ('pseudo: Reedling', 'my account is Reedling', 'pseudo: Neverheardof',
                        '@Neverheardof'):
            with self.subTest(message=message):
                donation = self.donate(from_name='alex', message=message)
                self.assertWaits(donation)
                ranked = kofi.candidates(donation, kofi.accounts())
                self.assertEqual((first.pk, 'Oakmoss', 'already linked to this Ko-fi name'), ranked[0])
                self.assertEqual('Reedling' in message, second.pk in [pk for pk, _name, _why in ranked])
        self.assertLinked(first, self.donate(from_name='Alex', message='for Oakmoss again'))

    def test_a_name_claimed_first_by_someone_else_does_not_take_the_donor_s_payment(self):
        thief, donor = an_account('Reedling'), an_account('Oakmoss')
        self.donate(from_name='Bigdonor', message='pseudo: Reedling')
        self.assertWaits(self.donate(from_name='Bigdonor', type='Subscription',
                                     message='my account is Oakmoss'))
        self.assertEqual((1, None), (self.coffees_of(thief), self.coffees_of(donor)))

    def test_a_name_remembered_by_itself_waits_when_another_account_carries_it(self):
        thief, donor = an_account('Reedling'), an_account('Bigdonor')
        KofiName.objects.create(key=kofi.name_key('Bigdonor'), user=thief)
        for message in ('', 'great site', 'pseudo: Reedling'):
            with self.subTest(message=message):
                donation = self.donate(from_name='BigDonor', message=message)
                self.assertWaits(donation)
                self.assertEqual([thief.pk, donor.pk],
                                 [pk for pk, _name, _why in kofi.candidates(donation, kofi.accounts())])
        kofi.link(donation.pk, donor)
        self.assertLinked(donor, self.donate(from_name='BigDonor'))

    def test_linking_moves_the_entry_and_erases_the_message(self):
        donor = an_account('Oakmoss')
        donation = self.donate(message='hello there', amount='9')
        self.assertEqual('hello there', donation.message)
        kofi.link(donation.pk, donor)
        donation.refresh_from_db()
        self.assertEqual((KofiDonation.BY_HAND, ''), (donation.state, donation.message))
        self.assertEqual([(donor.pk, 3)], list(Supporter.objects.values_list('user_id', 'coffees')))
        self.assertIsNone(kofi.link(donation.pk, donor))

    def test_undo_takes_the_coffees_back_and_forgets_the_link(self):
        donor = an_account('Willowfern')
        supporters.credit(4, datetime.date(2026, 11, 1), user=donor)
        donation = self.donate(amount='6')
        self.assertEqual(6, self.coffees_of(donor))
        kofi.undo(donation.pk)
        self.assertEqual(4, self.coffees_of(donor))
        self.assertFalse(KofiName.objects.exists())
        donation.refresh_from_db()
        self.assertWaits(donation)
        self.assertEqual(2, donation.entry.coffees)
        self.assertWaits(self.donate())
        self.assertIsNone(kofi.undo(donation.pk))

    def test_undoing_the_only_donation_removes_the_badge(self):
        donor = an_account('Willowfern')
        donation = self.donate()
        self.assertTrue(supporters.shows_badge(donor))
        kofi.undo(donation.pk)
        self.assertFalse(supporters.shows_badge(donor))

    def test_undoing_the_first_donation_moves_the_start_to_the_next(self):
        donor = an_account('Willowfern')
        first = self.donate(timestamp='2026-12-01T10:00:00Z')
        self.donate(timestamp='2026-12-05T10:00:00Z')
        kofi.undo(first.pk)
        self.assertEqual(datetime.date(2026, 12, 5), Supporter.objects.get(user=donor).since)

    def test_a_name_kept_anonymous_is_not_linked_by_itself_later(self):
        kofi.keep_anonymous(self.donate(message='hello there').pk)
        self.assertEqual((KofiDonation.ANONYMOUS, ''),
                         KofiDonation.objects.values_list('state', 'message').get())
        an_account('Willowfern')
        self.assertWaits(self.donate())

    def test_the_link_and_remove_buttons_of_an_entry_settle_its_donation(self):
        donor = an_account('Oakmoss')
        linked, removed = self.donate(message='hello'), self.donate(message='hello')
        supporters.link_entry(linked.entry_id, donor)
        supporters.remove_anonymous(removed.entry_id)
        linked.refresh_from_db()
        removed.refresh_from_db()
        self.assertEqual((KofiDonation.BY_HAND, donor, ''), (linked.state, linked.user, linked.message))
        self.assertEqual((KofiDonation.ANONYMOUS, None, ''), (removed.state, removed.entry, removed.message))
        self.assertEqual(donor, self.donate().user)

    def test_removing_the_flag_turns_the_donations_into_anonymous_entries(self):
        donor = an_account('Willowfern')
        supporters.credit(4, user=donor)
        donations = [self.donate(amount='6'), self.donate(amount='9')]
        self.assertTrue(supporters.unflag(donor))
        self.assertIsNone(self.coffees_of(donor))
        self.assertFalse(KofiName.objects.exists())
        for donation in donations:
            donation.refresh_from_db()
            self.assertEqual((KofiDonation.ANONYMOUS, None, donation.coffees),
                             (donation.state, donation.user, donation.entry.coffees))
        self.assertWaits(self.donate())
        kofi.link(donations[0].pk, donor)
        self.assertEqual(2, self.coffees_of(donor))

    def test_an_undo_keeps_what_the_donor_had_hidden_or_shown(self):
        donor = an_account('Willowfern')
        for forget in ('undo', 'unflag'):
            for badge, on_list in ((False, False), (True, True)):
                with self.subTest(forget=forget, badge=badge, on_list=on_list):
                    KofiDonation.objects.all().delete()
                    Supporter.objects.all().delete()
                    donation = self.donate(timestamp='2026-12-01T10:00:00Z')
                    Supporter.objects.filter(user=donor).update(show_badge=badge, show_on_list=on_list)
                    kofi.undo(donation.pk) if forget == 'undo' else supporters.unflag(donor)
                    self.assertFalse(supporters.shows_badge(donor))
                    self.assertIsNone(supporters.own_row(donor))
                    self.assertEqual([None], [pk for pk, _name, _row in supporters.listing()])
                    self.assertEqual([None], [one['name'] for one in supporters.thanks_list()])
                    supporters.credit(1, datetime.date(2026, 12, 9), user=donor)
                    row = Supporter.objects.get(user=donor)
                    self.assertEqual((badge, on_list, 1, datetime.date(2026, 12, 9)),
                                     (row.show_badge, row.show_on_list, row.coffees, row.since))

    def test_an_undo_puts_back_the_end_date_the_links_had_cleared(self):
        ended = datetime.date(2026, 11, 30)
        for order in ((0, 1), (1, 0)):
            with self.subTest(order=order):
                User.objects.all().delete()
                donor = an_account('Willowfern')
                Supporter.objects.create(user=donor, since=datetime.date(2026, 10, 1), until=ended, coffees=3)
                donations = [self.donate(), self.donate()]
                self.assertTrue(supporters.shows_badge(donor))
                kofi.undo(donations[order[0]].pk)
                self.assertTrue(supporters.shows_badge(donor))
                kofi.undo(donations[order[1]].pk)
                row = Supporter.objects.get(user=donor)
                self.assertEqual((3, ended), (row.coffees, row.until))
                KofiDonation.objects.all().delete()

    def test_an_undo_never_ends_a_badge_renewed_by_hand(self):
        ended = datetime.date(2026, 11, 30)
        for renew in (lambda donor: supporters.credit(1, user=donor),
                      lambda donor: supporters.set_coffees(donor, 9),
                      lambda donor: supporters.link_entry(supporters.add_anonymous(2).pk, donor)):
            for later in (0, 1):
                with self.subTest(renew=renew, later=later):
                    KofiDonation.objects.all().delete()
                    User.objects.all().delete()
                    donor = an_account('Willowfern')
                    Supporter.objects.create(user=donor, since=datetime.date(2026, 10, 1), until=ended, coffees=3)
                    donations = [self.donate(), self.donate()]
                    renew(donor)
                    donations += [self.donate() for _more in range(later)]
                    for donation in donations:
                        kofi.undo(donation.pk)
                        self.assertIsNone(Supporter.objects.get(user=donor).until)

    def test_an_end_date_set_after_older_links_comes_back(self):
        first, second = datetime.date(2026, 10, 31), datetime.date(2026, 11, 30)
        donor = an_account('Willowfern')
        Supporter.objects.create(user=donor, since=datetime.date(2026, 10, 1), until=first, coffees=3)
        older = self.donate()
        Supporter.objects.filter(user=donor).update(until=second)
        newer = [self.donate(), self.donate()]
        for donation, until in ((newer[0], None), (newer[1], second), (older, second)):
            kofi.undo(donation.pk)
            self.assertEqual(until, Supporter.objects.get(user=donor).until)

    def test_an_undo_after_a_total_set_by_hand_keeps_a_right_total(self):
        donor = an_account('Willowfern')
        # total set after linking 2 and 5 coffees, then what is left once each donation is undone
        for total, left_without_first, left_without_second in ((10, 8, 5), (7, 5, 2), (5, 5, 2), (1, 1, 1)):
            for undone, left in ((0, left_without_first), (1, left_without_second)):
                with self.subTest(total=total, undone=undone):
                    KofiDonation.objects.all().delete()
                    Supporter.objects.all().delete()
                    donations = [self.donate(amount='6'), self.donate(amount='15')]
                    supporters.set_coffees(donor, total)
                    kofi.undo(donations[undone].pk)
                    self.assertEqual(left, self.coffees_of(donor))
                    kofi.undo(donations[1 - undone].pk)
                    self.assertEqual(max(0, total - 7) or None, self.coffees_of(donor))

    def test_a_link_that_would_pass_the_cap_waits(self):
        donor = an_account('Willowfern')
        supporters.credit(supporters.MAX_COFFEES - 1, user=donor)
        self.assertLinked(donor, self.donate())
        donation = self.donate()
        self.assertWaits(donation)
        self.assertEqual(1, donation.entry.coffees)
        with self.assertRaises(kofi.CapReached):
            kofi.link(donation.pk, donor)
        donation.refresh_from_db()
        self.assertWaits(donation)
        kofi.undo(KofiDonation.objects.get(user=donor).pk)
        self.assertEqual(supporters.MAX_COFFEES - 1, self.coffees_of(donor))

    def test_a_row_deleted_in_the_django_admin_forgets_the_kofi_names(self):
        donor = an_account('Oakmoss')
        donation = self.donate()
        kofi.link(donation.pk, donor)
        site.get_model_admin(Supporter).delete_queryset(None, Supporter.objects.filter(user=donor))
        self.assertFalse(Supporter.objects.exists())
        self.assertFalse(KofiName.objects.exists())
        self.assertWaits(self.donate())
        kofi.undo(donation.pk)
        self.assertEqual([1, 1], list(Supporter.objects.filter(user=None).values_list('coffees', flat=True)))


@with_webhook
class ANameCarriedByBuildsIsOnlyAHintTests(_Donations):

    def setUp(self):
        cache.clear()

    def hints(self, **changes):
        self.donate(**changes)
        return kofi.panel()['waiting'][-1][1]

    def test_builds_carrying_the_name_never_link_by_themselves(self):
        owner = an_account('Player77x')
        for _build in range(30):
            a_build(owner, char_name='Willowfern', name='Willowfern')
        for changes in ({}, {'message': 'merci'}, {'message': 'pseudo : Willowfern'}, {'is_public': False},
                        {'type': 'Subscription'}):
            with self.subTest(changes=changes):
                self.assertWaits(self.donate(**changes))
        self.assertEqual('30 builds carry this name', kofi.panel()['waiting'][0][1][0][2])
        self.assertWaits(self.donate())
        self.assertIsNone(self.coffees_of(owner))
        self.assertFalse(KofiName.objects.exists())

    def test_the_link_made_by_hand_from_the_hint_is_followed(self):
        owner = an_account('Player77x')
        a_build(owner, char_name='Willowfern')
        kofi.link(self.donate().pk, owner)
        self.assertLinked(owner, self.donate())

    def test_character_and_build_names_count_once_a_build_after_folding(self):
        owner = an_account('Player77x')
        a_build(owner, char_name='Willowfern', name='WILLOWFERN')
        a_build(owner, name='willowfern')
        a_build(owner, name='Willowfern tank')
        self.assertEqual([(owner.pk, 'Player77x', '2 builds carry this name')],
                         self.hints(from_name='Willowf\u00e9rn'))

    def test_deleted_builds_and_builds_without_an_owner_do_not_count(self):
        a_build(an_account('Player77x'), char_name='Willowfern', deleted=True)
        a_build(None, char_name='Willowfern')
        self.assertEqual([], self.hints())

    def test_a_generic_name_proposes_nothing(self):
        owner = an_account('Player77x')
        for name in ('Ko-fi Supporter', 'Anonymous', '', '???'):
            a_build(owner, char_name=name, name=name)
            with self.subTest(name=name):
                self.assertEqual([], self.hints(from_name=name))

    def test_they_rank_between_a_name_in_the_message_and_a_close_name(self):
        close = an_account('Willowfern4')
        one, many = an_account('Zug'), an_account('Yak')
        a_build(one, char_name='Willowfern')
        for _build in range(3):
            a_build(many, char_name='Willowfern')
        told = an_account('Oakmoss')
        same = [an_account('Willowfern'), an_account('willowfern')]
        ranked = self.hints(message='from Oakmoss')
        self.assertEqual({one.pk for one in same}, {pk for pk, _name, _why in ranked[:2]})
        self.assertEqual([told.pk, many.pk, one.pk], [pk for pk, _name, _why in ranked[2:]])
        same[1].delete()
        self.assertEqual(close.pk, kofi.panel()['waiting'][-1][1][-1][0])

    def test_an_owner_whose_name_is_an_address_is_shown_by_handle(self):
        owner = an_account(None, username='private@example.test')
        a_build(owner, char_name='Willowfern')
        with self.assertNoLogs('chardata'):
            shown = self.hints()
        self.assertEqual([(owner.pk, 'Player%d' % owner.pk, '1 build carries this name')], shown)

    def test_one_pass_over_the_builds_serves_every_waiting_donation_and_the_next_page(self):
        a_build(an_account('Player77x'), char_name='Willowfern')
        for name in ('Willowfern', 'Oakmoss', 'Amberleaf'):
            self.donate(from_name=name)

        def passes():
            with CaptureQueriesContext(connection) as queries:
                kofi.panel()
            return sum('FROM "chardata_char"' in query['sql'] for query in queries)

        self.assertEqual([1, 0], [passes(), passes()])
        self.donate(from_name='Reedmace')
        self.assertEqual(1, passes())


@with_webhook
class WhatIsKeptIsErasedInTimeTests(_Donations):

    def aged(self, days):
        donation = self.donate(message='hello there')
        KofiDonation.objects.filter(pk=donation.pk).update(
            day=timezone.localdate() - datetime.timedelta(days=days))
        return donation

    def test_a_message_goes_after_thirty_days_and_a_name_never_linked_after_a_year(self):
        rows = [self.aged(29), self.aged(30), self.aged(365)]
        kofi.forget_old_texts()
        for row in rows:
            row.refresh_from_db()
        self.assertEqual([('Willowfern', 'hello there'), ('Willowfern', ''), ('', '')],
                         [(row.kofi_name, row.message) for row in rows])

    def test_a_page_report_is_enough_to_erase_it(self):
        donation = self.aged(31)
        read_and_report(self.client, '/about/')
        donation.refresh_from_db()
        self.assertEqual('', donation.message)

    def test_a_deleted_account_takes_the_kofi_name_noted_by_hand_and_its_hint(self):
        cache.clear()
        leaving = an_account('Player77x')
        a_build(leaving, char_name='Oakmoss')
        supporters.flag(leaving, kofi_name='Willowfern')
        self.donate(from_name='Oakmoss')
        self.assertEqual(1, len(kofi.panel()['waiting'][0][1]))
        destroy_account(leaving.pk)
        self.assertFalse(KofiName.objects.exists())
        self.assertEqual([], kofi.panel()['waiting'][0][1])

    def test_a_deleted_account_takes_its_donations_and_its_kofi_name(self):
        leaving, staying = an_account('Willowfern'), an_account('Oakmoss')
        self.donate()
        kept = self.donate(from_name='Oakmoss')
        destroy_account(leaving.pk)
        self.assertEqual([kept.pk], list(KofiDonation.objects.values_list('pk', flat=True)))
        self.assertEqual([staying.pk], list(KofiName.objects.values_list('user_id', flat=True)))
        self.assertEqual([staying.pk], list(Supporter.objects.values_list('user_id', flat=True)))
