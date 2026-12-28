from unittest import skipUnless

from django.test import TestCase

from chardata.node_for_tests import NODE, run_node
from chardata.spells_view import _create_weapon_web_digest
from chardata.tests_a_dofus3_weapon_with_no_base_crit_never_crits import _weapon
from chardata.tests_the_compare_page_and_the_spell_table_hit_alike import _between
from fashionistapulp.structure import set_current_game_version

HARNESS = """
var charStats = {ch: 100, cridam: 80};
eval(process.argv[1]);
console.log(JSON.stringify(hasCritBlock(JSON.parse(process.argv[2]))));
"""


class WeaponCardTests(TestCase):

    def digest(self, chance):
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version('touch')
        weapon = _weapon(chance)
        weapon.name = weapon.localized_name = 'Mist Bow'
        weapon.type = 'Weapon'
        weapon.level = 80
        weapon.is_mageable = False
        return _create_weapon_web_digest(weapon)

    def test_only_zero_chance_removes_the_rows_even_with_a_zero_bonus(self):
        never = self.digest(0)
        self.assertTrue(any(never['non_crit_dams']))
        self.assertIsNone(never['crit_dams'])
        self.assertTrue(any(self.digest(15)['crit_dams']))

    @skipUnless(NODE, 'node is not installed')
    def test_critical_stats_on_the_build_do_not_open_a_critical_section(self):
        source = _between('spells.html', 'hasCritBlock', 'appendHpShareRows')
        for chance in (0, 15):
            rows = self.digest(chance)['crit_dams']
            self.assertEqual(chance > 0, run_node(HARNESS, source, {
                'crit_dams': None if rows is None else [len(row) for row in rows]}))
