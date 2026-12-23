# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The panel names the two stats it leaves out, % melee and % ranged damage."""

import json
import re

from django.test import TestCase
from django.utils.translation import gettext, override

LANGUES = ('en', 'fr', 'es', 'pt', 'de')

NOTE = re.compile(r'<span[^>]*best-combo-melee-note[^>]*>(.*?)</span>', re.S)
LIGNE_BUILD = re.compile(r'<tr[^>]*solution-best-turn-row[^>]*>(.*?)</tr>',
                         re.S)
NOTE_COMPARE = re.compile(r'<td[^>]*compare-best-turn-note[^>]*>(.*?)</td>',
                          re.S)
LIGNE_COMPARE = re.compile(r'<tr[^>]*compare-best-turn-row[^>]*>(.*?)</tr>',
                           re.S)
VALEUR_COMPARE = re.compile(
    r'<td[^>]*solution-stat-summary-value-cell[^>]*>(.*?)</td>', re.S)
TITRE = re.compile(r'title="([^"]*)"')

PHRASE = ('%(melee)s and %(ranged)s are not counted here: on most casts the '
          'caster chooses the range.')


def _texte(html):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html)).strip()


def _attendu(langue):
    with override(langue):
        return gettext(PHRASE) % {'melee': gettext('% Melee Damage'),
                                  'ranged': gettext('% Ranged Damage')}


class _AvecDesBuilds(TestCase):

    def setUp(self):
        from django.contrib.auth.models import User
        self.auteur = User.objects.create_user('auteur', 'a@x.test', 'pw')
        self.client.force_login(self.auteur)
        self.client.defaults['HTTP_USER_AGENT'] = 'Mozilla/5.0'

    def _pieces_avec_la_stat(self):
        from fashionistapulp.structure import (get_structure,
                                               set_current_game_version)
        set_current_game_version('dofus3')
        structure = get_structure('dofus3')
        ids = {structure.stat_dict_key[cle].id
               for cle in ('permedam', 'perrandam')
               if cle in structure.stat_dict_key}
        self.assertTrue(ids, 'both stats are missing from the catalogue')
        trouvees = []
        for type_name, items in structure.types[200].items():
            for item in items:
                if item.removed or not item.ankama_id:
                    continue
                if any(sid in ids and valeur
                       for sid, valeur in (item.stats or [])):
                    trouvees.append(
                        structure.get_item_name_in_language(item, 'en'))
        return trouvees

    def _build(self, noms):
        from chardata.models import Char
        self.client.post('/import/text/', {
            'text': '\n'.join(noms), 'confirm': '1',
            'char_class': 'Cra', 'level': '200'})
        char = Char.objects.order_by('-id').first()
        char.link_shared = True
        char.save()
        return char

    def _build_concerne(self):
        noms = self._pieces_avec_la_stat()
        self.assertTrue(noms, 'no piece carries these stats on Dofus 3')
        return self._build(noms[:2]), noms[:2]

    def _build_ordinaire(self):
        from fashionistapulp.structure import (get_structure,
                                               set_current_game_version)
        set_current_game_version('dofus3')
        structure = get_structure('dofus3')
        ids = {structure.stat_dict_key[cle].id
               for cle in ('permedam', 'perrandam')
               if cle in structure.stat_dict_key}
        for item in structure.types[200]['Hat']:
            if item.removed or not item.ankama_id:
                continue
            if not any(sid in ids and valeur
                       for sid, valeur in (item.stats or [])):
                return self._build(
                    [structure.get_item_name_in_language(item, 'en')])
        self.fail('no hat without these stats')

    def _stats(self, char):
        from chardata.solution import get_solution
        from fashionistapulp.structure import set_current_game_version
        set_current_game_version(char.game_version)
        return dict(get_solution(char).get_stats_total())


class TheStatsAreReallyLeftOutTests(_AvecDesBuilds):

    def test_the_formula_applies_neither_of_them(self):
        import copy

        from fashionistapulp.dofus_constants import (BaseDamage,
                                                     calculate_damage)
        socle = {'agi': 0, 'str': 0, 'int': 0, 'cha': 0, 'pow': 0, 'dam': 0,
                 'cridam': 0, 'heals': 0, 'perspedam': 0, 'perweadam': 0,
                 'permedam': 0, 'perrandam': 0, 'earthdam': 0, 'firedam': 0,
                 'waterdam': 0, 'airdam': 0, 'neutdam': 0}
        ligne = BaseDamage(min_dam=100, max_dam=100, element='fire',
                           steals=False, heals=False)
        nu = calculate_damage([copy.copy(ligne)], dict(socle), False, True)
        for cle in ('permedam', 'perrandam'):
            with self.subTest(stat=cle):
                stats = dict(socle, **{cle: 50})
                avec = calculate_damage([copy.copy(ligne)], stats, False, True)
                self.assertEqual(int(nu[0].max_dam), int(avec[0].max_dam),
                                 '%s change le resultat' % cle)
        # The spell damage stat, by contrast, is applied
        avec_sort = calculate_damage([copy.copy(ligne)],
                                     dict(socle, perspedam=50), False, True)
        self.assertGreater(int(avec_sort[0].max_dam), int(nu[0].max_dam))

    def test_most_spells_leave_the_range_to_the_caster(self):
        from chardata.spell_buffs import (_decide_spell_level,
                                          get_damage_spells_for_version)
        from chardata.spell_reference import reference_by_spell_id
        from chardata.version_compat import filter_classes_for_version
        from fashionistapulp.dofus_constants import CHARACTER_CLASSES
        from fashionistapulp.structure import set_current_game_version

        set_current_game_version('dofus3')
        par_classe = get_damage_spells_for_version('dofus3')
        au_choix = 0
        total = 0
        for classe in filter_classes_for_version(CHARACTER_CLASSES, 'dofus3'):
            reference = reference_by_spell_id('dofus3', classe)
            for spell in par_classe.get(classe, []):
                if not spell.get_effects_digest().non_crit_dams:
                    continue
                entree = reference.get(getattr(spell, 'spell_id', None))
                portees = (entree or {}).get('range')
                if not portees:
                    continue
                total += 1
                rang = min(_decide_spell_level(spell.level_req, 200),
                           len(portees) - 1)
                fenetre = portees[rang]
                if (isinstance(fenetre, (list, tuple)) and len(fenetre) == 2
                        and fenetre[0] <= 1 < fenetre[1] + 1
                        and fenetre[1] > 1):
                    au_choix += 1
        self.assertGreater(total, 300, 'too few spells with a range')
        part = 100.0 * au_choix / total
        self.assertGreater(part, 70.0,
                           'only %.1f %% of spells leave the range up to '
                           'the caster' % part)


class TheNoteAppearsOnlyWhenItAppliesTests(_AvecDesBuilds):

    def test_a_build_carrying_the_stat_is_told(self):
        char, noms = self._build_concerne()
        stats = self._stats(char)
        self.assertTrue(stats.get('permedam') or stats.get('perrandam'),
                        'the reference build does not carry the stat: %s' % noms)
        page = self.client.get('/spells/%d/' % char.id,
                               follow=True).content.decode('utf-8')
        trouve = NOTE.search(page)
        self.assertIsNotNone(trouve, 'the panel says nothing')
        self.assertEqual(_attendu('en'), _texte(trouve.group(1)))

    def test_a_build_without_it_is_not_bothered(self):
        char = self._build_ordinaire()
        stats = self._stats(char)
        self.assertFalse(stats.get('permedam') or stats.get('perrandam'))
        page = self.client.get('/spells/%d/' % char.id,
                               follow=True).content.decode('utf-8')
        trouve = NOTE.search(page)
        self.assertEqual('', _texte(trouve.group(1)) if trouve else '')

    def test_the_ajax_answer_carries_it(self):
        char, _noms = self._build_concerne()
        reponse = self.client.post('/best_combo/%d/' % char.id, {
            'buff_state': json.dumps({}), 'spell_levels': json.dumps({}),
            'pushback': 'false'})
        self.assertEqual(200, reponse.status_code)
        combo = json.loads(reponse.content.decode('utf-8'))['best_combo']
        self.assertEqual(_attendu('en'), combo['melee_note'])


class ItNamesTheStatsTheSummaryShowsTests(_AvecDesBuilds):

    def test_it_uses_the_labels_of_the_stat_lines(self):
        char, _noms = self._build_concerne()
        page = self.client.get('/spells/%d/' % char.id,
                               follow=True).content.decode('utf-8')
        texte = _texte(NOTE.search(page).group(1))
        self.assertIn(gettext('% Melee Damage'), texte)
        self.assertIn(gettext('% Ranged Damage'), texte)

    def test_the_five_languages_answer(self):
        char, _noms = self._build_concerne()
        vus = {}
        for langue in LANGUES:
            with self.subTest(langue=langue):
                page = self.client.get(
                    '/spells/%d/' % char.id, HTTP_ACCEPT_LANGUAGE=langue,
                    follow=True).content.decode('utf-8')
                trouve = NOTE.search(page)
                self.assertIsNotNone(trouve)
                self.assertEqual(_attendu(langue), _texte(trouve.group(1)))
                vus[langue] = _attendu(langue)
        for langue, phrase in vus.items():
            if langue != 'en':
                self.assertNotEqual(vus['en'], phrase, langue)


class TheThreePagesSayTheSameTests(_AvecDesBuilds):

    def test_the_build_page_and_the_comparison_repeat_it(self):
        char, _noms = self._build_concerne()
        autre = self._build_ordinaire()
        attendu = _attendu('en')

        build = self.client.get('/solution/%d/' % char.id,
                                follow=True).content.decode('utf-8')
        ligne = LIGNE_BUILD.search(build)
        self.assertIsNotNone(ligne)
        titre = TITRE.search(ligne.group(1))
        self.assertIsNotNone(titre)
        self.assertIn(attendu, titre.group(1))

        compare = self.client.get(
            '/compare_sets/%d/%d/' % (char.id, autre.id),
            follow=True).content.decode('utf-8')
        note = NOTE_COMPARE.search(compare)
        self.assertIsNotNone(note)
        self.assertIn(attendu, _texte(note.group(1)))

    def test_the_comparison_says_it_when_only_the_second_set_carries_it(self):
        char, _noms = self._build_concerne()
        autre = self._build_ordinaire()
        compare = self.client.get(
            '/compare_sets/%d/%d/' % (autre.id, char.id),
            follow=True).content.decode('utf-8')
        ligne = LIGNE_COMPARE.search(compare)
        self.assertIsNotNone(ligne)
        valeurs = [_texte(cellule)
                   for cellule in VALEUR_COMPARE.findall(ligne.group(1))]
        self.assertTrue(valeurs and '-' not in valeurs,
                        'a set has no best turn: %s' % valeurs)
        note = NOTE_COMPARE.search(compare)
        self.assertIsNotNone(note)
        self.assertIn(_attendu('en'), _texte(note.group(1)))
