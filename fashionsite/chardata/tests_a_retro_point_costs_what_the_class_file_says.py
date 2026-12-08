# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Retro characteristic costs the points classes_fr.json gives, class by class."""

import json
import os

from django.test import SimpleTestCase

from fashionistapulp import dofus_constants

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

CLASS_IDS = {1: 'Feca', 2: 'Osamodas', 3: 'Enutrof', 4: 'Sram', 5: 'Xelor', 6: 'Ecaflip',
             7: 'Eniripsa', 8: 'Iop', 9: 'Cra', 10: 'Sadida', 11: 'Sacrier', 12: 'Pandawa'}
BOOST_KEYS = {'str': 'b10', 'vit': 'b11', 'wis': 'b12', 'cha': 'b13', 'agi': 'b14', 'int': 'b15'}


def _tiers_of_table(bounds):
    """[(tier, first point of the tier)], tier 0 being 2 for 1 and tier n being n for 1."""
    tiers, start = [], 0
    for tier, bound in enumerate(bounds):
        if bound == '-':
            continue
        tiers.append((tier, start))
        if bound is None:
            break
        start = bound
    return sorted(tiers)


def _tiers_of_game(rows):
    tiers = []
    for row in rows:
        if len(row) == 3:
            gain, cost, start = row
            tiers.append((0 if (gain, cost) == (2, 1) else -1, start))
        else:
            cost, start = row
            tiers.append((cost, start))
    return sorted(tiers)


def _table(name, stat):
    if stat == 'vit':
        return (dofus_constants._RETRO_VIT_SACRIER if name == 'Sacrier'
                else dofus_constants._RETRO_VIT)
    if stat == 'wis':
        return dofus_constants._RETRO_WIS
    return dofus_constants._RETRO_ELEMENTS[name][stat]


class ARetroPointCostsWhatTheClassFileSaysTests(SimpleTestCase):

    def _check(self, version):
        path = os.path.join(REPO_ROOT, 'itemscraper', '%s_raw' % version, 'classes_fr.json')
        if not os.path.exists(path):
            self.skipTest('no %s class file' % version)
        with open(path, encoding='utf-8') as fh:
            classes = json.load(fh)['G']
        self.assertEqual(set(CLASS_IDS), {int(k) for k in classes})
        for class_id, name in CLASS_IDS.items():
            for stat, key in BOOST_KEYS.items():
                with self.subTest(version=version, cls=name, stat=stat):
                    self.assertEqual(_tiers_of_game(classes[str(class_id)][key]),
                                     _tiers_of_table(_table(name, stat)))

    def test_retro(self):
        self._check('retro')

    def test_retro_beta(self):
        self._check('retrobeta')

    def test_enutrof_intelligence_costs_five_from_150(self):
        self.assertIn((5, 150), _tiers_of_table(_table('Enutrof', 'int')))
