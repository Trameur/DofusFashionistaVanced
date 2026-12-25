# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The failure page takes a locked piece off and searches again in one click, and can always start a search."""
from unittest import mock

from bs4 import BeautifulSoup
from django.db import connection
from django.http import HttpResponse
from django.test import TestCase

from chardata.lock_forbid import (get_inclusions_dict, set_inclusions_dict_and_check_exclusions,
                                  the_build_can_wear)
from chardata.tests_a_build_with_no_set_is_shown_its_closest_set import (_BuildMixin, _Clock,
                                                                         _ElasticModel)
from fashionistapulp.structure import get_structure


class TheFailurePageActsInOneClickTests(_BuildMixin, TestCase):

    def locked_build(self):
        char = self.build()
        ring = get_structure('dofus3').get_unique_items_by_type_and_level('Ring', 200)[0]
        self.locks = {'hat': self.hat.id, 'ring1': ring.id}
        set_inclusions_dict_and_check_exclusions(char, dict(self.locks))
        self.solve_to_failure(char, _ElasticModel(_Clock(), [(2, 'Infeasible')], []))
        return char

    def kept(self, char):
        char.refresh_from_db()
        return {slot: item for slot, item in get_inclusions_dict(char).items() if item != ''}

    def again(self, char, **fields):
        with mock.patch('chardata.fashion_action.fashion', return_value=HttpResponse('')) as searched:
            self.client.post('/searchagain/%d/' % char.pk, fields)
        self.assertEqual(1, searched.call_count)
        return searched

    def test_each_locked_piece_has_its_button(self):
        page = BeautifulSoup(self.page(self.locked_build()), 'html.parser')
        buttons = page.find_all('button', attrs={'name': 'unlock'})
        self.assertEqual(sorted(self.locks), sorted(button['value'] for button in buttons))
        self.assertEqual({'Unlock and search again'}, {button.get_text(strip=True) for button in buttons})

    def test_the_button_takes_off_that_lock_only_and_searches(self):
        char = self.locked_build()
        self.assertEqual(self.locks, self.kept(char))
        searched = self.again(char, unlock='hat', item_id=self.hat.id)
        self.assertNotIn('seed', searched.call_args.kwargs)
        self.assertEqual({'ring1': self.locks['ring1']}, self.kept(char))

    def test_the_unlock_reads_the_other_lock_and_releases_the_row_before_searching(self):
        char = self.locked_build()
        boots = next(item for item in get_structure('dofus3').get_unique_items_by_type_and_level('Boots', 200)
                     if the_build_can_wear(char, item, self.locks.values()))
        rows = type(char).objects
        lock = rows.select_for_update
        depth = len(connection.savepoint_ids)

        def meanwhile():
            set_inclusions_dict_and_check_exclusions(char, dict(self.locks, boots=boots.id))
            return lock()

        def search(request, char_id):
            self.assertEqual(depth, len(connection.savepoint_ids))
            return HttpResponse('')

        with mock.patch.object(rows, 'select_for_update', side_effect=meanwhile), \
                mock.patch('chardata.fashion_action.fashion', side_effect=search) as searched:
            self.client.post('/searchagain/%d/' % char.pk, {'unlock': 'hat', 'item_id': self.hat.id})
        self.assertEqual(1, searched.call_count)
        self.assertEqual({'ring1': self.locks['ring1'], 'boots': boots.id}, self.kept(char))

    def test_an_unknown_slot_takes_nothing_off(self):
        char = self.locked_build()
        with mock.patch('chardata.fashion_action.fashion') as searched:
            self.client.post('/searchagain/%d/' % char.pk, {'unlock': 'nowhere', 'item_id': self.hat.id})
        searched.assert_not_called()
        self.assertEqual(self.locks, self.kept(char))

    def test_somebody_else_cannot_take_a_lock_off(self):
        char = self.locked_build()
        self.client.logout()
        with mock.patch('chardata.fashion_action.fashion') as searched:
            self.client.post('/searchagain/%d/' % char.pk, {'unlock': 'hat', 'item_id': self.hat.id})
        self.assertFalse(searched.called)
        self.assertEqual(self.locks, self.kept(char))

    def test_a_failure_no_longer_kept_can_be_searched_again(self):
        page = self.page(self.build())
        self.assertIn('/searchagain/', page)
        self.assertIn('Search again', page)
