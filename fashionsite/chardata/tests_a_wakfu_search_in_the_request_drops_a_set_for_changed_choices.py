# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from unittest.mock import patch

from chardata import wakfu_build_options, wakfu_search
from chardata.models import Char, LongSearch
from chardata.wakfu_solution_for_tests import ResultPageCase, make_solution


class WakfuSearchInRequestTests(ResultPageCase):
    def test_an_item_forbidden_during_the_search_stays_out_of_the_new_result(self):
        head = self.stored.item_per_slot['HEAD']
        found = make_solution(self.char, value=35.0)
        before = bytes(self.char.minimal_solution)

        def search(*args):
            wakfu_build_options.change(self.char, forbidden=(head,))
            return found

        with patch('chardata.long_search.worker_alive', return_value=False), patch.object(
                wakfu_search, 'search', side_effect=search) as run:
            response = self.client.get(self.path('fashion'))
        run.assert_called_once()
        self.assertEqual(LongSearch.CHANGED, response.context['state'])
        self.assertEqual((head,), self.choices().forbidden)
        self.assertEqual(before, bytes(self.char.minimal_solution))
        self.assertFalse(LongSearch.objects.exists())

    def test_a_failure_for_the_old_choices_also_says_the_build_changed(self):
        def fail(*args):
            wakfu_build_options.change(self.char, minimums={'ap': 12})
            raise wakfu_search.NoSet(wakfu_search.TIME)

        with patch.object(wakfu_search, 'search', side_effect=fail):
            response = self.client.get(self.path('fashion'))
        self.assertEqual(LongSearch.CHANGED, response.context['state'])
        self.assertEqual(10.0, self.held().value)

    def test_a_change_of_owner_also_drops_the_write(self):
        def search(*args):
            Char.objects.filter(pk=self.char.pk).update(owner=None)
            return make_solution(self.char, value=35.0)

        with patch.object(wakfu_search, 'search', side_effect=search):
            response = self.client.get(self.path('fashion'))
        self.assertEqual(LongSearch.CHANGED, response.context['state'])
        self.assertEqual(10.0, self.held().value)
