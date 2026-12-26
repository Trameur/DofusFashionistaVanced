import contextlib
import sqlite3
from unittest import mock

from django.test import RequestFactory, SimpleTestCase
from django.utils.translation import override

from chardata import wakfu_catalogue_data as catalogue
from chardata import wakfu_catalogue_view as view
from chardata import wakfu_game_text as text
from chardata.tests_wakfu_runes_enter_every_total_and_gate import ARuneCase, MELEE
from chardata.url_language import SITE_URL
from chardata.wakfu_flag_for_tests import wakfu_flag


class PetAddressesTests(SimpleTestCase):
    def test_only_the_unfiltered_second_page_names_page_two(self):
        path = '/wakfu/encyclopedia/pets/'
        pets = list(range(view.items_view.PAGE_SIZE + 1))
        with wakfu_flag(True), override('en'):
            for query, suffix in (('rarity=0&page=2', ''), ('page=2', '?page=2')):
                with self.subTest(query=query):
                    request = RequestFactory().get(path + '?' + query)
                    context = view._list_context(request, 'encyclopedia_pets', pets, str)
                    self.assertEqual(2, context['items_page'].number)
                    self.assertEqual(SITE_URL + path + suffix, context['canonical_url'])


class RuneEffectsTests(ARuneCase):
    def test_a_query_can_combine_the_name_with_the_amount_on_the_card(self):
        def lines(source, effects, level):
            return [text.Line('+%d power' % (level * 3), None)]

        with contextlib.closing(sqlite3.connect(self.db)) as conn, \
                mock.patch.object(text.TextSource, 'type_name', return_value='Helmet'), \
                mock.patch.object(text, 'effect_lines', side_effect=lines):
            runes = catalogue._runes(conn, text.TextSource(conn, 'en'), 'en')
        self.assertEqual([MELEE], [one.id for one in catalogue.filter_named(
            runes, 'power 12 melee')])
        self.assertEqual([], catalogue.filter_named(runes, '9 power melee'))
