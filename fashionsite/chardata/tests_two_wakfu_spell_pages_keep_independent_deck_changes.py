from html.parser import HTMLParser

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase

from chardata import wakfu_build_options, wakfu_deck, wakfu_spells_data
from chardata.models import Char
from chardata.wakfu_flag_for_tests import wakfu_flag


class DeckForm(HTMLParser):
    token = None

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == 'input' and fields.get('name') == 'deck_baseline':
            self.token = fields['value']


class TwoSpellPagesTests(TestCase):
    def setUp(self):
        cache.clear()
        flag = wakfu_flag(True)
        flag.__enter__()
        self.addCleanup(flag.__exit__, None, None, None)
        owner = User.objects.create_user('LuneFeuille')
        self.client.force_login(owner)
        self.char = Char.objects.create(owner=owner, name='Fire', char_name='Fire',
                                        level=245, char_class='', link_shared=False, game_version='wakfu')
        wakfu_build_options.store(self.char, wakfu_build_options.WakfuChoices(
            class_id=8, preset='damage_melee_single', elements=('fire',)))
        index = wakfu_spells_data.index('en')
        self.actives = [i for i in index.by_breed[8] if not index.spells[i].passive]
        self.passive = next(i for i in index.by_breed[8] if index.spells[i].passive)
        self.path = '/wakfu/spells/%d/' % self.char.pk
        wakfu_deck.store(self.char, wakfu_deck.Deck(tuple(self.actives[:1])))

    def form(self):
        parser = DeckForm()
        parser.feed(self.client.get(self.path).content.decode())
        self.assertTrue(parser.token)
        return {'deck_baseline': parser.token, 'active': self.actives[:1]}

    def first_save(self):
        first, late = self.form(), self.form()
        first['active'] = self.actives[:2]
        self.assertEqual(302, self.client.post(self.path, first).status_code)
        return late

    def test_a_late_passive_keeps_the_second_active(self):
        late = self.first_save()
        late['passive'] = [self.passive]
        self.assertEqual(302, self.client.post(self.path, late).status_code)
        self.char.refresh_from_db()
        self.assertEqual(wakfu_deck.Deck(tuple(self.actives[:2]), (self.passive,)),
                         wakfu_deck.read(self.char))

    def test_a_conflicting_replacement_is_refused_even_on_resubmission(self):
        late = self.first_save()
        late['active'] = self.actives[2:3]
        for _ in range(2):
            response = self.client.post(self.path, late)
            self.assertEqual(409, response.status_code)
            self.assertIn('This build has a new result. Reload the page.', response.context['deck']['errors'])
            late['deck_baseline'] = response.context['deck_baseline']
        self.char.refresh_from_db()
        self.assertEqual(tuple(self.actives[:2]), wakfu_deck.read(self.char).actives)

    def test_a_late_active_keeps_the_passive_and_an_unrelated_option(self):
        first, late = self.form(), self.form()
        first['passive'] = [self.passive]
        self.assertEqual(302, self.client.post(self.path, first).status_code)
        wakfu_build_options.change(self.char, minimums={'wp': 4})
        late['active'] = self.actives[:2]
        self.assertEqual(302, self.client.post(self.path, late).status_code)
        self.char.refresh_from_db()
        self.assertEqual(wakfu_deck.Deck(tuple(self.actives[:2]), (self.passive,)),
                         wakfu_deck.read(self.char))
        self.assertEqual({'wp': 4}, wakfu_build_options.read(self.char).minimums)

    def test_an_invalid_baseline_cannot_clear_a_saved_deck(self):
        response = self.client.post(self.path, {'deck_baseline': 'broken'})
        self.assertEqual(409, response.status_code)
        self.char.refresh_from_db()
        self.assertEqual(tuple(self.actives[:1]), wakfu_deck.read(self.char).actives)

    def test_a_change_between_reading_the_build_and_locking_it_survives(self):
        old = wakfu_deck.read(self.char)
        other = Char.objects.get(pk=self.char.pk)
        wakfu_deck.store(other, wakfu_deck.Deck(tuple(self.actives[:2])))
        wakfu_deck.store(self.char, old._replace(passives=(self.passive,)), old, old)
        self.assertEqual(tuple(self.actives[:2]), wakfu_deck.read(self.char).actives)

    def test_a_first_deck_saved_elsewhere_with_the_passives_on_the_page_is_no_conflict(self):
        nothing, shown = wakfu_deck.Deck(), wakfu_deck.Deck((), (self.passive,))
        other = next(i for i in wakfu_spells_data.index('en').by_breed[8]
                     if wakfu_spells_data.index('en').spells[i].passive and i != self.passive)
        wakfu_deck.store(self.char, wakfu_deck.Deck(tuple(self.actives[:1]), (self.passive,)))
        wakfu_deck.store(self.char, wakfu_deck.Deck((), (self.passive, other)), nothing, shown)
        self.assertEqual(wakfu_deck.Deck(tuple(self.actives[:1]), (self.passive, other)),
                         wakfu_deck.read(self.char))
