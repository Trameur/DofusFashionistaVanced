# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Dofus 3 or Beta turn counts the rows the cards give one enemy on the cast, and no row that waits on somebody else."""
from django.test import SimpleTestCase

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import Castable, _search_best_turn, castable_spells
from chardata.spell_reference import get_spell_reference

VERSIONS = ('dofus3', 'beta')
CHAKRA_CONCENTRATION = 12903
PARRY = 23386
KNELL = 13300
ARCANE_TORRENT = 14342
TRIBAL_PAINTBRUSH = 25866
LUCKY_SHOVEL = 29755
MAELSTROM = 23747
HOT_IRON = 23756
DISTILLATION = 12815
PREVIEWS_ONLY = (12945, 14313)
GLYPHS = (12985, 12987, 12990, 12992, 13013, 13021, 13023, 13025)
HYPOGLYPH = 238

# Ankama's French words, lower case
SAYS = {
    CHAKRA_CONCENTRATION: 'si elle subit des dommages de pièges',
    PARRY: "s'il subit des dommages en mêlée",
    KNELL: 'nécessite de consommer au moins un',
    TRIBAL_PAINTBRUSH: 'augmente les dommages poussée du lanceur pour chaque allié touché',
}
SAYS.update(dict.fromkeys(GLYPHS, "empêche l'utilisation d'autres glyphes élémentaires dans le même tour"))


def _spells(version):
    return {spell.spell_id: spell for spells in get_damage_spells_for_version(version).values()
            for spell in spells}


class ADofus3TurnCountsTheRowsItsCardGivesOneEnemyTests(SimpleTestCase):

    def each_version(self):
        from fashionistapulp.structure import set_current_game_version
        self.addCleanup(set_current_game_version, 'dofus3')
        for version in VERSIONS:
            set_current_game_version(version)
            with self.subTest(version=version):
                yield version, _spells(version)

    def top(self, spell, crit=False):
        return Castable(spell, len(spell.level_req) - 1, crit)

    def ranges(self, spell):
        return [(effect.min_dam, effect.max_dam) for effect in self.top(spell).hits]

    def test_each_french_card_says_so(self):
        for version, _spells_by_id in self.each_version():
            said = {entry.get('id'): ' '.join((entry['description'].get('fr') or '').replace('\u2019', "'").lower().split())
                    for entries in get_spell_reference(version).values() for entry in entries or ()}
            for spell_id, words in SAYS.items():
                with self.subTest(spell=spell_id):
                    self.assertIn(words, said[spell_id])

    def test_chakra_concentration_and_parry_land_nothing_on_the_cast(self):
        for _version, spells in self.each_version():
            for spell_id, waits in ((CHAKRA_CONCENTRATION, 'trap_damage'), (PARRY, 'trigger')):
                self.assertEqual(dict.fromkeys(range(4), waits), spells[spell_id].conditional)
                self.assertEqual([], self.top(spells[spell_id]).hits)

    def test_a_preview_of_one_neutral_point_is_no_row(self):
        for _version, spells in self.each_version():
            self.assertFalse(set(PREVIEWS_ONLY) & set(spells))

    def test_knell_starts_at_its_first_stack_and_arcane_torrent_without_any(self):
        for _version, spells in self.each_version():
            self.assertEqual('Stack 1', spells[KNELL].aggregates[0][0])
            self.assertEqual([(6, 6)] * 4, self.ranges(spells[KNELL]))
            self.assertEqual('Stack 0', spells[ARCANE_TORRENT].aggregates[0][0])

    def test_tribal_paintbrush_hits_an_enemy_it_just_paints_and_boosts_no_push(self):
        for _version, spells in self.each_version():
            cast = self.top(spells[TRIBAL_PAINTBRUSH])
            self.assertEqual([(19, 22)], self.ranges(spells[TRIBAL_PAINTBRUSH]))
            self.assertFalse(cast.buff_deltas(1))
            self.assertEqual(['state'], list(spells[TRIBAL_PAINTBRUSH].waiting_buffs.values()))

    def test_a_feca_turn_lays_one_elemental_glyph(self):
        from fashionistapulp.structure import get_structure
        for version, spells in self.each_version():
            for spell_id in GLYPHS:
                barred = [[HYPOGLYPH]] * len(spells[spell_id].level_req)
                self.assertEqual({'forbids': barred, 'gives': barred}, spells[spell_id].caster_states)
            stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
            stats.update({'str': 450, 'int': 450, 'cha': 450, 'agi': 450})
            glyphs = [spell for spell in castable_spells('Feca', 200, version) if spell.spell_id in GLYPHS]
            self.assertEqual(len(GLYPHS), len(glyphs))
            self.assertEqual(1, len(_search_best_turn(stats, glyphs, 12, False, None, version)[1]))

    def test_the_spells_redesigned_since_2_73_keep_their_own_rows(self):
        for _version, spells in self.each_version():
            self.assertEqual([(32, 36)], self.ranges(spells[MAELSTROM]))
            self.assertEqual([(30, 34)], self.ranges(spells[HOT_IRON]))
            self.assertEqual({'pow': 40}, self.top(spells[LUCKY_SHOVEL]).buff_deltas(1))
            self.assertFalse(spells[LUCKY_SHOVEL].conditional)
            # One tick, the poison lasting one turn
            self.assertEqual({'turn_begin'}, set(self.top(spells[DISTILLATION]).late_by_effect.values()))
            self.assertNotIn(13084, spells)
            self.assertNotIn(14016, spells)
