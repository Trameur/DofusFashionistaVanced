import pickle
from types import SimpleNamespace
from unittest.mock import patch

from chardata import solution_view
from chardata.solution_result import SolutionResult
from chardata.tests_the_build_details_page_edits_the_locked_items import _Locks
from fashionistapulp.structure import get_structure


class PieceIdentityTests(_Locks):

    def test_a_namesake_and_an_alternative_row_have_different_states(self):
        char = self.reload(self.create('touch'))
        pieces = [SimpleNamespace(id=key, name='Fog cape', or_name='Fog cape', localized_names={'en': 'Fog cape'},
                                  slot='cloak', item_added=True) for key in (840011, 840012, 840013)]
        first, _, alternative = pieces
        structure = get_structure()

        def states(result):
            return {'locks': [result.is_item_locked(piece) for piece in pieces],
                    'bans': [result.is_item_forbidden(piece) for piece in pieces]}

        with patch.dict(structure.items_dict, {piece.id: piece for piece in pieces}), \
                patch.object(structure, 'get_items_by_or_id', return_value=[first, alternative]), \
                patch.object(solution_view, '_get_shared_solution_cache_key', return_value='cape'), \
                patch.object(solution_view, 'cache'), patch.object(solution_view, '_theoretical_build'), \
                patch.object(solution_view, 'get_stats_weights', return_value={}), \
                patch.object(SolutionResult, 'get_params', states):
            solution_view.cache.get.return_value = None
            char.exclusions = pickle.dumps([])
            char.inclusions = pickle.dumps({'cloak': first.id})
            locked = solution_view._get_shared_solution_params(char, object())
            char.inclusions = pickle.dumps({})
            char.exclusions = pickle.dumps([first.id])
            forbidden = solution_view._get_shared_solution_params(char, object())
        self.assertEqual([True, False, True], locked['locks'])
        self.assertEqual([True, False, True], forbidden['bans'])
