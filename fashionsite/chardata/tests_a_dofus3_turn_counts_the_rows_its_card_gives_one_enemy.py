# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Dofus 3 or Beta turn counts the rows the cards give one enemy on the cast, and no row that waits on somebody else."""
from django.test import SimpleTestCase

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import Castable, _search_best_turn, castable_spells
from chardata.spell_reference import get_spell_reference, push_cells, push_info, pushing_spell_ids
from chardata.tests import itemscraper_module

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
STICKY_BOMB = 13479
INEBRIATION = 12826
BLUFF = 29785
ODYSSEY, TURBULENT_WORD, SONAR, MANIFESTATION = 14589, 25860, 13873, 13710
PREVIEWS_ONLY = (12945, 14313)
GLYPHS = (12985, 12987, 12990, 12992, 13013, 13021, 13023, 13025)
HYPOGLYPH = 238
NEW_MOON, HUMERUS = 14321, 13794
PASTURELAND, REINFORCED_PROTECTION = 13013, 12997
EXTINCTION, AFFLICTION, BOOMERANG_ARROW = 14594, 14584, 32432
JASS, LUCK, BLAKJAK, BELOTE = 12864, 12848, 12870, 12866

# Ankama's French words, lower case
SAYS = {
    CHAKRA_CONCENTRATION: 'si elle subit des dommages de pièges',
    PARRY: "s'il subit des dommages en mêlée",
    KNELL: 'nécessite de consommer au moins un',
    TRIBAL_PAINTBRUSH: 'augmente les dommages poussée du lanceur pour chaque allié touché',
    STICKY_BOMB: "lorsqu'elle est activée, elle occasionne des dommages",
    INEBRIATION: "augmente la puissance de son invocateur lorsqu'il est porté",
    BLUFF: "pioche 4 cartes aléatoires du poker d'ecaflip avant d'appliquer les effets si la main est vide",
    ODYSSEY: 'sur un allié : repousse la cible',
    TURBULENT_WORD: 'repousse les entités au contact de la cible à la fin de son tour',
    SONAR: 'sur un allié : repousse les cibles depuis le centre',
    MANIFESTATION: 'si la case est ou devient libre',
    NEW_MOON: 'le transforme en bête',
    REINFORCED_PROTECTION: 'augmente les caractéristiques du lanceur selon ses armures élémentaires actives',
    EXTINCTION: 'si le sort est projeté dans un portail',
    AFFLICTION: 'si le sort est projeté dans un portail',
    BOOMERANG_ARROW: "à la fin du tour de ce dernier s'il est aligné avec elle",
    JASS: 'les dommages du sort sont augmentés selon les cartes de pique dans la main',
    LUCK: 'les dommages du sort sont augmentés selon les cartes de trèfle dans la main',
    BLAKJAK: 'les dommages du sort sont augmentés selon les cartes de cœur dans la main',
    BELOTE: 'les dommages du sort sont augmentés selon les cartes de carreau dans la main',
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

    def test_a_sticky_bomb_and_a_barrel_land_nothing_when_they_are_laid(self):
        for _version, spells in self.each_version():
            for spell_id, waits in ((STICKY_BOMB, 'trigger'), (INEBRIATION, 'state')):
                self.assertEqual(dict.fromkeys(range(4), waits), spells[spell_id].conditional)
                cast = self.top(spells[spell_id])
                self.assertEqual([], cast.hits)
                self.assertEqual({}, cast.buff_deltas(1))

    def test_a_push_that_spares_the_enemy_hit_adds_no_collision(self):
        for version, _spells_by_id in self.each_version():
            for spell_id in (ODYSSEY, TURBULENT_WORD, SONAR, MANIFESTATION):
                self.assertIsNone(push_info(version, spell_id))
                self.assertEqual(0, push_cells(version, spell_id))
                self.assertNotIn(spell_id, pushing_spell_ids(version))

    def test_the_listed_pushes_stop_the_reference_when_their_card_changes(self):
        module = itemscraper_module('store_spell_reference')
        listed = module.PUSHES_OFF_THE_TARGET_FROM_THE_CARD
        self.assertEqual({ODYSSEY, TURBULENT_WORD, SONAR, MANIFESTATION}, set(listed))
        self.assertTrue(module._pushes_its_target(BLUFF, 'Repousse la cible.', listed))
        self.assertFalse(module._pushes_its_target(ODYSSEY, 'Sur un allié : repousse la cible.', listed))
        with self.assertRaises(ValueError):
            module._pushes_its_target(ODYSSEY, 'Repousse la cible.', listed)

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

    def turn(self, version, char_class, spell_ids, ap):
        from fashionistapulp.structure import get_structure
        stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
        spells = [spell for spell in castable_spells(char_class, 200, version) if spell.spell_id in spell_ids]
        self.assertEqual(len(spell_ids), len(spells))
        return _search_best_turn(stats, spells, ap, False, None, version)

    def test_new_moon_turns_the_ouginak_into_a_beast_for_twenty_percent_more_final_damage(self):
        for version, spells in self.each_version():
            self.assertEqual({'final': 20}, self.top(spells[NEW_MOON]).buff_deltas(1))
            plain, _order = self.turn(version, 'Ouginak', (HUMERUS,), 12)
            total, order = self.turn(version, 'Ouginak', (HUMERUS, NEW_MOON), 12)
            self.assertEqual('New Moon', order[0][0])
            self.assertEqual(1, [name for name, _damage in order].count('New Moon'))
            self.assertGreater(total, plain)

    def test_pastureland_shows_the_boost_of_its_aura_and_does_not_count_it(self):
        for _version, spells in self.each_version():
            spell = spells[PASTURELAND]
            (row, waits), = spell.waiting_buffs.items()
            self.assertEqual(('buff_final', 'in_the_aura'), (spell.effects.elements[row], waits))
            self.assertFalse(self.top(spell).buff_deltas(1))
            self.assertEqual([(31, 35)], self.ranges(spell))

    def test_reinforced_protection_raises_no_characteristic_without_an_armour(self):
        for _version, spells in self.each_version():
            spell = spells[REINFORCED_PROTECTION]
            self.assertEqual(dict.fromkeys(range(4), 'state'), spell.waiting_buffs)
            self.assertFalse(self.top(spell).buff_deltas(1))

    def test_a_poison_through_a_portal_is_shown_and_not_counted(self):
        for _version, spells in self.each_version():
            for spell_id, waits, hit in ((EXTINCTION, 'portal_turn_end', (32, 35)),
                                         (AFFLICTION, 'portal_turn_begin', (23, 26))):
                spell = spells[spell_id]
                self.assertEqual({1: waits}, spell.conditional)
                self.assertNotIn(1, spell.delayed or {})
                self.assertEqual([hit], self.ranges(spell))
                self.assertEqual([('', [0]), ('Through a portal', [1])], spell.aggregates)

    def test_the_steal_boomerang_arrow_ends_the_turn_with_is_shown_and_not_counted(self):
        for _version, spells in self.each_version():
            spell = spells[BOOMERANG_ARROW]
            self.assertEqual({1: 'aligned_at_turn_end'}, spell.conditional)
            self.assertEqual([(26, 29)], self.ranges(spell))
            self.assertIn([1], [list(indexes) for _label, indexes in spell.aggregates])

    def test_the_queen_a_suit_spell_draws_raises_its_next_cast_by_three(self):
        for version, spells in self.each_version():
            for spell_id in (JASS, LUCK, BLAKJAK, BELOTE):
                spell = spells[spell_id]
                rows = spell.effects.non_crit_ranges
                self.assertEqual(['Stack 0', 'Stack 1'], [label for label, _indexes in spell.aggregates])
                self.assertEqual([(row.min_dam + 3, row.max_dam + 3) for row in rows[0]],
                                 [(row.min_dam, row.max_dam) for row in rows[1]])
                _total, order = self.turn(version, 'Ecaflip', (spell_id,), 6)
                self.assertEqual([0, 3], [round(damage - order[0][1], 6) for _name, damage in order])

    def test_each_new_wait_has_words_in_every_language(self):
        from django.utils import translation
        from chardata.spells_view import _CONDITIONAL_LABELS
        for waits in ('in_the_aura', 'portal_turn_begin', 'portal_turn_end', 'aligned_at_turn_end'):
            said = set()
            for language in ('en', 'fr', 'es', 'pt', 'de'):
                with translation.override(language):
                    said.add(str(_CONDITIONAL_LABELS[waits]))
            self.assertEqual(5, len(said), waits)


class TheGeneratorReadsTheBuffsOfTheSpellsACastRunsTests(SimpleTestCase):

    def setUp(self):
        self.module = itemscraper_module('generate_damage_spells')
        held = self.module.BUFFS_OF_THE_SPELLS_RUN
        self.addCleanup(setattr, self.module, 'BUFFS_OF_THE_SPELLS_RUN', held)
        self.module.BUFFS_OF_THE_SPELLS_RUN = True

    def effect(self, effect_id, child=0, mask='C', **more):
        return dict({'effect_id': effect_id, 'dice': {'min': child, 'max': 1}, 'target_mask': mask, 'triggers': 'I',
                     'delay': 0, 'random': 0, 'flags': 79, 'effect_metadata': {'description': {'en': ''}}}, **more)

    def raises(self, mask='C', **more):
        return self.effect(1171, mask=mask, **dict({'dice': {'min': 20, 'max': 0}, 'effect_metadata': {
            'characteristic': 107, 'bonus_type': 1, 'description': {'en': '#1% final damage'}}}, **more))

    def waits(self, run, buff):
        """What each buff the cast gives its caster through the spell it runs waits for."""
        lookup = {2: {'ankama_id': 2, 'levels': [{'grade': 1, 'effects': [buff]}]}}
        rows = self.module._buffs_of_the_spells_run({'ankama_id': 1, 'levels': [{'effects': [run]}]}, 1, lookup)
        return [(token, row['normal'], row['waits'] - {None}) for (token, _gates), row in rows.items()]

    def test_a_buff_of_a_spell_run_on_the_caster_lands_on_the_cast(self):
        self.assertEqual([('buff_final', ['20'], set())], self.waits(self.effect(1160, 2), self.raises()))

    def test_a_buff_of_an_aura_waits_for_whoever_stands_in_it(self):
        self.assertEqual([('buff_final', ['20'], {'in_the_aura'})],
                         self.waits(self.effect(1091, 2, 'a'), self.raises('a')))

    def test_a_gate_an_event_or_a_later_turn_on_the_way_leaves_the_buff_out(self):
        for run, buff in ((self.effect(1160, 2, 'C,E9'), self.raises()), (self.effect(1160, 2, 'a,A'), self.raises()),
                          (self.effect(1160, 2, triggers='D'), self.raises()),
                          (self.effect(1160, 2, delay=1), self.raises()), (self.effect(1160, 2, random=50), self.raises()),
                          (self.effect(1160, 2), self.raises('C,E9')), (self.effect(1160, 2), self.raises('a')),
                          (self.effect(1160, 2), self.raises(triggers='TB')), (self.effect(1160, 2), self.raises(delay=1)),
                          (self.effect(1160, 2, flags=95), self.raises()), (self.effect(1091, 2, 'a'), self.raises('A'))):
            with self.subTest(run=run, buff=buff):
                self.assertEqual([], self.waits(run, buff))
