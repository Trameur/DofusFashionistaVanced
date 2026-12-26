import pickle

from django.test import override_settings

from chardata import roxx_norm
from chardata.char_blobs import read_char_blob
from chardata.options import get_options
from chardata.tests_a_build_sent_in_the_roxx_norm_comes_back_the_same import _NormRoundTrip, _worn
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import ALL_SITES


@override_settings(BUILD_SITES_ENABLED=ALL_SITES)
class TheGelanoWithItsMpTests(_NormRoundTrip):

    def test_the_ring_alone_travels_as_an_mp_roll_and_returns_as_the_variant(self):
        variant = self.structure.get_item_by_name('Gelano (#1)')
        char, _items = self.make([2469], 'Feca', {'mp_exo': 'gelano', 'ap_exo': False})
        minimal = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
        minimal.item_per_slot['ring1'] = variant.id
        char.level = minimal.input['char_level'] = 60
        char.minimal_solution = pickle.dumps(minimal)
        char.save()
        page = self.export(char)
        norm = roxx_norm.decode(self.token_of(page))
        slot = roxx_norm.SLOTS.index('a1')
        self.assertEqual(2469, norm['ids'][slot])
        self.assertEqual([(roxx_norm.stat_index_by_key()['mp'], 1)], norm['pieces'][slot])
        self.assertEqual([], norm['global'])
        copy = self.paste(page.context['link'])
        self.assertEqual([variant.id], _worn(copy))
        self.assertEqual('gelano', get_options(copy)['mp_exo'])
