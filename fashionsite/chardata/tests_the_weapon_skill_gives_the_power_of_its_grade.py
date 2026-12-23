# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from django.test import SimpleTestCase

from chardata.spell_combo import buffs_in_force


class TheWeaponSkillGivesThePowerOfItsGradeTests(SimpleTestCase):

    def test_each_grade_opens_at_its_level_with_its_power(self):
        """Clients 2.73.3.14, 3.8.4.9 and 3.8.8.17, spell 3506: 100, 200, 300 and 120, 240, 360 on a critical."""
        for level, plain, critical in ((29, None, None), (30, 100, 120), (96, 100, 120),
                                       (97, 200, 240), (163, 200, 240), (164, 300, 360),
                                       (200, 300, 360)):
            for version in ('dofus2', 'dofus3', 'beta'):
                for state, power in (('n1', plain), ('c1', critical)):
                    with self.subTest(version=version, level=level, state=state):
                        self.assertEqual({'powweap': power} if power else {}, buffs_in_force(
                            'Iop', level, version, {'Weapon Skill': state}))
