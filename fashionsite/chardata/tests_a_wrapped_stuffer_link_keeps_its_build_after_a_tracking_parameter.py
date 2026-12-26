from django.test import TestCase, override_settings

from chardata import dofusbook_export, dofusbook_import, text_build_view
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import ALL_SITES
from fashionistapulp.structure import get_structure


@override_settings(BUILD_SITES_ENABLED=ALL_SITES)
class AStufferLinkInsideAnotherLinkTests(TestCase):

    def test_the_stuff_parameter_survives_the_wrapper(self):
        grouped = dofusbook_export.group_ankama_ids({'Ring': [2469]})
        stuff = dofusbook_export.payload(grouped, 60)
        link = dofusbook_export.build_url('dofus3', 'fr', stuff).replace('?', '?utm_source=chat&')
        inner = text_build_view.lien_dans_le_lien('https://social.example/go?url=' + link)
        self.assertEqual(link, inner)
        ring = get_structure('dofus3').get_item_by_ankama_id(2469)
        self.assertEqual([ring.id], dofusbook_import.read_build(inner)['item_ids'])
