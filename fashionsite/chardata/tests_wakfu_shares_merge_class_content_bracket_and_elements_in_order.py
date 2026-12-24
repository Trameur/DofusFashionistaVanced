import os
from unittest import mock

from django.test import SimpleTestCase

from fashionistapulp import wakfu_presets


class WakfuSharesMergeClassContentBracketAndElementsInOrderTests(SimpleTestCase):
    IOP, CRA = 8, 9
    PAIR = ('fire', 'water')

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from fashionistapulp.fashionista_config import get_items_db_path
        cls.path = get_items_db_path('wakfu')

    def setUp(self):
        if not os.path.exists(self.path):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')

    def table(self, class_id=IOP, content='pvm', bracket=245, elements=PAIR):
        return wakfu_presets.shares(class_id, 'tank', elements, content, bracket, self.path)

    def entry(self):
        return {self.IOP: {'tank': {
            'lock': 0.2,
            'by_content': {'pvp': {'lock': 0.3, 'life': 1.5}},
            'by_bracket': {245: {'lock': 0.4}},
            'by_elements': {self.PAIR: {'lock': 0.5}}}}}

    def test_each_level_overrides_the_one_before_it(self):
        with mock.patch.dict(wakfu_presets.SHARES, self.entry()):
            self.assertEqual(0.5, self.table(content='pvp')['lock'])
            self.assertEqual(0.4, self.table(elements=('air', 'earth'))['lock'])
            self.assertEqual(0.3, self.table(content='pvp', bracket=230, elements=('air',))['lock'])
            self.assertEqual(0.2, self.table(bracket=230, elements=('air',))['lock'])

    def test_a_level_keeps_the_components_it_does_not_name(self):
        with mock.patch.dict(wakfu_presets.SHARES, self.entry()):
            pvp = self.table(content='pvp', bracket=230, elements=('air',))
            pvm = self.table(bracket=230, elements=('air',))
        self.assertEqual(1.5, pvp['life'])
        self.assertEqual(1.0, pvm['life'])
        self.assertEqual(pvm['damage'], pvp['damage'])

    def test_the_element_key_does_not_depend_on_the_order_given(self):
        with mock.patch.dict(wakfu_presets.SHARES, self.entry()):
            self.assertEqual(0.5, self.table(elements=('water', 'fire'))['lock'])

    def test_the_level_names_never_reach_the_table(self):
        with mock.patch.dict(wakfu_presets.SHARES, self.entry()):
            names = set(self.table(content='pvp'))
        self.assertFalse(names & set(wakfu_presets.SHARE_LEVELS))

    def test_the_pvp_shares_are_added_after_the_levels(self):
        with mock.patch.dict(wakfu_presets.SHARES, self.entry()):
            plain = self.table(content='pvp', bracket=230, elements=('air',))
        for name, share in wakfu_presets.PVP_SHARES.items():
            self.assertAlmostEqual(share, plain[name])

    def test_the_levels_leave_the_other_classes_unchanged(self):
        before = self.table(self.CRA, content='pvp')
        with mock.patch.dict(wakfu_presets.SHARES, self.entry()):
            self.assertEqual(before, self.table(self.CRA, content='pvp'))
