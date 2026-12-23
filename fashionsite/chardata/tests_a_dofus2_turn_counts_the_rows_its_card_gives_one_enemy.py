# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Dofus 2 turn counts the rows the 2.73 cards give one enemy on the cast, and no row that waits on somebody else."""
from django.test import SimpleTestCase

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import Castable, _search_best_turn, castable_spells
from chardata.spell_reference import get_spell_reference, push_cells, push_info, pushing_spell_ids
from chardata.spells_view import _CONDITIONAL_LABELS

CHAKRA_CONCENTRATION = 12903
MISCONSTRUAL = 12945
MORTUARY_MARK = 14313
DEVOURING_ARROW = 13084
LUCKY_SHOVEL = 29755
PARRY = 23386
BATRA = 14016
TRIBAL_PAINTBRUSH = 25866
MAELSTROM = 23747
HOT_IRON = 23756
DISTILLATION = 12815
KNELL = 13300
ARCANE_TORRENT = 14342
FIRE_LANCE = 23263
MUSPEL = 23750
GLYPHS = (12985, 12987, 12990, 12992, 13013, 13021, 13023, 13025)
MASKS = (13388, 13406, 13414)
HYPOGLYPH = 238
STICKY_BOMB = 13479
INEBRIATION = 12826
BLUFF = 29785
TURBULENT_WORD, SONAR, MANIFESTATION = 25860, 13873, 13710

HELD = {
    CHAKRA_CONCENTRATION: dict.fromkeys(range(4), 'trap_damage'),
    DEVOURING_ARROW: dict.fromkeys((4, 5, 6), 'initial_enemy'),
    LUCKY_SHOVEL: dict.fromkeys(range(4), 'trigger'),
    PARRY: dict.fromkeys(range(4), 'trigger'),
    BATRA: {1: 'trigger'},
    TRIBAL_PAINTBRUSH: dict.fromkeys(range(12), 'state'),
    DISTILLATION: {2: 'later_turn'},
    STICKY_BOMB: dict.fromkeys(range(4), 'trigger'),
    INEBRIATION: dict.fromkeys(range(4), 'state'),
}

# Ankama's French words, lower case
SAYS = {
    CHAKRA_CONCENTRATION: 'si elle subit des dommages de pièges',
    DEVOURING_ARROW: 'les dommages sont plus importants après chaque lancer sur une même cible',
    LUCKY_SHOVEL: 'si un ennemi la détruit, le lanceur lui occasionne des dommages',
    PARRY: "s'il subit des dommages en mêlée, occasionne des dommages",
    BATRA: "s'ils sont dans la zone d'effet du lanceur et d'un crapaud",
    TRIBAL_PAINTBRUSH: 'sur une cible peinte',
    MAELSTROM: "en ligne jusqu'à la case ciblée et dans un demi-cercle de 2 cases",
    HOT_IRON: 'dans un carré sans diagonale de 2 cases',
    DISTILLATION: "ne sont pas réappliqués sur les cibles déjà dans l'état",
    KNELL: 'nécessite de consommer au moins un',
    ARCANE_TORRENT: 'nécessite de générer au moins une',
    FIRE_LANCE: 'plante une lance incendiaire sur la cible',
    MUSPEL: 'retire toutes lances incendiaires',
    STICKY_BOMB: 'quand elle est activée, elle occasionne des dommages',
    INEBRIATION: "augmente la puissance de son invocateur lorsqu'il est porté",
    BLUFF: "si la main est vide : pioche 4 cartes aléatoires du poker d'ecaflip",
    TURBULENT_WORD: 'à la fin du tour de la cible, repousse les entités à son contact',
    SONAR: 'sur un allié : repousse les cibles (hors lanceur) depuis le centre',
    MANIFESTATION: 'si la case est ou devient libre',
}


def _generator():
    from chardata.tests import itemscraper_module
    return itemscraper_module('generate_damage_spells')


def _spells(version='dofus2'):
    return {spell.spell_id: spell for spells in get_damage_spells_for_version(version).values()
            for spell in spells}


def _text(spell_id):
    for entries in get_spell_reference('dofus2').values():
        for entry in entries:
            if entry.get('id') == spell_id:
                text = (entry.get('description') or {}).get('fr') or ''
                return ' '.join(text.replace('’', "'").lower().split())
    return ''


def _row(mask, zone, ranges='27-30', **extra):
    return dict({'element': 'FIRE', 'steals': False, 'heals': False, 'ranges': [ranges],
                 'triggers': 'I', 'situation': '%s|%s' % (mask, zone)}, **extra)


class InDofus2(SimpleTestCase):

    def setUp(self):
        from fashionistapulp.structure import set_current_game_version
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version('dofus2')

    def top(self, spell_id, crit=False):
        spell = _spells()[spell_id]
        return Castable(spell, len(spell.level_req) - 1, crit, (spell.counter or {}).get('start'))

    def ranges(self, spell_id):
        return [(effect.min_dam, effect.max_dam) for effect in self.top(spell_id).hits]

    def turn(self, char_class, names_of, ap):
        from fashionistapulp.structure import get_structure
        stats = {stat.key: 0 for stat in get_structure('dofus2').get_stats_list()}
        stats.update({'str': 450, 'int': 450, 'cha': 450, 'agi': 450, 'pow': 100})
        spells = [spell for spell in castable_spells(char_class, 200, 'dofus2')
                  if spell.spell_id in names_of]
        order = _search_best_turn(stats, spells, ap, False, None, 'dofus2')[1]
        ids = {spell.name: spell.spell_id for spell in spells}
        return [(ids[name], damage) for name, damage in order]


class TheCardsSayWhatTheseRowsNeedTests(SimpleTestCase):

    def test_each_french_card_says_so(self):
        for spell_id, words in SAYS.items():
            with self.subTest(spell=spell_id):
                self.assertIn(words, _text(spell_id))


class ARowWaitingOnSomebodyElseIsHeldBackTests(InDofus2):

    def test_each_listed_row_carries_what_it_waits_for(self):
        spells = _spells()
        for spell_id, held in HELD.items():
            with self.subTest(spell=spell_id):
                self.assertEqual(held, spells[spell_id].conditional)
                self.assertTrue(set(held.values()) <= set(_CONDITIONAL_LABELS))

    def test_a_cast_whose_every_hit_waits_is_worth_nothing_in_the_turn(self):
        for char_class, spell_id in (('Sram', CHAKRA_CONCENTRATION), ('Forgelance', PARRY),
                                     ('Eniripsa', TRIBAL_PAINTBRUSH)):
            with self.subTest(spell=spell_id):
                self.assertEqual([], self.top(spell_id).hits)
                self.assertNotIn(spell_id, {spell.spell_id for spell
                                            in castable_spells(char_class, 200, 'dofus2')})

    def test_a_sticky_bomb_and_a_barrel_give_nothing_when_they_are_laid(self):
        for spell_id in (STICKY_BOMB, INEBRIATION):
            with self.subTest(spell=spell_id):
                self.assertEqual([], self.top(spell_id).hits)
                self.assertEqual({}, self.top(spell_id).buff_deltas(1))

    def test_a_push_that_spares_the_enemy_hit_adds_no_collision(self):
        for spell_id in (TURBULENT_WORD, SONAR, MANIFESTATION):
            with self.subTest(spell=spell_id):
                self.assertIsNone(push_info('dofus2', spell_id))
                self.assertEqual(0, push_cells('dofus2', spell_id))
                self.assertNotIn(spell_id, pushing_spell_ids('dofus2'))

    def test_batra_lands_its_hit_without_the_poison_of_a_second_area(self):
        self.assertEqual([(27, 30)], self.ranges(BATRA))

    def test_the_lucky_shovel_gives_its_power_and_no_hit(self):
        shovel = self.top(LUCKY_SHOVEL)
        self.assertEqual([], shovel.hits)
        self.assertEqual({'pow': 40}, shovel.buff_deltas(1))

    def test_a_preview_of_one_neutral_point_is_no_row(self):
        spells = _spells()
        self.assertNotIn(MISCONSTRUAL, spells)
        self.assertNotIn(MORTUARY_MARK, spells)
        self.assertNotIn('neut', spells[CHAKRA_CONCENTRATION].effects.elements)


class OneEnemyTakesOneHitTests(InDofus2):

    def test_two_zones_that_never_share_an_enemy_land_one_hit(self):
        self.assertEqual([(29, 32)], self.ranges(MAELSTROM))
        self.assertEqual([(27, 30)], self.ranges(HOT_IRON))

    def test_the_generator_keeps_one_row_per_mask(self):
        generator = _generator()
        self.addCleanup(setattr, generator, 'ONE_HIT_IN_TWO_ZONES', generator.ONE_HIT_IN_TWO_ZONES)
        generator.ONE_HIT_IN_TWO_ZONES = {1: 'dans un carré'}
        rows = [_row(mask, zone) for mask in ('A,*E1', 'A,*E2') for zone in ('P1', 'W2')]
        spell = {'ankama_id': 1, 'description_fr': 'Dans un carré.'}
        self.assertEqual([rows[0], rows[2]], generator._rows_one_enemy_takes(spell, rows))
        self.assertEqual(rows, generator._rows_one_enemy_takes({'ankama_id': 2}, rows))
        with self.assertRaisesRegex(SystemExit, 'no longer one per zone'):
            generator._rows_one_enemy_takes(spell, rows[:3])
        with self.assertRaisesRegex(SystemExit, 'no longer says'):
            generator._rows_one_enemy_takes(dict(spell, description_fr='En ligne.'), rows)

    def test_the_generator_drops_only_the_rows_aimed_at_no_monster(self):
        generator = _generator()
        self.addCleanup(setattr, generator, 'NO_HIT_PREVIEWS', generator.NO_HIT_PREVIEWS)
        generator.NO_HIT_PREVIEWS = frozenset((1,))
        rows = [_row('A', 'P1'), _row('a,A,F50000', 'P1', '1')]
        self.assertEqual(rows[:1], generator._rows_one_enemy_takes({'ankama_id': 1}, rows))
        self.assertEqual(rows, generator._rows_one_enemy_takes({'ankama_id': 2}, rows))
        with self.assertRaisesRegex(SystemExit, 'none of its rows is a preview'):
            generator._rows_one_enemy_takes({'ankama_id': 1}, rows[:1])


class TheCastLandsWhatItsStatesAllowTests(InDofus2):

    def test_the_second_devouring_arrow_lands_the_next_stack(self):
        arrow = _spells()[DEVOURING_ARROW]
        self.assertTrue(arrow.stacks_on_recast)
        self.assertEqual([(11, 13)], self.ranges(DEVOURING_ARROW))
        turn = self.turn('Cra', (DEVOURING_ARROW,), 6)
        self.assertEqual([DEVOURING_ARROW] * 2, [spell_id for spell_id, _damage in turn])
        self.assertAlmostEqual(25.0 / 12, turn[1][1] / turn[0][1], delta=0.05)

    def test_distillation_lands_its_hit_and_the_first_tick_of_its_poison(self):
        cast = self.top(DISTILLATION)
        self.assertEqual([(10, 12), (13, 16)], self.ranges(DISTILLATION))
        self.assertEqual([None, 'turn_begin'],
                         [cast.late_by_effect.get(id(effect)) for effect in cast.hits])

    def test_knell_and_arcane_torrent_land_at_least_one_boost(self):
        self.assertEqual([(9, 9)] * 4, self.ranges(KNELL))
        self.assertEqual([(6, 6)] * 4, self.ranges(ARCANE_TORRENT))

    def test_a_feca_turn_lays_one_elemental_glyph(self):
        spells = _spells()
        for spell_id in GLYPHS:
            barred = [[HYPOGLYPH]] * len(spells[spell_id].level_req)
            with self.subTest(spell=spell_id):
                self.assertEqual({'forbids': barred, 'gives': barred}, spells[spell_id].caster_states)
        self.assertEqual(1, len(self.turn('Feca', GLYPHS, 12)))

    def test_only_the_elemental_glyphs_and_the_masks_bar_each_other(self):
        self.assertEqual(set(GLYPHS + MASKS), {
            spell_id for spell_id, spell in _spells().items() if spell.caster_states
            and any(set(given) & set(barred) for given, barred in zip(
                spell.caster_states.get('gives') or [], spell.caster_states.get('forbids') or []))})


class AnIncendiaryLancePlantedAgainLeavesWithItsHitTests(InDofus2):

    def dealt(self, ids, ap):
        turn = self.turn('Forgelance', ids, ap)
        self.assertTrue(turn)
        return [round(damage) for _spell_id, damage in turn], [spell_id for spell_id, _damage in turn]

    def test_the_second_fire_lance_on_the_enemy_adds_the_lances_hit(self):
        (first,), _order = self.dealt((FIRE_LANCE,), 3)
        both, _order = self.dealt((FIRE_LANCE,), 6)
        self.assertEqual(2, len(both))
        self.assertEqual(first, both[0])
        # 18 to 20 against 23 to 26, without a critical hit
        self.assertAlmostEqual(19.0 / 24.5, (both[1] - first) / first, delta=0.02)

    def test_maelstrom_plants_it_and_muspel_only_takes_it_away(self):
        spells = _spells()
        (alone,), _order = self.dealt((MUSPEL,), 4)
        damage, order = self.dealt((MUSPEL, MAELSTROM), 7)
        self.assertEqual([MAELSTROM, MUSPEL], order)
        self.assertGreater(damage[1], alone)
        self.assertEqual([[(-1, (('=', 1),))]], spells[MUSPEL].counter['moves'])

    def test_the_steps_plant_then_take_away(self):
        from chardata.spell_combo import counter_after
        for spell_id in (FIRE_LANCE, MAELSTROM):
            for steps in _spells()[spell_id].counter['moves']:
                self.assertEqual([1, 0], [counter_after(steps, value) for value in (0, 1)])

    def test_a_lance_whose_hit_is_no_longer_read_stops_the_generator(self):
        generator = _generator()
        self.addCleanup(setattr, generator, 'PLANTED_ON_THE_TARGET', generator.PLANTED_ON_THE_TARGET)
        generator.PLANTED_ON_THE_TARGET = {9: 7}
        fire = next(number for number, token in generator.ELEMENT_ID_TO_TOKEN.items() if token == 'FIRE')

        def child(mask):
            return {9: {'levels': [{'effects': [{'effect_id': 99, 'effect_element': fire, 'target_mask': mask,
                                                'dice': {'min': 18, 'max': 20},
                                                'effect_metadata': {'category': 2}}]}]}}

        def cast(mask):
            return {'ankama_id': 1, 'levels': [{'effects': [{'effect_id': 1160, 'triggers': 'I', 'target_mask': mask,
                                                             'dice': {'min': 9, 'max': 1}}]}]}

        element, ranges, counter = generator._planted_hit(cast('A'), 1, child('A,E7'))
        self.assertEqual(('FIRE', 3), (element, len(counter['moves'][0])))
        self.assertEqual(1, len(ranges))
        self.assertEqual(1, len(generator._planted_hit(cast('A,E7'), 1, child('A,E7'))[2]['moves'][0]))
        self.assertIsNone(generator._planted_hit(cast('C'), 1, child('A,E7')))
        with self.assertRaisesRegex(SystemExit, 'no longer read'):
            generator._planted_hit(cast('A'), 1, child('A'))


class TheOtherVersionsKeepTheirReadingTests(SimpleTestCase):

    def test_only_dofus2_lists_these_spells(self):
        generator = _generator()
        for listed in (generator.ONE_HIT_IN_TWO_ZONES_BY_VERSION,
                       generator.HIT_AND_POISON_OF_ONE_CAST_BY_VERSION,
                       generator.BUFFS_FROM_THE_SUMMON_BY_VERSION,
                       generator.PLANTED_ON_THE_TARGET_BY_VERSION):
            self.assertTrue(listed['dofus2'])
            self.assertFalse(listed['dofus3'])
            self.assertFalse(listed['beta'])

    def test_a_state_the_cast_does_not_give_bars_nothing(self):
        generator = _generator()
        gives = {'effect_id': 950, 'value': 5, 'target_mask': 'C', 'triggers': 'I'}

        def states(criterion, *effects):
            return generator._states_barring_the_next_casts(
                {'levels': [{'states_criterion': criterion, 'effects': list(effects)}]})

        self.assertEqual({'forbids': [[5]], 'gives': [[5]]}, states('HS!5', gives))
        for criterion, effect in (('HS!5', dict(gives, value=6)), ('HS!5', dict(gives, target_mask='A')),
                                  ('HS!5', dict(gives, triggers='TE')), ('HS!5', dict(gives, delay=1)),
                                  ('HS=5', gives), ('HS!5&HS!7', gives), (None, gives)):
            with self.subTest(criterion=criterion, effect=effect):
                self.assertIsNone(states(criterion, effect))
