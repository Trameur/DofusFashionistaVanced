# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from unittest.mock import patch

from bs4 import BeautifulSoup
from django.http import HttpResponse
from django.test import TestCase

from chardata.lock_forbid import (get_inclusions_dict, set_inclusions_dict_and_check_exclusions,
                                  the_build_can_wear)
from chardata.tests_a_build_with_no_set_is_shown_its_closest_set import (
    _BuildMixin, _Clock, _ElasticModel,
)
from fashionistapulp.structure import get_structure


class UnlockFromFailureTests(_BuildMixin, TestCase):
    def test_a_replacement_survives_both_the_rendered_form_and_a_slot_only_post(self):
        char = self.build()
        set_inclusions_dict_and_check_exclusions(char, {'hat': self.hat.id})
        self.solve_to_failure(char, _ElasticModel(_Clock(), [(2, 'Infeasible')], []))
        page = BeautifulSoup(self.page(char), 'html.parser')
        button = page.find('button', attrs={'name': 'unlock', 'value': 'hat'})
        form = button.find_parent('form')
        shown = form.find('input', attrs={'name': 'item_id'})
        self.assertEqual(str(self.hat.id), shown['value'])
        hats = get_structure(self.version).get_unique_items_by_type_and_level('Hat', 200)
        other = next(item.id for item in hats if not item.removed and item.id != self.hat.id
                     and the_build_can_wear(char, item))
        set_inclusions_dict_and_check_exclusions(char, {'hat': other})
        for fields in ({'item_id': shown['value']}, {}):
            with self.subTest(fields=fields), patch(
                    'chardata.fashion_action.fashion', return_value=HttpResponse()) as search:
                response = self.client.post(form['action'], dict(fields, unlock=button['value']))
                search.assert_not_called()
                self.assertEqual(302, response.status_code)
                self.assertTrue(response.url.endswith('#locks'))
                char.refresh_from_db()
                self.assertEqual(other, get_inclusions_dict(char)['hat'])
