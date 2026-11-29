# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A damage spell the game lets crit has crit damage rows, and one it does not has none."""
from django.test import SimpleTestCase

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_reference import get_spell_reference

VERSIONS = ('dofus3', 'beta')
FORGELANCE = ('Cyclone Lancer', 'Lance of the Lake', 'Seismic Pike', 'Slingshot',
             'Lightning-Javelin', 'Fire Lance', 'No Myr Javelin', 'Elding')


def _hits(rows_by_level):
    return [effect for rows in rows_by_level for effect in rows
            if 'buff' not in effect.element]


def _crit_chance_in_game(version):
    chances = {}
    for entries in get_spell_reference(version).values():
        for entry in entries or []:
            chances.setdefault(entry['id'], entry.get('crit'))
    return chances


def _compare(version):
    chances = _crit_chance_in_game(version)
    compared, wrong = 0, []
    for spells in get_damage_spells_for_version(version).values():
        for spell in spells:
            digest = spell.get_effects_digest()
            if not _hits(digest.non_crit_dams):
                continue
            crit = chances[spell.spell_id]
            crits_in_game = bool(crit) and any((chance or 0) > 0 for chance in crit)
            has_crit_rows = bool(_hits(digest.crit_dams))
            compared += 1
            if crits_in_game != has_crit_rows:
                wrong.append((spell.name, spell.spell_id, crit, has_crit_rows))
    return compared, wrong


class EveryCritInGameHasCritRowsTests(SimpleTestCase):

    def test_the_rows_and_the_game_agree_on_which_spells_crit(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                compared, wrong = _compare(version)
                self.assertEqual([], wrong)
                self.assertGreater(compared, 400)

    def test_the_comparison_sees_a_spell_that_crits_without_crit_rows(self):
        spells = get_damage_spells_for_version('dofus3')
        victim = next(spell for rows in spells.values() for spell in rows
                      if _hits(spell.get_effects_digest().crit_dams))
        digest = victim.get_effects_digest()
        saved = digest.crit_dams
        self.addCleanup(setattr, digest, 'crit_dams', saved)
        digest.crit_dams = [[] for _ in saved]
        _compared, wrong = _compare('dofus3')
        self.assertEqual([victim.spell_id], [spell_id for _n, spell_id, _c, _h in wrong])

    def test_every_forgelance_spell_crits_higher_than_it_hits(self):
        for version in VERSIONS:
            spells = {spell.name: spell
                      for spell in get_damage_spells_for_version(version)['Forgelance']}
            for name in FORGELANCE:
                with self.subTest(version=version, spell=name):
                    digest = spells[name].get_effects_digest()
                    normal = max(effect.max_dam for effect in _hits(digest.non_crit_dams))
                    critical = max(effect.max_dam for effect in _hits(digest.crit_dams))
                    self.assertGreater(critical, normal)
