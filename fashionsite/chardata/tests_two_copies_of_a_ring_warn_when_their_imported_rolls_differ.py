import json

from django.test import override_settings

from chardata import fashionista_build, roxx_norm
from chardata.lock_forbid import get_stat_overrides
from chardata.models import Char
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import ALL_SITES, _ImportPage
from fashionistapulp.structure import get_structure

WARNING = 'Your rolls differ, so both copies will use the first copy’s rolls.'


@override_settings(BUILD_SITES_ENABLED=ALL_SITES)
class TwoCopiesOfARingTests(_ImportPage):

    def check_copies(self, text, key, value):
        page, _token = self._preview_then_confirm(text)
        self.assertContains(page, WARNING, count=1)
        first, second = page.context['matched']
        self.assertEqual(first['id'], second['id'])
        self.assertTrue(second['different_rolls'])
        for piece in (first, second):
            self.assertEqual([value], [roll['value'] for roll in piece['rolls']])
        stat = get_structure('dofus3').get_stat_by_key(key)
        self.assertEqual({first['id']: {stat.id: value}}, get_stat_overrides(Char.objects.get()))

    def test_roxx_keeps_the_first_vitality_roll(self):
        norm = roxx_norm.empty()
        for code, value in (('a1', 13), ('a2', 27)):
            slot = roxx_norm.SLOTS.index(code)
            norm['ids'][slot] = 841
            norm['pieces'][slot] = [(roxx_norm.stat_index_by_key()['vit'], value)]
        self.check_copies('https://roxxsolver.com/?build=' + roxx_norm.encode(norm), 'vit', 13)

    def test_json_keeps_the_first_wisdom_roll_and_accepts_matching_rolls_quietly(self):
        items = [{'id': 732, 'stats': [{'key': 'wis', 'value': value}]} for value in (21, 24)]
        payload = {'format': fashionista_build.FORMAT, 'version': 1, 'game': 'dofus3', 'items': items}
        self.check_copies(json.dumps(payload), 'wis', 21)
        payload['items'] = [items[0], items[0]]
        self.assertNotContains(self._post({'text': json.dumps(payload)}), WARNING)

    def test_an_unmodified_first_ring_does_not_inherit_the_second_exo(self):
        norm = roxx_norm.empty()
        for code in ('a1', 'a2'):
            norm['ids'][roxx_norm.SLOTS.index(code)] = 732
        norm['pieces'][roxx_norm.SLOTS.index('a2')] = [(roxx_norm.stat_index_by_key()['mp'], 1)]
        page = self._post({'text': 'https://roxxsolver.com/?build=' + roxx_norm.encode(norm)})
        self.assertContains(page, WARNING, count=1)
        self.assertEqual([[], []], [piece['rolls'] for piece in page.context['matched']])
        self.assertFalse(page.context['link']['exos'])
