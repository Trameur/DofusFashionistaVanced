from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase
from django.utils.translation import override

from chardata.encyclopedia_view import _item_seo_description
from chardata.official_site import get_set_link
from chardata.tests_dofus_metadata_names_the_game_version import _Head


class EncyclopediaDescriptionBudgetTests(TestCase):

    def test_a_set_uses_the_remaining_space_for_its_most_important_bonuses(self):
        name = 'Paper Crown Set'
        item_set = SimpleNamespace(id=301, name=name, localized_names={'en': name})
        structure = SimpleNamespace(sets_dict={301: item_set}, is_hidden_set=lambda item: False)
        items = [{'level': 40, 'ankama_id': 302}]
        bonuses = [{'num_pieces': 3, 'lines': [
            {'name': 'Vitality', 'value': 120},
            {'name': 'Frost ' + 'S' * 35, 'value': 10},
            {'name': 'Flame ' + 'T' * 36, 'value': 10},
        ]}]
        with (
            patch('chardata.encyclopedia_view.get_structure', return_value=structure),
            patch('chardata.encyclopedia_view._get_set_items', return_value=items),
            patch('chardata.encyclopedia_view._get_set_bonuses', return_value=bonuses),
            patch('chardata.encyclopedia_view._other_versions_with_set', return_value=[]),
        ):
            response = self.client.get(get_set_link(item_set.id, name), HTTP_ACCEPT_LANGUAGE='en')
        self.assertEqual(200, response.status_code)
        descriptions = _Head(response).meta
        description = descriptions['description']
        self.assertTrue(description.startswith('Dofus 3. Paper Crown Set:'))
        self.assertLessEqual(len(description), 155)
        self.assertIn('120 Vitality', description)
        self.assertNotIn('Flame', description)
        self.assertEqual(description, descriptions['og:description'])

    def test_a_long_item_name_keeps_even_the_fallback_within_budget(self):
        item = {'name': 'Paper ' + 'S' * 160, 'type_name': 'Hat', 'level': 40}
        prefix = 'Dofus 3. '
        with override('en'):
            self.assertLessEqual(len(_item_seo_description(item, None, [], None)), 155)
            text = _item_seo_description(item, None, [], None, budget=155 - len(prefix))
        self.assertTrue(text.startswith('Paper '))
        self.assertLessEqual(len(prefix + text), 155)
