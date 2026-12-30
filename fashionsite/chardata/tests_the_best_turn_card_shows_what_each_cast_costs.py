# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The best turn card prints what each cast costs, the costs add up to the AP it says were spent, and a cast that gives AP says what it costs too."""
import re
from types import SimpleNamespace
from unittest import mock

from django.template import Context, Template
from django.template.loader import get_template
from django.test import SimpleTestCase
from django.utils import translation

from chardata import spells_view
from chardata.spell_combo import WeaponCastable, castable_spells
from chardata.tests_the_setup_stylesheet_support import declared, stylesheet
from fashionistapulp.dofus_constants import NEUTRAL, STAT_KEY_TO_NAME, BaseDamage
from fashionistapulp.structure import get_current_game_version, set_current_game_version

VERSIONS = ('dofus3', 'beta', 'dofus2', 'touch', 'touchbeta', 'retro')
CLASSES = ('Iop', 'Cra', 'Xelor', 'Pandawa', 'Masqueraider')
SINCE_DOFUS_2 = ('Masqueraider',)
LANGUAGES = {'en': 'AP', 'fr': 'PA', 'es': 'PA', 'pt': 'PA', 'de': 'AP'}
AP = 12
STATS = dict.fromkeys(STAT_KEY_TO_NAME, 0) | {'ap': AP, 'mp': 6, 'range': 6, 'str': 400, 'int': 300, 'cha': 300, 'agi': 300, 'pow': 100, 'dam': 20,
         'ch': 20, 'hp': 3500, 'vit': 2500}


def _weapon():
    return WeaponCastable(SimpleNamespace(
        name='Invented sword', localized_name='Invented sword', type='sword', ap=3, uses_per_turn=1, crit_chance=0,
        element_maged=None, non_crit_hits={NEUTRAL: [BaseDamage(400, 420, 'earth')]}, crit_hits={}))


def _combo(version, char_class, weapon=None):
    char = SimpleNamespace(char_class=char_class, level=200)
    solution = mock.Mock(item_list=[])
    solution.get_stats_total.return_value = dict(STATS)
    with mock.patch('chardata.temporix_mode.solution_uses_temporix', return_value=False), \
            mock.patch.object(spells_view, 'worn_spell_modifiers', return_value={}), \
            mock.patch.object(spells_view, 'given_spells', return_value=()), \
            mock.patch.object(spells_view, 'turn_reach', return_value=spells_view.MIXED), \
            mock.patch.object(spells_view, 'turn_distance', return_value=spells_view.MIN_DISTANCE), \
            mock.patch.object(spells_view, '_item_effects_note', return_value=''), \
            mock.patch.object(spells_view, '_weapon_castable', return_value=weapon):
        return spells_view._best_combo(char, solution, version, note_without_buffs=False)


def _card(combo):
    source = get_template('chardata/solution.html').template.source
    card = re.search(r'<p class="fm-sol-turn-sub">.*?</ol>', source, re.S).group(0)
    return Template('{% load i18n %}' + card).render(Context({
        'best_turn_casts': combo['casts'], 'best_turn_ap_used': combo['ap_used'],
        'best_turn_ap_available': combo['ap_available'], 'best_turn_ap_given_back': combo['ap_given_back']}))


def _printed_costs(html, css_class, unit):
    return [int(cost) for cost in re.findall(r'<span class="%s">(\d+) %s</span>' % (css_class, unit), html)]


class OnEachVersion(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, get_current_game_version())


class TheCardPrintsWhatEachCastCostsTests(OnEachVersion):

    def test_the_costs_printed_add_up_to_the_ap_spent_and_fit_the_ap_of_the_turn(self):
        gave = 0
        for version in VERSIONS:
            set_current_game_version(version)
            for char_class in CLASSES:
                if version == 'retro' and char_class in SINCE_DOFUS_2:
                    continue
                combo = _combo(version, char_class, _weapon())
                with self.subTest(version=version, char_class=char_class), translation.override('fr'):
                    html = _card(combo)
                    costs = _printed_costs(html, 'fm-sol-cast-ap fm-num', 'PA')
                    self.assertTrue(costs)
                    self.assertEqual(len(combo['casts']), len(costs))
                    spent = int(re.search(r'(\d+) PA', html).group(1))
                    self.assertEqual(spent, sum(costs))
                    self.assertLessEqual(spent, AP + combo['ap_given_back'])
                    gave += combo['ap_given_back'] > 0
        self.assertGreater(gave, 0)

    def test_a_weapon_hit_prints_its_cost_too(self):
        set_current_game_version('dofus3')
        weapon = _weapon()
        combo = _combo('dofus3', 'Cra', weapon)
        with translation.override('en'):
            costs = _printed_costs(_card(combo), 'fm-sol-cast-ap fm-num', 'AP')
        hits = [cost for cast, cost in zip(combo['casts'], costs) if cast['name'] == weapon.weapon.localized_name]
        self.assertEqual([3], hits)

    def test_the_costs_and_the_damage_each_keep_one_column(self):
        sheet = stylesheet('modern-solution.css')
        self.assertEqual('subgrid', declared(sheet, 'html.fm-modern .fm-sol-cast', 'grid-template-columns')[0])
        self.assertEqual('nowrap', declared(sheet, 'html.fm-modern .fm-sol-cast-ap', 'white-space')[0])


class ACastThatGivesApSaysWhatItCostsTests(OnEachVersion):

    def _iop(self, version):
        set_current_game_version(version)
        return next(castable for castable in castable_spells('Iop', 200, version)
                    if castable.name in ('Precipitation', 'Pr\u00e9cipitation'))

    def test_the_note_says_the_cost_then_the_gain_in_every_language(self):
        for version, gain in (('dofus3', 5), ('beta', 5), ('dofus2', 5), ('touch', 6), ('touchbeta', 6)):
            castable = self._iop(version)
            for language, unit in LANGUAGES.items():
                with self.subTest(version=version, language=language), translation.override(language):
                    note = spells_view._with_ap_back_note('', castable, gain, castable.cost).split(';')[0]
                    self.assertRegex(note, r'\b2 %s\b.*\b%d\b' % (unit, gain))

    def test_the_note_says_the_cost_the_cast_paid(self):
        castable = self._iop('dofus3')
        with translation.override('fr'):
            self.assertIn('co\u00fbte 1 PA et en donne 5 au lanceur',
                          spells_view._with_ap_back_note('', castable, 5, 1))

    def test_the_turn_gives_the_note_the_cost_it_prints(self):
        for version in ('dofus3', 'beta', 'dofus2', 'touch', 'touchbeta'):
            set_current_game_version(version)
            with self.subTest(version=version), translation.override('en'):
                notes = [(cast['ap'], re.search(r'costs (\d+) AP', cast['note']))
                         for cast in _combo(version, 'Iop')['casts']]
                said = [(cost, int(found.group(1))) for cost, found in notes if found]
                self.assertTrue(said)
                for cost, noted in said:
                    self.assertEqual(cost, noted)


class TheSubtitleSaysWhereTheApCameFromTests(SimpleTestCase):

    def test_seventeen_ap_spent_names_the_twelve_at_the_start_and_the_five_given_back(self):
        combo = {'casts': [], 'ap_used': 17, 'ap_available': 12, 'ap_given_back': 5}
        with translation.override('fr'):
            self.assertIn('17 PA d\u00e9pens\u00e9s, avec 12 au d\u00e9part et 5 rendus par les sorts', _card(combo))
            self.assertIn('avec 12 au d\u00e9part et 1 rendu par les sorts', _card(dict(combo, ap_given_back=1)))
        with translation.override('en'):
            self.assertIn('17 AP spent, with 12 at the start and 5 given back by spells', _card(combo))


class TheDefensiveTurnPrintsWhatEachCastCostsTests(OnEachVersion):

    def test_the_costs_printed_add_up_to_the_ap_spent(self):
        seen = 0
        for version in VERSIONS:
            set_current_game_version(version)
            for char_class in ('Iop', 'Eniripsa', 'Feca', 'Xelor'):
                solution = mock.Mock(item_list=[])
                solution.get_stats_total.return_value = dict(STATS)
                with mock.patch('chardata.temporix_mode.solution_uses_temporix', return_value=False), \
                        mock.patch.object(spells_view, 'worn_spell_modifiers', return_value={}), \
                        mock.patch.object(spells_view, '_protections_note', return_value=''), \
                        mock.patch.object(spells_view, '_protections_by_turn', return_value=None):
                    turn = spells_view._best_defense(SimpleNamespace(char_class=char_class, level=200), solution, version)
                if not turn or not turn['casts']:
                    continue
                seen += 1
                with self.subTest(version=version, char_class=char_class), translation.override('fr'):
                    html = get_template('chardata/best_defense.html').template.render(Context({'best_defense': turn}))
                    note = re.search(r'best-combo-ap-note">(\d+) PA', html)
                    self.assertEqual(int(note.group(1)), sum(_printed_costs(html, 'best-combo-ap', 'PA')))
        self.assertGreater(seen, 5)
