# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)

import pickle
from unittest import mock

from django.test import override_settings

from chardata import dofusbook_export
from chardata.char_blobs import read_char_blob
from chardata.dofusbook_rune_fixtures import Answer
from chardata.lock_forbid import get_stat_overrides, set_stat_overrides
from chardata.models import Char
from chardata.options import get_options
from chardata.solution import get_solution
from chardata.tests_a_build_sent_in_the_roxx_norm_comes_back_the_same import _NormRoundTrip
from chardata.tests_a_dofusbook_link_keeps_the_class_and_the_exos import LINKS, payload, plain_piece
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import ALL_SITES, BROWSER
from fashionistapulp.structure import get_structure, set_current_game_version


def gear(char):
    set_current_game_version(char.game_version)
    try:
        return get_solution(char).get_stats_gear()
    finally:
        set_current_game_version('dofus3')


@override_settings(BUILD_SITES_ENABLED=ALL_SITES)
class TheNormCarriesTheExosWornTests(_NormRoundTrip):

    def round_trip(self, placement, owned=False):
        options = {'ap_exo': True, 'mp_exo': True, 'range_exo': True}
        ids = [14063]
        if owned:
            ids = [plain_piece(self.version, 'Hat', 'mp').ankama_id,
                   plain_piece(self.version, 'Ring', 'range').ankama_id]
        char, items = self.make(ids, 'Iop', options)
        minimal = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
        minimal.placed_exos = placement
        char.minimal_solution = pickle.dumps(minimal)
        char.save()
        if owned:
            set_stat_overrides(char, {items[1].id: {self.structure.get_stat_by_key('range').id: 1}})
        copy = self.paste(self.export(char).context['link'])
        self.assertEqual(char.game_version, copy.game_version)
        self.assertEqual(gear(char), gear(copy))

    def test_empty_placement_gives_no_exos_on_each_norm_version(self):
        for version in ('dofus3', 'beta', 'touch', 'touchbeta'):
            with self.subTest(version=version):
                self.version = version
                self.structure = get_structure(version)
                self.round_trip({})

    def test_one_placed_mp_and_an_owned_range_both_return(self):
        hat = plain_piece(self.version, 'Hat', 'mp')
        self.round_trip({'hat': (hat.id, 'mp')}, owned=True)

    def test_a_solution_without_placement_keeps_its_options(self):
        self.round_trip(None)


@override_settings(BUILD_SITES_ENABLED=ALL_SITES)
class RetroCountsEachExoOnceTests(_NormRoundTrip):

    version = 'retro'

    def imported(self, extra):
        charge, ring = payload('retro', global_lines=extra)
        self.assertEqual({'a1': {'pa': 1}, 'ch': {}}, charge['fmItems'])
        with mock.patch('chardata.dofusbook_import._urlopen_allowlisted', return_value=Answer(charge)):
            char = self.paste(LINKS['retro'])
        ap = self.structure.get_stat_by_key('ap').id
        self.assertEqual(1, get_stat_overrides(char)[ring.id][ap])
        self.assertEqual(extra.get('pa', 0), get_options(char)['ap_exo'])
        set_current_game_version('retro')
        result = get_solution(char)
        result.get_stats_gear()
        self.assertEqual(1 + extra.get('pa', 0), result.exo_points['ap'])
        return char, charge

    def test_the_ring_alone_gives_one_ap_before_and_after_a_stuffer_round_trip(self):
        char, charge = self.imported({})
        with mock.patch.object(dofusbook_export, 'stuffer_items', return_value=charge['items']):
            link = self.export(char).context['link']
        done = self.client.post('/retro/import/text/', {'text': link, 'confirm': '1',
                                                        'char_class': 'Iop'}, HTTP_USER_AGENT=BROWSER)
        self.assertEqual(302, done.status_code)
        copy = Char.objects.order_by('-id').first()
        self.assertNotEqual(char.pk, copy.pk)
        self.assertEqual(gear(char), gear(copy))

    def test_an_additional_global_ap_goes_on_the_free_hat(self):
        self.imported({'pa': 1})
