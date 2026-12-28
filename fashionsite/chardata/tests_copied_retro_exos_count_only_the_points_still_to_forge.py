import pickle

from django.utils.translation import override

from chardata.char_blobs import read_char_blob
from chardata.solution import get_solution
from chardata.solution_view import _share_exo_line
from chardata.tests_a_classic_touch_build_refuses_new_temporix_pieces_but_keeps_saved_ones import invented_piece
from chardata.tests_an_exported_build_comes_back_the_same import POINTS, _RoundTrip
from fashionistapulp.structure import get_structure, set_current_game_version


class CopiedRetroExosTests(_RoundTrip):

    def test_only_the_legacy_option_is_filled_by_the_owned_ap(self):
        structure = get_structure('retro')
        hat = invented_piece(self, structure, 810021, 'Rain Hood', 'Hat')
        cloak = invented_piece(self, structure, 810022, 'Mist Cape', 'Cloak')
        ap = structure.get_stat_by_key('ap').id
        char = self._build('retro', [hat, cloak], 'Iop', 200, dict.fromkeys(POINTS, 0),
                           {hat.id: {ap: 1}}, {'ap_exo': True, 'mp_exo': False, 'range_exo': False})
        saved = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
        for legacy, count in ((False, 1), (True, 0)):
            with self.subTest(legacy=legacy), override('en'):
                if legacy:
                    del saved.exo_option_tops_owned
                    char.minimal_solution = pickle.dumps(saved)
                    char.save()
                self.assertEqual(count, self._export(char)['exos']['ap'])
                set_current_game_version('retro')
                solution = get_solution(char, saved)
                self.assertEqual(1 + count, solution.get_stats_gear()['ap'])
                line = 'Exos: AP %d / MP 0 / Range 0' % count
                self.assertEqual(line, _share_exo_line(char, solution))
                self.assertEqual(line, _share_exo_line(char, solution, saved.input))
