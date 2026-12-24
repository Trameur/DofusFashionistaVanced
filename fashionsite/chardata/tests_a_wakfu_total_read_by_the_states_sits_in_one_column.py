from chardata.wakfu_invented_sublimation_model import (
    ALPHA, LEVEL, SublimationModelCase, state)

FURY, SCROLL = 3, 120
WEIGHTS = {'hp': 1, 'ferocity': 2}


class ATotalReadByTheStatesSitsInOneColumnTests(SublimationModelCase):
    def invent_a_condition(self, bound):
        self.invent({FURY: state(lines=[('B', 'ferocity', 40, 0, (0,))],
                                 conditions=[('GetCharac', 'hp', '>=', bound)])},
                    {SCROLL: (FURY, 1, 'normal', ())})

    def test_the_rows_of_a_condition_name_the_total_and_not_each_piece(self):
        from fashionistapulp.wakfu_model import WakfuBuild
        self.invent_a_condition(5000)
        build = WakfuBuild(self.structure, LEVEL, WEIGHTS, class_id=ALPHA,
                           sublimations='optimistic').build()
        self.assertGreater(len(build.problem.row('total_hp').terms), 10)
        read = [row for row in build.problem.rows() if row.name.startswith(('holds_', 'fails_'))]
        self.assertTrue(read)
        for row in read:
            pieces = [name for _coefficient, name in row.terms if name.startswith('w_')]
            self.assertEqual([], pieces, row.name)
            self.assertIn('tl_hp', [name for _coefficient, name in row.terms], row.name)

    def test_a_condition_that_holds_still_counts_its_line(self):
        self.invent_a_condition(5000)
        build, worn = self.sublimate(WEIGHTS)
        self.assertTrue(worn.sublimations)
        self.assertEqual(worn.sheet_totals['ferocity'] + 40, worn.totals['ferocity'])
        self.assert_objective_is_read_back(build, worn)

    def test_a_condition_out_of_reach_still_counts_nothing(self):
        self.invent_a_condition(10 ** 6)
        build, worn = self.sublimate(WEIGHTS)
        self.assertEqual(worn.sheet_totals['ferocity'], worn.totals['ferocity'])
        self.assert_objective_is_read_back(build, worn)
