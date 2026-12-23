# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Retro "dommages physiques" of effect 142 raise the Earth and Neutral hits of the turn, and no other."""
from django.test import SimpleTestCase

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import Castable

VERSIONS = ('retro', 'retrobeta')
SCIENCE_DU_BATON, MUTILATION = 16, 149
RAISED = {SCIENCE_DU_BATON: (25, 30), MUTILATION: (50, 60)}
PHYSICAL = ('neutdam', 'earthdam')
OTHER_ELEMENTS = ('firedam', 'waterdam', 'airdam')


class ARetroPhysicalDamageBoostTests(SimpleTestCase):

    def test_rank_six_raises_earth_and_neutral_alone(self):
        for version in VERSIONS:
            spells = {spell.spell_id: spell for spells in get_damage_spells_for_version(version).values()
                      for spell in spells}
            for spell_id, amounts in RAISED.items():
                for crit, amount in zip((False, True), amounts):
                    with self.subTest(version=version, spell=spell_id, crit=crit):
                        deltas = Castable(spells[spell_id], 5, crit=crit).buff_deltas(1)
                        self.assertEqual([amount] * 2, [deltas.get(stat) for stat in PHYSICAL])
                        self.assertFalse(set(OTHER_ELEMENTS) & set(deltas))
