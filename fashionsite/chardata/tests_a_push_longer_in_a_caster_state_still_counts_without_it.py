"""A push the client makes shorter without a caster state counts those cells, the longer one with the state on, and none where a draw decides."""
from django.test import SimpleTestCase

from chardata.spell_combo import castable_spells, conditional_extras, push_cells_by_cast, push_value
from chardata.spell_reference import push_info
from chardata.tests import itemscraper_module
from fashionistapulp.structure import set_current_game_version

COWARDLY, HIGH_TIDE, DOUBLE_ON_THE_FIELD, HEADS = 100, 5282, 6052, 5597


def _push(cells, mask, random=0):
    return {'effect_id': 5, 'dice': {'min': cells, 'max': 0}, 'target_mask': mask, 'random': random}


def _otherwise(*effects):
    push, = itemscraper_module('store_spell_reference')._push_per_rank([{'effects': list(effects)}])
    return push.get('otherwise')


class TheReaderTests(SimpleTestCase):

    def test_the_cells_pushed_without_the_state(self):
        for expected, effects in (
                (1, (_push(1, 'a,A,*e100'), _push(4, 'a,A,*E100'))),
                (1, (_push(2, 'a,A,*E3531'), _push(1, 'a,A,*E498'))),
                (2, (_push(2, 'a,A,*e6052'),)),
                (1, (_push(1, 'a,A,*e1119,*e1121'), _push(2, 'a,A,*E1119,*e1121'), _push(3, 'a,A,*E1119,*E1121'))),
                (None, (_push(4, 'a,A,*E5282'),)),
                (None, (_push(3, 'a,A,*E1215'), _push(1, 'a,A,*E1213'))),
                (None, (_push(4, 'a,A,*e5597,*e5598', random=50), _push(4, 'a,A,*E5598')))):
            with self.subTest(effects=effects):
                self.assertEqual(expected, _otherwise(*effects))


class TheTurnTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')

    def _spell(self, version, char_class, spell_id):
        set_current_game_version(version)
        spells = castable_spells(char_class, 200, version)
        return spells, next(spell for spell in spells if spell.spell_id == spell_id)

    def test_the_cells_each_spell_pushes_with_no_state_on(self):
        for version, char_class, spell_id, cells in (
                ('dofus3', 'Masqueraider', 18651, 1), ('beta', 'Masqueraider', 18651, 1),
                ('dofus2', 'Masqueraider', 18651, 1), ('dofus3', 'Sram', 12947, 2), ('beta', 'Sram', 12947, 2),
                ('touch', 'Masqueraider', 6095, 1), ('touch', 'Ecaflip', 7431, 4), ('touchbeta', 'Ecaflip', 7455, 1),
                ('touch', 'Ecaflip', 7590, 1), ('touch', 'Osamodas', 9679, 2)):
            with self.subTest(version=version, spell_id=spell_id):
                spells, spell = self._spell(version, char_class, spell_id)
                self.assertEqual([cells], push_cells_by_cast(spells, [(spell.name, 0.0)]))
                self.assertGreater(push_value(spell, {'pshdam': 300}, version, 200), 0)

    def test_carnavalo_pushes_four_cells_behind_a_poltroon_mask(self):
        for version in ('dofus3', 'beta'):
            with self.subTest(version=version):
                spells, spell = self._spell(version, 'Masqueraider', 18651)
                giver = next(other for other in spells if COWARDLY in other.gives_states)
                self.assertEqual([4], push_cells_by_cast(spells, [(giver.name, 0.0), (spell.name, 0.0)])[1:])

    def test_a_push_a_draw_decides_or_only_a_state_makes_stays_out_of_the_total(self):
        for char_class, spell_id, state in (('Ecaflip', 12859, HEADS), ('Foggernaut', 13822, HIGH_TIDE)):
            with self.subTest(spell_id=spell_id):
                _spells, spell = self._spell('dofus3', char_class, spell_id)
                self.assertEqual(state, spell.push_needs_state)
                self.assertEqual(0.0, push_value(spell, {'pshdam': 300}, 'dofus3', 200))

    def test_a_push_the_turn_counts_is_not_offered_again_as_a_condition(self):
        spells, spell = self._spell('dofus3', 'Masqueraider', 18651)
        extras = conditional_extras({'pshdam': 300}, spells, [(spell.name, 0.0)], game_version='dofus3',
                                    caster_level=200, pushback=True)
        self.assertEqual([], [row for row in extras if 'obstacle' in row[1]])

    def test_the_drunk_push_of_terror_is_its_shorter_one(self):
        for version in ('dofus3', 'beta', 'dofus2'):
            with self.subTest(version=version):
                self.assertEqual((2, 1), tuple(push_info(version, 12783)[key] for key in ('cells', 'otherwise')))
        self.assertEqual(2, push_info('dofus3', 12947)['otherwise'])
        self.assertEqual({'state': DOUBLE_ON_THE_FIELD, 'present': False}, push_info('dofus3', 12947)['needs'])
