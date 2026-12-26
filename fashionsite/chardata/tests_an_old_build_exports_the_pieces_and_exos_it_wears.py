import pickle

from chardata import fashionista_link_import
from chardata.char_blobs import read_char_blob
from chardata.tests_a_dofusbook_link_brings_back_only_the_exos_the_build_counts import gear
from chardata.tests_a_dofusbook_link_keeps_the_class_and_the_exos import plain_piece
from chardata.tests_an_exported_build_comes_back_the_same import POINTS, _RoundTrip
from chardata.url_language import SITE_URL
from chardata.util import shared_build_path
from fashionistapulp.structure import get_structure


class AnOldBuildExportsWhatItWearsTests(_RoundTrip):

    def test_an_owned_ap_fills_the_old_retro_option_only_once(self):
        hat, cloak = [plain_piece('retro', kind, 'ap') for kind in ('Hat', 'Cloak')]
        ap = get_structure('retro').get_stat_by_key('ap').id
        char = self._build('retro', [hat, cloak], 'Iop', 200, dict.fromkeys(POINTS, 0),
                           {hat.id: {ap: 1}}, {'ap_exo': True, 'mp_exo': False, 'range_exo': False})
        minimal = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
        del minimal.exo_option_tops_owned
        char.minimal_solution = pickle.dumps(minimal)
        char.save()
        payload = self._export(char)
        self.assertEqual(0, payload['exos']['ap'])
        _preview, copy = self._send_back_and_confirm(payload, 'Iop')
        self.assertEqual(gear(char), gear(copy))

    def test_json_and_the_shared_link_recover_the_old_weapon_id(self):
        bow = get_structure('dofus3').get_item_by_ankama_id(14164)
        char = self._build('dofus3', [bow], 'Cra', 200, dict.fromkeys(POINTS, 0), {}, {})
        minimal = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
        minimal.item_per_slot['weapon'] = 2396
        char.minimal_solution = pickle.dumps(minimal)
        char.save()
        self.assertEqual([14164], self._export(char)['items'])
        build = fashionista_link_import.read(SITE_URL + shared_build_path(char), None)
        self.assertEqual([bow.id], build['item_ids'])
        char.refresh_from_db()
        self.assertEqual(2396, read_char_blob(char.minimal_solution, None,
                                              'minimal_solution', char).item_per_slot['weapon'])
