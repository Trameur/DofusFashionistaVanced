# Copyright (C) 2020 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# Lesser General Public License for more details.
#
# You should have received a copy of the GNU Lesser General Public License
# along with this program; if not, write to the Free Software Foundation,
# Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301, USA.

"""Store the monster stats per grade for dofus3 or beta, from the datacenter dump.

    python store_monster_grades.py --game-version dofus3|beta --tag 3.6.12.16
"""

import argparse
import os
import re
import sqlite3
import sys

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.append(CURRENT_DIR)

from store_item_obtainment import _save_db_to_dump, get_items_db_path  # noqa: E402
from store_monster_spells import LANGUAGES, RAW_ROOT, _agree, _labels, _table  # noqa: E402

VERSIONS = ('dofus3', 'beta')
MIN_ROWS = 20000

COLUMNS = ('monster_ankama_id', 'grade', 'level', 'life_points', 'action_points',
           'movement_points', 'ap_dodge', 'mp_dodge', 'earth_resistance',
           'air_resistance', 'fire_resistance', 'water_resistance',
           'neutral_resistance', 'summoner_life_percent', 'wisdom',
           'earth_flat_resistance', 'air_flat_resistance', 'fire_flat_resistance',
           'water_flat_resistance', 'neutral_flat_resistance',
           'critical_damage_reduction', 'push_damage_reduction',
           'percent_damage_bonus', 'summoner_shares', 'strength', 'intelligence',
           'chance', 'agility', 'damage_bonus', 'earth_damage_bonus',
           'fire_damage_bonus', 'water_damage_bonus', 'air_damage_bonus',
           'neutral_damage_bonus', 'critical_hit_bonus', 'critical_damage_bonus',
           'push_damage_bonus', 'range_bonus')
ATTACK_FIELDS = {
    'strength': 'strength', 'intelligence': 'intelligence', 'chance': 'chance',
    'agility': 'agility', 'damage_bonus': 'damageBonus',
    'earth_damage_bonus': 'earthDamageBonus', 'fire_damage_bonus': 'fireDamageBonus',
    'water_damage_bonus': 'waterDamageBonus', 'air_damage_bonus': 'airDamageBonus',
    'neutral_damage_bonus': 'neutralDamageBonus', 'critical_hit_bonus': 'criticalHitBonus',
    'critical_damage_bonus': 'criticalDamageBonus', 'push_damage_bonus': 'pushDamageBonus',
    'range_bonus': 'rangeBonus',
}
TEXT_COLUMNS = ('summoner_shares',)
NOT_SHARED = ('grade', 'level', 'life_points', 'summoner_life_percent') + tuple(ATTACK_FIELDS)
NEVER_NULL = ('ap_dodge', 'mp_dodge', 'earth_resistance', 'air_resistance',
              'fire_resistance', 'water_resistance', 'neutral_resistance', 'wisdom')

COMMON_FIELDS = {
    'grade': 'grade', 'level': 'level', 'life_points': 'lifePoints',
    'action_points': 'actionPoints', 'movement_points': 'movementPoints',
    'summoner_life_percent': 'bonusCharacteristics.lifePoints', 'wisdom': 'wisdom',
}
SCHEMAS = {
    '3.6': {
        'ap_dodge': 'paDodge', 'mp_dodge': 'pmDodge',
        'earth_resistance': 'earthResistance', 'air_resistance': 'airResistance',
        'fire_resistance': 'fireResistance', 'water_resistance': 'waterResistance',
        'neutral_resistance': 'neutralResistance',
    },
    '3.7': dict(ATTACK_FIELDS, **{
        'ap_dodge': 'paLostDodge', 'mp_dodge': 'mpLostDodge',
        'earth_resistance': 'reductionEarth', 'air_resistance': 'reductionAir',
        'fire_resistance': 'reductionFire', 'water_resistance': 'reductionWater',
        'neutral_resistance': 'reductionNeutral',
        'earth_flat_resistance': 'reductionEarthFlat', 'air_flat_resistance': 'reductionAirFlat',
        'fire_flat_resistance': 'reductionFireFlat', 'water_flat_resistance': 'reductionWaterFlat',
        'neutral_flat_resistance': 'reductionNeutralFlat',
        'critical_damage_reduction': 'criticalDamageReduction',
        'push_damage_reduction': 'pushDamageReduction',
        'percent_damage_bonus': 'percentDamageBonus',
    }),
}
SHARED_STATS = (
    ('strength', 10, 118), ('intelligence', 15, 126), ('chance', 13, 123),
    ('agility', 14, 119), ('vitality', 11, 125), ('damageBonus', 16, 112),
    ('earthDamageBonus', 88, 422), ('fireDamageBonus', 89, 424),
    ('waterDamageBonus', 90, 426), ('airDamageBonus', 91, 428),
    ('neutralDamageBonus', 92, 430), ('criticalHitBonus', 18, 115),
    ('criticalDamageBonus', 86, 418), ('pushDamageBonus', 84, 414), ('healBonus', 49, 178),
    ('rangeBonus', 19, 117), ('tackleBonus', 79, 753), ('tackleEvade', 78, 752),
    ('apAttack', 82, 410), ('mpAttack', 83, 412), ('trapDamageBonus', 70, 225),
    ('trapDamageBonusPercent', 69, 226), ('damageReflect', 50, 220),
)
NOT_A_SHARE = ('lifePoints',)
_LABEL_NOISE = re.compile(r'\{\{~1~2[^}]*\}\}|#\d|[+%]')


class UnknownGradeSchema(ValueError):
    pass


class UnknownSummonerShare(ValueError):
    pass


def _value(grade, key):
    for part in key.split('.'):
        grade = grade[part]
    return grade


def _has(grade, key):
    try:
        _value(grade, key)
    except (KeyError, TypeError):
        return False
    return True


def grade_fields(monster_id, grade):
    """{column: key} of the one schema whose keys the grade carries."""
    matches = []
    for fields in SCHEMAS.values():
        fields = dict(COMMON_FIELDS, **fields)
        if all(_has(grade, key) for key in fields.values()):
            matches.append(fields)
    if len(matches) != 1:
        raise UnknownGradeSchema(
            'monster %s grade %s matches %d grade schemas, keys: %s'
            % (monster_id, grade.get('grade'), len(matches), ', '.join(sorted(grade))))
    return matches[0]


def summoner_shares(grade, fields):
    """'column:percent' then 'client field:percent' pairs a summon takes of its summoner's stats."""
    bonus = grade['bonusCharacteristics']
    columns = [column for column in COLUMNS if column in fields and column not in NOT_SHARED]
    shares = ['%s:%s' % (column, bonus[fields[column]]) for column in columns
              if bonus.get(fields[column])]
    shares += ['%s:%s' % (key, bonus[key]) for key, _characteristic, _effect in SHARED_STATS
               if bonus.get(key)]
    known = ({fields[column] for column in columns} | {key for key, _c, _e in SHARED_STATS}
             | set(NOT_A_SHARE))
    unknown = sorted(key for key, value in bonus.items() if value and key not in known)
    if unknown:
        raise UnknownSummonerShare('grade %s shares %s, which no label names'
                                   % (grade.get('grade'), ', '.join(unknown)))
    return ','.join(shares) or None


def share_label(template):
    """An effect text as a share label: no value, no sign, singular."""
    text = re.sub(r'\s+', ' ', _LABEL_NOISE.sub('', _agree(template, False))).strip()
    text = re.sub(r'^de ', '', text)
    return text[:1].upper() + text[1:]


def share_labels(effects, texts):
    """[(client field, language, label)] from each SHARED_STATS effect's own text."""
    rows = []
    for key, characteristic, effect_id in SHARED_STATS:
        effect = effects[effect_id]
        if effect.get('characteristic') != characteristic or effect.get('bonusType') != 1:
            raise UnknownSummonerShare('effect %d is not the +%d line that names %s'
                                       % (effect_id, characteristic, key))
        for language in LANGUAGES:
            label = share_label(texts[language].get(str(effect['descriptionId'])) or '')
            if not label:
                raise UnknownSummonerShare('effect %d has no %s text' % (effect_id, language))
            rows.append((key, language, label))
    return rows


def grade_row(monster_id, grade):
    """The monster_grades row of one dump grade, or None for an empty grade."""
    fields = grade_fields(monster_id, grade)
    values = {column: _value(grade, key) for column, key in fields.items()}
    values['summoner_shares'] = summoner_shares(grade, fields)
    if not values['summoner_life_percent'] or values['summoner_life_percent'] < 0:
        values['summoner_life_percent'] = None
    values['life_points'] = values['life_points'] or None
    if not values['level'] or not (values['life_points'] or values['summoner_life_percent']):
        return None
    for column in ('action_points', 'movement_points'):
        if values[column] is not None and values[column] < 0:
            values[column] = None
    values['monster_ankama_id'] = monster_id
    return tuple(values.get(column) for column in COLUMNS)


def dump_grades(monster):
    grades = monster.get('grades') or {}
    if isinstance(grades, dict):
        grades = grades.get('Array') or []
    return grades


def build_rows(monsters, known_ids):
    """(rows sorted by monster and grade, empty grades dropped, unnamed monsters)."""
    rows = []
    empty = unnamed = 0
    for monster_id, monster in monsters.items():
        if monster_id not in known_ids:
            unnamed += 1
            continue
        for grade in dump_grades(monster):
            row = grade_row(monster_id, grade)
            if row is None:
                empty += 1
            else:
                rows.append(row)
    rows.sort(key=lambda row: (row[0], row[1]))
    return rows, empty, unnamed


def check_rows(rows):
    if len(rows) < MIN_ROWS:
        raise ValueError('only %d grade rows, expected at least %d' % (len(rows), MIN_ROWS))
    for column in NEVER_NULL:
        index = COLUMNS.index(column)
        missing = [row[:2] for row in rows if row[index] is None]
        if missing:
            raise ValueError('%d grade rows have no %s, first: %s'
                             % (len(missing), column, missing[:5]))


def create_table_sql():
    lines = ['            %s %s%s,'
             % (column, 'TEXT' if column in TEXT_COLUMNS else 'INTEGER',
                ' NOT NULL' if column in COLUMNS[:2] else '')
             for column in COLUMNS]
    return ('CREATE TABLE monster_grades (\n%s\n'
            '            PRIMARY KEY (monster_ankama_id, grade)\n        )'
            % '\n'.join(lines))


SHARE_LABELS_SQL = '''CREATE TABLE monster_share_labels (
            share TEXT NOT NULL,
            language TEXT NOT NULL,
            label TEXT NOT NULL,
            PRIMARY KEY (share, language)
        )'''


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game-version', default='dofus3', choices=VERSIONS)
    parser.add_argument('--tag', required=True)
    args = parser.parse_args(argv)

    dump_dir = os.path.join(RAW_ROOT, args.tag)
    monsters = _table(os.path.join(dump_dir, 'monsters.json'))
    labels = share_labels(_table(os.path.join(dump_dir, 'effects.json')), _labels(dump_dir))
    db_path = get_items_db_path(args.game_version)
    conn = sqlite3.connect(db_path)
    try:
        known_ids = {row[0] for row in conn.execute(
            'SELECT DISTINCT monster_ankama_id FROM monster_names')}
        rows, empty, unnamed = build_rows(monsters, known_ids)
        check_rows(rows)
        conn.execute('BEGIN')
        conn.execute('DROP TABLE IF EXISTS monster_grades')
        conn.execute(create_table_sql())
        conn.executemany('INSERT INTO monster_grades VALUES (%s)'
                         % ', '.join('?' * len(COLUMNS)), rows)
        conn.execute('DROP TABLE IF EXISTS monster_share_labels')
        conn.execute(SHARE_LABELS_SQL)
        conn.executemany('INSERT INTO monster_share_labels VALUES (?, ?, ?)', labels)
        conn.commit()
    finally:
        conn.close()
    _save_db_to_dump(db_path, args.game_version)
    print('[%s] monster_grades from raw/%s: %d rows for %d monsters '
          '(%d empty grades dropped, %d monsters this version does not name)'
          % (args.game_version, args.tag, len(rows), len({row[0] for row in rows}),
             empty, unnamed))
    return 0


if __name__ == '__main__':
    sys.exit(main())
