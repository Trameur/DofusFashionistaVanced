"""A Wakfu result says which summons and which aptitudes its value leaves out."""
import os
from unittest import mock

from django.test import SimpleTestCase

from fashionistapulp import wakfu_presets, wakfu_solve, wakfu_turn, wakfu_value
from fashionistapulp.wakfu_stats import OUT_OF_COMBAT_CAPS

OSAMODAS = 2
ENIRIPSA = 7
IOP = 8
SADIDA = 10
LEVEL = 245
FIRE = ('fire',)
ARMOR_GIVEN, HEALS_PERFORMED = 6, 38
NO_SET = wakfu_value.ModelSolve((), None, False, reason='time limit')


class AResultNamesWhatItsValueLeavesOutTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from fashionistapulp.fashionista_config import get_items_db_path
        cls.path = get_items_db_path('wakfu')
        cls.structure = None
        if os.path.exists(cls.path):
            from fashionistapulp.structure import get_structure
            cls.structure = get_structure('wakfu')

    def setUp(self):
        if self.structure is None:
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')

    def not_counted(self, class_id, **options):
        """What a solve that found no set in its time says it does not count."""
        options.setdefault('reach', None)
        options.setdefault('elements', FIRE)
        with mock.patch.object(wakfu_value, 'solve', return_value=NO_SET):
            return wakfu_solve.solve_build(self.structure, level=LEVEL, class_id=class_id,
                                           seconds=20, **options).not_counted

    def test_an_osamodas_result_says_its_summons_and_its_gobgob_are_not_counted(self):
        for options in ({'preset': 'damage_mixed_single'}, {'reach': 'distance'}):
            with self.subTest(**options):
                said = [note for note in self.not_counted(OSAMODAS, **options)
                        if 'summon' in note]
                self.assertEqual(['Summons (spell 7348)', 'Gobgob (spell 7350)'],
                                 [note.partition(':')[0] for note in said])
                for note in said:
                    self.assertIn('is not counted', note)

    def test_a_sadida_result_names_the_dolls_its_spells_summon(self):
        said = [note for note in self.not_counted(SADIDA, preset='damage_mixed_single',
                                                  elements=('water',))
                if 'summon' in note]
        self.assertEqual(1, len(said))
        for doll in ('The Inflatable', 'The Greedy', 'The Sacrificial Doll', 'The Block',
                     'The Madoll'):
            self.assertIn(doll, said[0])

    def test_a_class_that_summons_nothing_has_no_note_of_summons(self):
        self.assertFalse([note for note in self.not_counted(ENIRIPSA, preset='heal')
                          if 'summon' in note])

    def test_a_class_whose_client_role_is_to_summon_has_a_note(self):
        summoners = []
        for class_id in range(1, 21):
            try:
                roles = wakfu_presets.official_roles(class_id, self.path)
            except ValueError:
                continue
            if set(roles) & set(wakfu_presets.NOT_MODELLED_ROLES):
                summoners.append(class_id)
                self.assertTrue(wakfu_presets.summon_notes(class_id, self.path), class_id)
        self.assertEqual([OSAMODAS, SADIDA], summoners)

    def aptitudes_named(self, class_id, preset):
        said = self.not_counted(class_id, preset=preset)
        return {ident for ident in wakfu_solve.UNVALUED_APTITUDES
                if any('(aptitude %d)' % ident in note for note in said)}

    def test_the_heals_performed_aptitude_is_named_only_when_no_heal_turn_prices_it(self):
        self.assertNotIn(HEALS_PERFORMED, self.aptitudes_named(ENIRIPSA, 'heal'))
        self.assertIn(HEALS_PERFORMED, self.aptitudes_named(ENIRIPSA, 'damage_mixed_single'))

    def test_the_armor_given_aptitude_is_named_only_when_no_armor_turn_prices_it(self):
        self.assertNotIn(ARMOR_GIVEN, self.aptitudes_named(1, 'support'))
        self.assertIn(ARMOR_GIVEN, self.aptitudes_named(ENIRIPSA, 'heal'))

    def test_an_aptitude_a_role_prices_carries_a_weight_and_one_it_names_carries_none(self):
        stats = {ARMOR_GIVEN: 'armor_given_percent', HEALS_PERFORMED: wakfu_value.FINAL_HEAL}
        sheet = {name.lower(): cap for name, cap in OUT_OF_COMBAT_CAPS.items()}
        sheet['hp'] = 20000
        book = wakfu_turn.SpellBook(self.path)
        try:
            for class_id, preset in ((1, 'support'), (ENIRIPSA, 'heal'), (ENIRIPSA, 'support'),
                                     (IOP, 'damage_melee_single'), (16, 'tank')):
                role = wakfu_presets.role(class_id, preset, FIRE, LEVEL, path=self.path)
                turns = wakfu_presets.build_turns(book, class_id, LEVEL, role, self.path)
                priced = wakfu_solve.priced_aptitudes(turns)
                weights = wakfu_value.linear_weights(role, LEVEL, sheet, turns)
                for ident, stat in stats.items():
                    with self.subTest(class_id=class_id, preset=preset, aptitude=ident):
                        self.assertEqual(ident in priced, bool(weights.get(stat)))
        finally:
            book.close()
