from django.test import override_settings

from chardata import dofusbook_export_view, roxx_norm
from chardata.models import Char
from chardata.tests_a_build_sent_in_the_roxx_norm_comes_back_the_same import _NormRoundTrip
from chardata.tests_a_dofusbook_weapon_code_round_trips import _LUMBERJACK_HATCHET
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import ALL_SITES
from fashionistapulp import weapon_forge
from fashionistapulp.dofus_constants import STATS_NAMES


@override_settings(BUILD_SITES_ENABLED=ALL_SITES)
class ChoicesLeftOutOfTheLinkTests(_NormRoundTrip):

    def test_a_retro_scroll_above_one_hundred_joins_the_partial_scrolls(self):
        char = Char(level=200, game_version='retro')
        scrolls = {index: 101 if name in ('Strength', 'Vitality') else 100
                   for index, (name, _key) in enumerate(STATS_NAMES)}
        self.assertCountEqual(['Strength', 'Vitality'],
                              dofusbook_export_view._partial_scrolls(char, scrolls))

    def test_only_explicit_neutral_needs_to_be_set_again_by_hand(self):
        char, _items = self.make([_LUMBERJACK_HATCHET], 'Iop', {})
        self.assertNotContains(self.export(char), 'id="export-weapon-forge"')
        char.weapon_forge = weapon_forge.write_choice({'damage': None})
        char.save()
        page = self.export(char)
        self.assertContains(page, 'id="export-weapon-forge"')
        self.assertIn('Neutral', ' '.join(page.context['weapon_by_hand']))
        self.assertEqual(0, roxx_norm.decode(self.token_of(page))['element'])
