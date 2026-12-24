"""A loss at the start of the fight, on a stat another effect reads at that moment: the order is
not known, so the lower figure is kept and the result page says so."""

import sys
import types
from pathlib import Path

from django.test import SimpleTestCase

from chardata import wakfu_solution_page
from fashionistapulp import wakfu_sublimations

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'itemscraper'))

import generate_wakfu_special_items as generator  # noqa: E402

try:
    from fashionistapulp import wakfu_special_items as live
except ImportError:
    live = None

MEMORY, FEATHERWEIGHT, XELOR = 756, 7088, 5


def entry(*lines, conditions=(), conversions=(), losses=()):
    return {'lines': list(lines), 'conditions': list(conditions), 'placed': (),
            'conversions': list(conversions), 'losses': tuple(losses)}


class TheGeneratorKeepsTheLowerFigureTests(SimpleTestCase):
    LOSS = ('A', 'mp', -2, 0, ())

    def lowered(self, *others):
        loss = entry(('A', 'wp', 6, 0, ()), self.LOSS, losses=(1,))
        generator.keep_the_lower_figure([loss] + list(others))
        self.assertNotIn('losses', loss)
        self.assertEqual(loss['lowered'], loss['placed'])
        return loss['lowered']

    def test_a_least_value_asked_of_the_stat(self):
        self.assertEqual((1,), self.lowered(entry(conditions=[('GetCharac', 'mp', '>=', 5)])))

    def test_a_stat_nothing_reads(self):
        self.assertEqual((), self.lowered(entry(conditions=[('GetCharac', 'ap', '>=', 5)])))

    def test_a_most_value_asked_may_give_more(self):
        self.assertEqual((), self.lowered(entry(conditions=[
            ('GetCharac', 'mp', '>=', 5), ('GetCharac', 'mp', '<=', 3)])))

    def test_a_conversion_of_the_stat(self):
        self.assertEqual((), self.lowered(
            entry(conditions=[('GetCharac', 'mp', '>=', 5)]),
            entry(conversions=[('mp', 'range', 1, 0, 1, ())])))


class TheGameTests(SimpleTestCase):
    def setUp(self):
        if live is None or not hasattr(live, 'GAUGES'):
            self.skipTest('generated Wakfu block is absent')
        self.scroll = min(ident for ident, one in live.SUBLIMATIONS.items()
                          if one[0] == FEATHERWEIGHT)

    def test_memory_is_the_only_one(self):
        self.assertEqual(
            {'Memory'}, {one['name'] for block in (live.STATES, live.PASSIVES)
                         for one in block.values() if one['lowered']})

    def test_featherweight_reads_the_mp_memory_leaves(self):
        def given(mp, *passives):
            choices = [(wakfu_sublimations.SUBLIMATION, self.scroll)] + [
                (wakfu_sublimations.PASSIVE, one) for one in passives]
            _lines, reports = wakfu_sublimations.fight_lines(choices, {'mp': mp}, 245, XELOR)
            return reports[FEATHERWEIGHT].lines.get('final_dmg_in_percent', 0)

        self.assertEqual(given(4), given(6, MEMORY))
        self.assertEqual(given(6), given(8, MEMORY))
        self.assertGreater(given(6), given(6, MEMORY))

    def names(self, states, passives):
        page = types.SimpleNamespace(
            block=live, state_reports={('state', one): () for one in states},
            solution=types.SimpleNamespace(passives=passives),
            source=types.SimpleNamespace(state_name=lambda ident: live.STATES[ident]['name']),
            spell=lambda ident: {'name': live.PASSIVES[ident]['name']})
        return wakfu_solution_page._Page.lowered(page)

    def test_the_page_names_the_two_only_together(self):
        self.assertEqual(['Featherweight', 'Memory'], self.names([FEATHERWEIGHT], [MEMORY]))
        self.assertEqual([], self.names([FEATHERWEIGHT], []))
        self.assertEqual([], self.names([], [MEMORY]))
