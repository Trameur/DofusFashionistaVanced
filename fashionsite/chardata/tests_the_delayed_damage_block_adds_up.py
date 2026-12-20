# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The delayed damage block rounds the running total once, so its lines add up."""

from django.test import SimpleTestCase

# Agility values whose two-line panel showed a total that was not the sum of its lines
_AGILITES_TEMOINS = (184, 212, 216, 228, 240, 256)
_PA_TEMOINS = 12

_VERSION = 'dofus2'
_CLASSE = 'Sram'


class _Char(object):
    char_class = _CLASSE
    level = 200


class _Solution(object):

    def __init__(self, stats):
        self._stats = stats
        self.items = {}

    def get_stats_total(self):
        return self._stats


def _stats(agilite, ap=12):
    from fashionistapulp.structure import get_structure
    stats = dict((cle, 0) for cle in get_structure(_VERSION).stat_dict_key)
    stats.update({'ap': ap, 'str': 60, 'int': 60, 'cha': 60, 'pow': 30,
                  'earthdam': 40, 'firedam': 40, 'waterdam': 40,
                  'airdam': 40, 'neutdam': 40, 'perspedam': 30, 'ch': 20,
                  'agi': agilite})
    return stats


def _panneau(agilite, ap=12):
    from chardata.spells_view import _best_combo
    from fashionistapulp.structure import set_current_game_version
    set_current_game_version(_VERSION)
    return _best_combo(_Char(), _Solution(_stats(agilite, ap)), _VERSION)


class TheDelayedRowsAddUpToTheirTotalTests(SimpleTestCase):

    def test_the_witnesses_still_show_two_rows(self):
        maigres = []
        for agilite in _AGILITES_TEMOINS:
            panneau = _panneau(agilite, _PA_TEMOINS)
            self.assertIsNotNone(panneau, agilite)
            lignes = panneau.get('later') or []
            if len(lignes) < 2:
                maigres.append((agilite, len(lignes)))
        self.assertFalse(
            maigres,
            'these witnesses no longer reach two delayed rows, so the check '
            'below proves nothing: %s' % maigres)

    def test_the_rows_add_up_to_the_total(self):
        faux = []
        for agilite in _AGILITES_TEMOINS:
            panneau = _panneau(agilite, _PA_TEMOINS)
            lignes = panneau.get('later') or []
            somme = sum(ligne['damage'] for ligne in lignes)
            if somme != panneau.get('later_total'):
                faux.append((agilite, [l['damage'] for l in lignes], somme,
                             panneau.get('later_total')))
        self.assertFalse(
            faux,
            'the delayed rows do not add up to the total printed above them, '
            'which a reader checking the addition sees: %s' % faux)

    def test_the_total_keeps_the_accurate_value(self):
        panneau = _panneau(184, _PA_TEMOINS)
        self.assertEqual(410, panneau['later_total'])
        self.assertEqual([172, 238],
                         [ligne['damage'] for ligne in panneau['later']])

    def test_a_single_row_still_says_the_whole_total(self):
        vus = 0
        for agilite in (200, 300, 400):
            panneau = _panneau(agilite, 10)
            if panneau is None:
                continue
            lignes = panneau.get('later') or []
            if len(lignes) != 1:
                continue
            vus += 1
            self.assertEqual(lignes[0]['damage'], panneau['later_total'],
                             agilite)
        self.assertGreater(vus, 0, 'no single-row panel reached')
