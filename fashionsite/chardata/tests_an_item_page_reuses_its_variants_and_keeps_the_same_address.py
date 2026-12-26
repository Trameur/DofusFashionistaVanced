from types import SimpleNamespace
from unittest import mock

from django.test import RequestFactory, TestCase
from django.utils import translation

from chardata import encyclopedia_view as view


class ItemVariantTests(TestCase):

    def setUp(self):
        self.structure = mock.Mock()
        self.walk = self.structure.get_concatenated_items_lists
        self.walk.return_value = [
            SimpleNamespace(id=n, ankama_type='equipment', ankama_id=721, removed=False,
                            name='Opal #%d' % n) for n in (1, 2)]
        self.structure.get_item_name_in_language.side_effect = lambda item, lang: item.name
        groups = mock.patch.object(view, '_item_groups_cache', {})
        groups.start()
        self.addCleanup(groups.stop)

    def address(self):
        request = RequestFactory().get('/encyclopedia/item/equipment/721-opal-2/')
        with translation.override('en'), mock.patch.object(view, 'get_structure',
                                                           return_value=self.structure):
            response = view.encyclopedia_item(request, 'equipment', 721, 'opal-2')
        self.assertEqual(301, response.status_code)
        return response.url

    def test_the_first_match_is_the_only_catalogue_read_after_grouping(self):
        view._item_groups(self.structure)
        self.walk.reset_mock()
        with self.assertNumQueries(0):
            self.address()
        self.assertEqual(1, self.walk.call_count)

    def test_both_cold_and_warm_variants_point_to_the_unsuffixed_name(self):
        self.assertEqual('/encyclopedia/item/equipment/721-opal/', self.address())
        self.assertEqual('/encyclopedia/item/equipment/721-opal/', self.address())
