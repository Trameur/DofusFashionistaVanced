# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Dofus 2 card gives a heal, a steal or a held hit its own line even when its numbers are those of the first line."""
from django.test import SimpleTestCase

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spells_view import _create_spell_web_digest

HIT, STEAL, HEAL = 'hit', 'steal', 'heal'

# {spell id: the lines of the card at the last rank, each (label, [(kind, damage)])}
LINES = {
    13217: [('', [(HIT, '37-40')]), ('', [(HEAL, '37-40')])],
    25864: [('', [(HIT, '28-32')]), ('', [(HEAL, '28-32')])],
    25869: [('', [(HIT, '35-38')]), ('', [(HEAL, '35-38')])],
    25873: [('', [(HIT, '46-50')]), ('', [(HEAL, '46-50')])],
    25879: [('', [(HIT, '22-24')]), ('', [(HEAL, '22-24')])],
    25880: [('', [(HIT, '33-37')]), ('', [(HEAL, '33-37')])],
    25883: [('', [(HIT, '16-18')]), ('', [(HEAL, '16-18')])],
    14273: [('', [(HIT, '29-32')]), ('', [(HEAL, '29-32')])],
    12551: [('', [(HIT, '31-35')]), ('', [(HEAL, '31-35')])],
    14021: [('', [(HIT, '26-29')]), ('', [(HEAL, '26-29')])],
    14022: [('', [(HIT, '8-10')]), ('', [(HEAL, '8-10')])],
    14606: [('', [(HIT, '27-31')]), ('Through a portal', [(STEAL, '27-31')])],
    14608: [('', [(HIT, '20-23')]), ('Through a portal', [(STEAL, '20-23')])],
    13757: [('', [(HIT, '17-19')]), ('State 516', [(STEAL, '17-19')])],
    13790: [('', [(HIT, '20-22')]), ('State 516', [(STEAL, '20-22')])],
}

PERIL = 14311
MISFORTUNE = 12880
FLOWERY_WORD = 25880
COMMOTION = 25856
BLOODTHIRSTY_MADNESS = 12740


def _spell(spell_id):
    return next(spell for spells in get_damage_spells_for_version('dofus2').values()
                for spell in spells if spell.spell_id == spell_id)


def _last_rank(ranges):
    return '%s-%s' % (ranges[-1].min_dam, ranges[-1].max_dam)


def _row(spell, index):
    effects = spell.effects
    kind = (HEAL if effects.heals and effects.heals[index]
            else STEAL if effects.steals and effects.steals[index] else HIT)
    return kind, _last_rank(effects.non_crit_ranges[index])


def _lines(spell):
    return [(group[0], [_row(spell, index) for index in group[1]]) for group in spell.aggregates]


class ADofus2CardDrawsTheHealOrStealThatSharesTheNumbersOfItsHitTests(SimpleTestCase):

    def test_each_kind_has_its_line(self):
        for spell_id, lines in LINES.items():
            with self.subTest(spell=spell_id):
                self.assertEqual(lines, _lines(_spell(spell_id)))

    def test_peril_hits_again_when_its_target_is_healed(self):
        spell = _spell(PERIL)
        self.assertEqual([('', [(STEAL, '43-47')]), ('', [(HIT, '43-47')])], _lines(spell))
        self.assertEqual({1: 'healed'}, spell.conditional)

    def test_misfortune_hits_at_turn_end_without_a_critical_hit(self):
        spell = _spell(MISFORTUNE)
        self.assertEqual([('', [(STEAL, '41-45')]), ('', [(HIT, '41-45')])], _lines(spell))
        self.assertEqual({1: 'no_critical_hit'}, spell.conditional)

    def test_flowery_word_heals_at_turn_end(self):
        self.assertEqual({1: 'turn_end'}, _spell(FLOWERY_WORD).delayed)

    def test_commotion_on_a_wisp_heals_and_hits_around_it(self):
        spell = _spell(COMMOTION)
        waits = {3: 'allies_around_a_wisp', 4: 'around_a_wisp'}
        self.assertEqual(waits, spell.conditional)
        self.assertEqual([(HEAL, '25-28'), (HIT, '25-28')], [_row(spell, index) for index in waits])
        self.assertEqual(['30-33', '30-33'], [_last_rank(spell.effects.crit_ranges[index]) for index in waits])
        web = _create_spell_web_digest(spell, 'dofus2')
        self.assertIn('allies around it', web['conditional']['3'])
        self.assertIn('enemies around it', web['conditional']['4'])

    def test_bloodthirsty_madness_leaves_out_the_steal_of_the_swords(self):
        spell = _spell(BLOODTHIRSTY_MADNESS)
        self.assertEqual(['24-28'] * 4, [_last_rank(row) for row in spell.effects.non_crit_ranges])
        self.assertEqual(['29-34'] * 4, [_last_rank(row) for row in spell.effects.crit_ranges])
