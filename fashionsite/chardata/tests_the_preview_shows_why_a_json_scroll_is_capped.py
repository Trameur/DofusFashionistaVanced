import json

from chardata import fashionista_build
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import _ImportPage


class TheScrollWarningTests(_ImportPage):

    def test_the_preview_names_the_capped_scroll_and_shows_its_new_value(self):
        payload = {'format': fashionista_build.FORMAT, 'version': 1, 'game': 'dofus3',
                   'level': 200, 'items': [2469], 'scrolls': {'agility': 101}}
        page = self._post({'text': json.dumps(payload)})
        self.assertContains(page, fashionista_build.message('scroll_capped'))
        self.assertEqual(100, page.context['base_points'][0]['scrolled'])
        self.assertEqual([fashionista_build.message('scroll_capped')],
                         page.context['link']['warnings'])

    def test_the_ids_the_page_already_names_bring_no_second_line(self):
        payload = {'format': fashionista_build.FORMAT, 'version': 1, 'game': 'dofus3',
                   'level': 200, 'items': [2469, 999999991, 999999992]}
        page = self._post({'text': json.dumps(payload)})
        self.assertNotContains(page, fashionista_build.message('unknown_item'))
        self.assertEqual([], page.context['link']['warnings'])
