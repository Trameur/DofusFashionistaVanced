# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""What the summons of the class spells land is read from the client's monsters and spells, and a change nobody reads stops it."""
import contextlib
import copy
import importlib
import io
import json
import os
import tempfile
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from chardata.summon_damage import summon_table
from chardata.tests import itemscraper_module

VERSIONS = ('dofus3', 'beta')
ROOT = Path(__file__).resolve().parents[2]
RULE = ('The summons gains +1% of its characteristics per level. For example, 100 becomes 300.\n'
        'This only affects the following characteristics:\n• Health points\n• Strength\n• Intelligence\n'
        '• Chance\n• Agility\n• Wisdom\n\nSummons can also inherit characteristics.')
TEXTS = {1: 'Claw', 2: 'Beast', 3: 'Bite', 4: 'Roar', 5: 'Child', 20: RULE,
         30: 'Summons #1', 31: '#1{{~1~2 to }}#2 Neutral damage', 32: 'Kills the target',
         33: '#1{{~1~2 to }}#2 Power', 34: '#1', 35: '#3 state', 36: '#1% final damage',
         37: "Neutral damage: #1{{~1~2 to }}#2% of the caster's HP", 38: '#1{{~1~2 to }}#2 Dodge',
         39: 'Pushes back #1 cell{{~ps}}{{~zs}}'}
EFFECTS = {181: 30, 100: 31, 141: 32, 138: 33, 1160: 34, 950: 35, 1171: 36, 89: 37, 752: 38, 5: 39}
HITS = (100, 89)
CLASS_SPELL, MONSTER, BITE, ROAR, CHILD = 10, 20, 30, 40, 50


def _row(effect_id, low=0, high=0, mask='a,A', trigger='I', value=0, **more):
    return dict({'effectId': effect_id, 'diceNum': low, 'diceSide': high, 'value': value, 'targetMask': mask,
                 'triggers': trigger, 'duration': 0, 'delay': 0, 'random': 0, 'm_flags': 0,
                 'zoneDescr': {'shape': ord('P'), 'param1': 1, 'param2': 0}}, **more)


def _level(level_id, spell_id, effects, grade=1, ap=2, per_turn=0, per_target=1, cooldown=0, stack=-1, at=1, states=''):
    return {'id': level_id, 'spellId': spell_id, 'grade': grade, 'apCost': ap, 'maxCastPerTurn': per_turn,
            'maxCastPerTarget': per_target, 'minCastInterval': cooldown, 'maxStack': stack, 'minPlayerLevel': at,
            'statesCriterion': states, 'criticalHitProbability': 0, 'effects': {'Array': effects},
            'criticalEffect': {'Array': []}}


class TheGeneratorTests(SimpleTestCase):

    def setUp(self):
        self.module = itemscraper_module('store_summon_damage')
        grades = itemscraper_module('store_monster_grades')
        fields = dict(grades.COMMON_FIELDS, **grades.SCHEMAS['3.7'])
        grade = {key: 0 for key in fields.values() if '.' not in key}
        bonus = {fields[name]: 0 for name in self.module.DAMAGE_STATS}
        grade.update(grade=1, level=180, actionPoints=6, strength=300, startingSpellId=0,
                     bonusCharacteristics=dict(bonus, lifePoints=0))
        self.tables = {
            'monsters': [{'id': MONSTER, 'nameId': 2, 'grades': {'Array': [grade]}, 'spells': {'Array': [BITE, ROAR]},
                          'spellGrades': {'Array': ['1,180', '1,180']}}],
            'spells': [{'id': spell_id, 'nameId': name, 'spellLevels': {'Array': [spell_id]}}
                       for spell_id, name in ((CLASS_SPELL, 1), (BITE, 3), (ROAR, 4), (CHILD, 5))],
            'spell_levels': [_level(CLASS_SPELL, CLASS_SPELL, [_row(181, MONSTER, 1)], ap=3),
                             _level(BITE, BITE, [_row(100, 20, 24, 'A')]),
                             _level(ROAR, ROAR, [_row(752, 10)]),
                             _level(CHILD, CHILD, [])],
            'effects': [{'id': effect_id, 'descriptionId': text, 'category': 2 if effect_id in HITS else 0,
                         'elementId': 0 if effect_id in HITS else -1} for effect_id, text in EFFECTS.items()],
            'breeds': [{'id': 1, 'breedSpellsId': {'Array': [CLASS_SPELL]}}],
            'spell_variants': [],
        }
        self.texts = dict(TEXTS)

    def _grade(self):
        return self.tables['monsters'][0]['grades']['Array'][0]

    def _set(self, spell_id, effects, **more):
        self.tables['spell_levels'] = [
            _level(spell_id, spell_id, effects, **more) if level['id'] == spell_id else level
            for level in self.tables['spell_levels']]

    def _build(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, rows in self.tables.items():
                (Path(folder) / ('%s.json' % name)).write_text(json.dumps(rows), encoding='utf-8')
            for language in ('en', 'fr', 'es', 'pt', 'de'):
                (Path(folder) / ('%s.json' % language)).write_text(
                    json.dumps({'entries': {str(key): text for key, text in self.texts.items()}}), encoding='utf-8')
            return self.module.build(folder, 'dofus3', '1.2.3')

    def _summon(self):
        return self._build()['spells'][str(CLASS_SPELL)]['ranks'][0]['summon']

    def _bites(self):
        return [cast['rows'] for cast in self._summon()['casts'] if cast['spell'] == BITE][0]

    def test_a_summon_is_written_with_its_ap_characteristics_and_cast_limits(self):
        self._grade()['bonusCharacteristics']['agility'] = 50
        self._set(BITE, [_row(100, 20, 24, 'A')], per_turn=2, per_target=1, cooldown=3)
        table = self._build()
        self.assertEqual(1, table['percent_per_level'])
        self.assertEqual({'name': 'Claw', 'ranks': [{'level': 1, 'ap': 3, 'summon': {
            'monster': MONSTER, 'monster_name': 'Beast', 'ap': 6, 'stats': {'strength': 300},
            'summoner_shares': {'agility': 50},
            'casts': [{'spell': BITE, 'ap': 2, 'per_turn': 2, 'per_target': 1, 'cooldown': 3,
                       'rows': [{'element': 0, 'min': 20, 'max': 24}]}]}}]}, table['spells'][str(CLASS_SPELL)])

    def test_a_row_the_client_only_shows_is_no_hit(self):
        self._set(BITE, [_row(100, 20, 24, 'A'), _row(100, 90, 95, 'A', m_flags=16)])
        self.assertEqual([{'element': 0, 'min': 20, 'max': 24}], self._bites())

    def test_a_row_that_asks_a_state_the_target_lacks_is_no_hit(self):
        self._set(BITE, [_row(100, 20, 24, 'A,e7'), _row(100, 90, 95, 'A,E7')])
        self.assertEqual([{'element': 0, 'min': 20, 'max': 24}], self._bites())

    def test_a_hit_the_attack_runs_through_another_spell_is_counted(self):
        self._set(BITE, [_row(1160, CHILD, 1, 'A')])
        self._set(CHILD, [_row(100, 5, 6, 'A')])
        self.assertEqual([{'element': 0, 'min': 5, 'max': 6}], self._bites())

    def test_a_poison_counts_once_with_the_cast_that_leaves_it(self):
        self._set(BITE, [_row(100, 5, 6, 'A', 'TB')])
        self.assertEqual([{'element': 0, 'min': 5, 'max': 6}], self._bites())

    def test_an_attack_that_kills_the_summon_brings_the_hit_of_its_death(self):
        self._grade()['startingSpellId'] = CHILD
        self._set(CHILD, [_row(1160, ROAR, 1, 'C', 'X')])
        self._set(ROAR, [_row(100, 40, 44, 'A', zoneDescr={'shape': ord('C'), 'param1': 2, 'param2': 0})])
        self.tables['monsters'][0]['spells']['Array'] = [BITE]
        self._set(BITE, [_row(141, mask='C')])
        cast, = self._summon()['casts']
        self.assertTrue(cast['dies'])
        self.assertEqual([{'element': 0, 'min': 40, 'max': 44}], cast['rows'])

    def test_an_attack_that_waits_for_a_state_the_summon_lacks_is_not_cast(self):
        self._set(ROAR, [_row(100, 90, 95, 'A')], states='HS=7')
        self.assertEqual([BITE], [cast['spell'] for cast in self._summon()['casts']])

    def test_what_the_files_do_not_settle_is_written_unknown_with_its_reason(self):
        def reads_a_life():
            self._set(BITE, [_row(89, 25, 0, 'A')])

        def needs_a_state():
            self._set(BITE, [_row(100, 20, 24, 'A')], states='HS=7')

        def has_no_turn():
            needs_a_state()
            self._grade()['actionPoints'] = 0

        def only_pushes():
            self._set(BITE, [_row(5, 2, 0, 'A')])

        def no_such_grade():
            monster = self.tables['monsters'][0]
            monster['grades']['Array'] = [dict(self._grade(), grade=2), dict(self._grade(), grade=3)]
            monster['spellGrades']['Array'] = ['1,1;1,1', '1,1;1,1']

        tables = copy.deepcopy(self.tables)
        for change in (reads_a_life, needs_a_state, has_no_turn, only_pushes, no_such_grade):
            with self.subTest(reason=change.__name__):
                self.tables = copy.deepcopy(tables)
                change()
                summon = self._summon()
                summon.pop('highest', None)
                self.assertEqual({'monster': MONSTER, 'monster_name': 'Beast', 'unknown': change.__name__}, summon)

    def _highest(self):
        summon = self._summon()
        self.assertIn('unknown', summon)
        return summon.get('highest')

    def test_a_summon_that_waits_for_a_state_is_bounded_by_its_attacks_with_the_state_given(self):
        self._set(BITE, [_row(100, 20, 24, 'A')], states='HS=7', per_turn=2)
        highest = self._highest()
        self.assertEqual((6, {'strength': 300}), (highest['ap'], highest['stats']))
        self.assertEqual([{'spell': BITE, 'ap': 2, 'per_turn': 2, 'per_target': 1, 'cooldown': 0,
                           'rows': [{'element': 0, 'min': 20, 'max': 24}]}], highest['casts'])

    def test_rows_that_ask_for_different_states_are_bounded_by_the_hardest_one(self):
        self._set(BITE, [_row(100, 20, 24, 'A,E7'), _row(100, 30, 34, 'A,E8')])
        self.assertEqual([[{'element': 0, 'min': 30, 'max': 34}]],
                         [cast['rows'] for cast in self._highest()['casts']])

    def test_a_summon_with_no_turn_is_bounded_by_the_hits_of_its_starting_spell(self):
        self._grade().update(actionPoints=0, startingSpellId=CHILD)
        self._set(CHILD, [_row(100, 40, 44, 'A', 'X')])
        self._set(BITE, [_row(100, 20, 24, 'A')], states='HS=7')
        self.assertEqual([[{'element': 0, 'min': 40, 'max': 44}]],
                         [cast['rows'] for cast in self._highest()['casts']])

    def test_a_life_or_an_unread_raise_leaves_a_summon_with_no_bound(self):
        for row in (_row(89, 25, 0, 'A'), _row(138, 50, mask='C')):
            with self.subTest(effect=row['effectId']):
                self._set(BITE, [_row(100, 20, 24, 'A'), row], states='HS=7')
                self.assertIsNone(self._highest())

    def test_a_summon_that_lands_nothing_is_left_out(self):
        self.tables['spell_levels'].append(_level(11, 11, [_row(181, 21, 1)]))
        self.tables['spells'].append({'id': 11, 'nameId': 1, 'spellLevels': {'Array': [11]}})
        self.tables['breeds'][0]['breedSpellsId']['Array'].append(11)
        self.tables['monsters'].append(dict(copy.deepcopy(self.tables['monsters'][0]), id=21,
                                            spells={'Array': [ROAR]}, spellGrades={'Array': ['1,180']}))
        self.assertEqual([str(CLASS_SPELL)], list(self._build()['spells']))

    def test_a_spell_that_changes_stops_the_generator_and_names_the_spell(self):
        def a_damage_effect_nobody_prices():
            self._set(BITE, [_row(100, 20, 24, 'A'), _row(1171, 30, mask='C')])
            return 'final damage'

        def a_starting_spell_that_raises_its_damage():
            self._grade()['startingSpellId'] = CHILD
            self._set(CHILD, [_row(138, 50, mask='C')])
            return 'starting spell'

        def a_hit_that_waits():
            self._set(BITE, [_row(100, 20, 24, 'A', delay=1)])
            return 'waits'

        def a_state_its_own_hits_ask_about():
            self._set(BITE, [_row(950, value=7, mask='A'), _row(100, 20, 24, 'A'), _row(100, 9, 9, 'A,E7')])
            return 'state'

        def a_spell_the_dump_lost():
            self._set(BITE, [_row(1160, 999, 1, 'A')])
            return '999'

        def a_free_attack_with_no_limit():
            self._set(BITE, [_row(100, 20, 24, 'A')], ap=0, per_target=0)
            return 'no limit'

        def a_monster_the_dump_lost():
            self.tables['monsters'][0]['id'] = 99
            return 'monster 20'

        tables = copy.deepcopy(self.tables)
        for change in (a_damage_effect_nobody_prices, a_starting_spell_that_raises_its_damage, a_hit_that_waits,
                       a_state_its_own_hits_ask_about, a_spell_the_dump_lost, a_free_attack_with_no_limit,
                       a_monster_the_dump_lost):
            with self.subTest(change=change.__name__):
                self.tables = copy.deepcopy(tables)
                said = change()
                with self.assertRaises(SystemExit) as stopped:
                    self._build()
                self.assertIn('Claw (%d)' % CLASS_SPELL, str(stopped.exception))
                self.assertIn(said, str(stopped.exception))

    def test_a_game_that_no_longer_states_the_gain_per_level_stops_the_generator(self):
        for text in ('Summons are strong.', RULE.replace('• Strength\n', '')):
            with self.subTest(text=text[:20]):
                self.texts[20] = text
                with self.assertRaises(SystemExit):
                    self._build()


class TheStoredFilesTests(SimpleTestCase):

    def test_each_version_has_its_own_file_stamped_with_its_build(self):
        tables = {version: summon_table(version) for version in VERSIONS}
        for version, table in tables.items():
            self.assertEqual(version, table['version'])
        self.assertIsNot(tables['dofus3'], tables['beta'])

    def test_the_stored_numbers_are_those_of_the_raw_client_files(self):
        module = itemscraper_module('store_summon_damage')
        read = 0
        for version in VERSIONS:
            stored = summon_table(version)
            raw = ROOT / 'itemscraper' / 'raw' / stored['tag']
            if not (raw / 'monsters.json').is_file():
                continue
            read += 1
            with self.subTest(version=version):
                self.assertEqual(stored, json.loads(json.dumps(module.build(raw, version, stored['tag']))))
        if not read:
            self.skipTest('no raw client files on this machine')

    def test_the_summons_the_files_do_not_settle_are_listed_with_a_reason(self):
        for version in VERSIONS:
            last = {spell['name']: spell['ranks'][-1]['summon']
                    for spell in summon_table(version)['spells'].values()}
            with self.subTest(version=version):
                self.assertEqual('reads_a_life', last['Living Chest']['unknown'])
                self.assertEqual('reads_a_life', last['Gluttonous Spirit']['unknown'])
                self.assertEqual('has_no_turn', last['Synchro']['unknown'])
                self.assertEqual({'Spirit Bond', 'Friendship Word', 'Alchemical Word'},
                                 {name for name, summon in last.items() if 'highest' in summon})

    def test_each_spell_lists_its_ranks_from_the_lowest_level_up(self):
        for version in VERSIONS:
            for spell in summon_table(version)['spells'].values():
                levels = [rank['level'] for rank in spell['ranks']]
                self.assertEqual(sorted(set(levels)), levels, spell['name'])


class TheRoutineUpdateTests(SimpleTestCase):

    def _steps(self, module, raw, *argv):
        commands = {}

        def run_step(label, command, cwd=None):
            commands[label] = [str(part) for part in command]
            return True, []

        with mock.patch.object(module, 'run_step', side_effect=run_step), \
                mock.patch.object(module, 'ITEMSCRAPER', raw.parents[1]), \
                mock.patch.object(module, 'TEST_SETTINGS', raw / 'no_settings.py'), \
                mock.patch.object(module, 'set_version', side_effect=lambda v: v, create=True), \
                mock.patch.object(module, 'set_beta_version', side_effect=lambda v: v, create=True), \
                mock.patch.object(module.sys, 'argv', ['pipeline', *argv]), \
                contextlib.redirect_stdout(io.StringIO()):
            module.main()
        return commands

    def test_both_pipelines_write_the_file_of_their_version_from_the_build_they_import(self):
        for name, version in (('update_data', 'dofus3'), ('update_data_beta', 'beta')):
            module = importlib.import_module(name)
            with self.subTest(pipeline=name), tempfile.TemporaryDirectory() as folder:
                raw = Path(folder).resolve() / 'itemscraper' / 'raw' / '9.8.7.6'
                raw.mkdir(parents=True)
                for file_name in module.LOCAL_RAW_FILES:
                    (raw / file_name).write_text('[]', encoding='utf-8')
                argv = ['--version', '9.8.7.6', '--local-raw', str(raw)]
                if version == 'beta':
                    argv += ['--local-mapped', folder]
                command = self._steps(module, raw, *argv)['spells/summons']
                self.assertIn('itemscraper.store_summon_damage', command)
                self.assertEqual(version, command[command.index('--game-version') + 1])
                self.assertEqual('9.8.7.6', command[command.index('--tag') + 1])

    def test_a_summon_it_cannot_price_keeps_the_stored_file_and_says_so(self):
        module = itemscraper_module('store_summon_damage')
        pipeline = importlib.import_module('update_data')
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(module, 'build', side_effect=SystemExit('Child (10): no price')):
            argv = ['--game-version', 'dofus3', '--tag', '9.8.7.6', '--out', folder]
            with self.assertRaises(SystemExit):
                module.main(argv)
            path = Path(folder) / 'dofus3.json'
            path.write_text('{}', encoding='utf-8')
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed):
                self.assertEqual(0, module.main(argv))
            self.assertEqual('{}', path.read_text(encoding='utf-8'))
        notices = pipeline.extract_notices(printed.getvalue().splitlines())
        self.assertEqual(1, len(notices))
        self.assertIn('no price', notices[0])

    def test_a_failed_import_takes_the_file_of_its_version_back(self):
        audit = itemscraper_module('update_audit')
        for version in VERSIONS + ('dofus2', 'touch', 'retro', 'wakfu'):
            with self.subTest(version=version):
                name = os.path.join('summon_damage', '%s.json' % version)
                self.assertEqual(version in VERSIONS,
                                 any(str(path).endswith(name) for path in audit.version_files(version)))
