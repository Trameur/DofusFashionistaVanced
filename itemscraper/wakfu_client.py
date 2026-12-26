#!/usr/bin/env python3
"""Read game tables and localized texts from Wakfu client jars.

    python itemscraper/wakfu_client.py <35.jar>
"""

from __future__ import annotations

import collections
import re
import struct
import sys
import zipfile

ITEM_TABLE = 35
BREED_TABLE = 86
EFFECT_GROUP_TABLE = 29
ITEM_SET_TABLE = 36
STATE_TABLE = 67
STATIC_EFFECT_TABLE = 68
ABILITY_TABLE = 135
ABILITY_CATEGORY_TABLE = 136
SPELL_TABLE = 66
PET_TABLE = 117
MOUNT_TABLE = 144
MONSTER_TABLE = 42
LOOT_LIST_TABLE = 39
SEED_OFFSET = 756423

ItemRecord = collections.namedtuple(
    'ItemRecord', 'id level type rarity properties criteria actions sub_records gfx action_rows',
    defaults=((),))
BreedRecord = collections.namedtuple('BreedRecord', 'id name base')

# Breed fields f1 through f12 map to these characteristics in order.
BREED_FIELDS = ('HP', 'AP', 'MP', 'WP', 'INIT', 'FEROCITY', 'FUMBLE_RATE',
                'WISDOM', 'TACKLE', 'DODGE', 'PROSPECTION',
                'KO_TIME_BEFORE_DEATH')


# An array starts with an i32 element count.
# These layouts use the referenced client classes. Unreferenced twins share table IDs.
STATIC_EFFECT_LAYOUT = (  # 68, aNy
    ('id', 'i32'), ('action_id', 'i32'), ('container_id', 'i32'),
    ('short_esK', 'i16'), ('area_size', 'i32[]'), ('area_shape', 'i16'),
    ('short_esN', 'i16'), ('ints_esO', 'i32[]'), ('short_esP', 'i16'),
    ('ints_esQ', 'i32[]'), ('ints_esR', 'i32[]'), ('ints_esS', 'i32[]'),
    ('ints_esT', 'i32[]'), ('ints_esU', 'i32[]'), ('ints_esV', 'i32[]'),
    ('ints_esW', 'i32[]'), ('normal_or_critical', 'text'), ('longs_esY', 'i64[]'),
    ('flag_beL', 'bool'), ('int_esZ', 'i32'), ('float_eta', 'f32'),
    ('flag_esu', 'bool'), ('flag_etb', 'bool'), ('short_etc', 'i16'),
    ('float_etd', 'f32'), ('params', 'f32[]'), ('chance', 'f32'),
    ('chance_per_level', 'f32'), ('byte_etg', 'i8'), ('byte_eth', 'i8'),
    ('byte_eti', 'i8'), ('int_beJ', 'i32'), ('flag_etj', 'bool'),
    ('short_etk', 'i16'), ('float_etl', 'f32'), ('byte_etm', 'i8'),
    ('flag_etn', 'bool'), ('text_eto', 'text'), ('int_etp', 'i32'),
    ('int_etq', 'i32'), ('text_etr', 'text'), ('container_type', 'text'),
    ('root_container_type', 'text'), ('flag_bex', 'bool'), ('flag_etu', 'bool'),
    ('flag_etv', 'bool'), ('flag_etw', 'bool'), ('flag_etx', 'bool'),
    ('flag_ety', 'bool'), ('int_dIM', 'i32'), ('flag_beM', 'bool'),
    ('ints_etz', 'i32[]'), ('flag_etA', 'bool'), ('flag_etB', 'bool'),
    ('flag_etC', 'bool'), ('flag_etD', 'bool'), ('flag_etE', 'bool'),
)
# In the esV trigger list, 1028 is the start of combat and 1001 is the start of a turn.
TRIGGER_FIELDS = ('ints_esQ', 'ints_esR', 'ints_esS', 'ints_esT', 'ints_esU', 'ints_esV',
                  'ints_esW')
EFFECT_GROUP_LAYOUT = (('id', 'i32'), ('effect_ids', 'i32[]'))  # 29, aKX
# efW lists table 68 effects for the state. bcw is a text key.
STATE_LAYOUT = (
    ('id', 'i32'), ('aYh', 'i16'), ('ess', 'i32[]'), ('aOC', 'i32[]'),
    ('est', 'i32[]'), ('esu', 'bool'), ('esv', 'bool'), ('esw', 'bool'),
    ('esx', 'bool'), ('esy', 'text'), ('esz', 'text'), ('esA', 'bool'),
    ('beM', 'bool'), ('esB', 'bool'), ('efW', 'i32[]'), ('esC', 'i32[]'),
    ('esD', 'bool'), ('esE', 'bool'), ('esF', 'i8'), ('esG', 'i8'),
    ('esH', 'bool'), ('esI', 'bool'), ('bcw', 'text'), ('esJ', 'bool'),
    ('atM', 'i16'),
)
# The ability belongs to the category whose list contains it.
ABILITY_LAYOUT = (
    ('id', 'i32'), ('category', 'i32'), ('ddL', 'i32'), ('cgI', 'i32'),
    ('effect_ids', 'i32[]'),
)
ABILITY_CATEGORY_LAYOUT = (  # 136, aJY
    ('id', 'i32'), ('unlock_levels', 'i32[]'), ('ability_ids', 'i32[]'),
)
KIND_READERS = {'i8': 'i8', 'bool': 'boolean', 'i16': 'i16', 'i32': 'i32',
                'i64': 'i64', 'f32': 'f32', 'f64': 'f64', 'text': 'text',
                'i32[]': 'i32s', 'i64[]': 'i64s', 'f32[]': 'f32s', 'i16[]': 'i16s',
                'text[]': 'texts'}

# Nested arrays start with an i32 count. Maps store an i32 count, then pairs of keys and records.
# The first field of each top-level record is its ID.
NESTED_LAYOUTS = {
    'aNt': (
        ('id', 'i32'), ('efZ', 'i32'), ('icon', 'i32'), ('max_level', 'i16'), ('breed', 'i16'),
        ('casts_per_target', 'i16'), ('casts_per_turn', 'f32'), ('erl', 'f32'),
        ('cooldown', 'i16'), ('ern', 'bool'), ('ero', 'bool'), ('erp', 'bool'), ('erq', 'bool'), ('err', 'bool'), ('ers', 'bool'),
        ('ert', 'bool'), ('eru', 'i32'), ('erv', 'text'), ('unlock_level', 'i16'), ('ap', 'f32'),
        ('ery', 'f32'), ('mp', 'f32'), ('erA', 'f32'), ('wp', 'f32'), ('erC', 'f32'),
        ('range_max', 'f32'), ('erE', 'f32'), ('range_min', 'f32'), ('erG', 'f32'),
        ('erH', 'i16'), ('element', 'i16'), ('erJ', 'i16'), ('erK', 'i16'), ('erL', 'i16'),
        ('equ', 'text'), ('erM', 'text'), ('kind', 'i8'), ('erO', 'bool'), ('erP', 'bool'),
        ('erQ', 'bool'), ('erR', 'i8'), ('erS', 'bool'), ('erT', 'bool'), ('erU', 'bool'),
        ('erV', 'bool'), ('erW', 'bool'), ('erX', 'bool'), ('bbB', 'i32[]'),
        ('effect_ids', 'i32[]'), ('erY', 'map', 'i8', 'aNv'), ('erZ', 'map', 'i16', 'aNw'),
        ('esa', 'map', 'text', 'aNu'),
    ),
    'aNu': (
        ('ema', 'i32'), ('esb', 'map', 'i32', 'aNv'), ('erx', 'f32'), ('ery', 'f32'),
        ('erz', 'f32'), ('erA', 'f32'), ('erB', 'f32'), ('erC', 'f32'), ('erF', 'f32'),
        ('esc', 'f32'), ('erD', 'f32'), ('erE', 'f32'), ('esd', 'bool'), ('ese', 'bool'),
        ('esf', 'bool'), ('esg', 'bool'), ('esh', 'f32'), ('esi', 'f32'), ('esj', 'f32'),
        ('esk', 'f32'), ('esl', 'bool'), ('esm', 'bool'), ('esn', 'bool'), ('erW', 'bool'),
    ),
    'aNv': (
        ('eso', 'i32'), ('esp', 'f32'),
    ),
    'aNw': (
        ('esq', 'i16'), ('esr', 'i32[]'),
    ),
    'aMy': (
        ('id', 'i32'), ('item', 'i32'), ('cgI', 'i32'), ('eoK', 'i32'), ('eoo', 'i32'),
        ('eor', 'i64'), ('eos', 'i64'), ('eoq', 'i8'), ('eop', 'i16'), ('emm', 'i16'),
        ('eoL', 'array', 'aMB'), ('eoM', 'array', 'aMA'), ('eoN', 'array', 'aMC'),
        ('eoO', 'array', 'aMD'), ('eoP', 'i32[]'), ('eoQ', 'array', 'aMz'),
    ),
    'aMA': (
        ('atl', 'i32'), ('aSg', 'i32'),
    ),
    'aMB': (
        ('eox', 'i8'), ('ayu', 'i8'),
    ),
    'aMC': (
        ('atl', 'i32'), ('bkQ', 'bool'),
    ),
    'aMD': (
        ('atl', 'i32'), ('ctQ', 'i64'),
    ),
    'aMz': (
        ('atl', 'i32'), ('eoR', 'i32'), ('eoS', 'i32'),
    ),
    'aMq': (
        ('id', 'i32'), ('item', 'i32'), ('eon', 'i32'), ('eoo', 'i32'), ('eop', 'i16'),
        ('emm', 'i16'), ('eoq', 'i8'), ('eor', 'i64'), ('eos', 'i64'), ('eot', 'i32'),
        ('eou', 'array', 'aMs'), ('eov', 'array', 'aMr'), ('eow', 'array', 'aMt'),
    ),
    'aMr': (
        ('atl', 'i32'), ('aSg', 'i32'),
    ),
    'aMs': (
        ('eox', 'i8'), ('ayu', 'i8'),
    ),
    'aMt': (
        ('atl', 'i32'), ('bkQ', 'bool'),
    ),
    'aMd': (
        ('id', 'i32'), ('family', 'i32'), ('eml', 'i16'), ('emm', 'i16'), ('emn', 'f32'),
        ('emo', 'f32'), ('egr', 'i32'), ('egu', 'i32'), ('egs', 'i32'), ('egt', 'i32'),
        ('emp', 'i32'), ('egv', 'i32'), ('emq', 'i32'), ('emr', 'i32'), ('ems', 'i32'),
        ('emt', 'i32'), ('emu', 'i32'), ('emv', 'i32'), ('emw', 'i32'), ('emx', 'f32'),
        ('emy', 'f32'), ('emz', 'f32'), ('emA', 'f32'), ('emB', 'f32'), ('emC', 'f32'),
        ('emD', 'f32'), ('emE', 'f32'), ('emF', 'f32'), ('emG', 'f32'), ('emH', 'f32'),
        ('emI', 'f32'), ('emJ', 'i32'), ('emK', 'i32'), ('emL', 'i32'), ('emM', 'i32'),
        ('emN', 'i32'), ('emO', 'i32'), ('emP', 'i32'), ('emQ', 'i32'), ('emR', 'i32'),
        ('emS', 'i32'), ('emT', 'i32'), ('emU', 'i32'), ('emV', 'i32'), ('emW', 'i32'),
        ('emX', 'i32'), ('emY', 'i32'), ('emZ', 'f32'), ('ena', 'f32'), ('enb', 'f32'),
        ('enc', 'f32'), ('end', 'f32'), ('ene', 'f32'), ('enf', 'f32'), ('eng', 'f32'),
        ('enh', 'f32'), ('eni', 'f32'), ('enj', 'f32'), ('enk', 'f32'), ('enl', 'f32'),
        ('enm', 'f32'), ('enn', 'bool'), ('eno', 'i16'), ('enp', 'i16'), ('enq', 'i16'),
        ('enr', 'i32'), ('ens', 'i32[]'), ('ent', 'i32[]'), ('egG', 'i16[]'),
        ('enu', 'array', 'aMm'), ('env', 'i8'), ('enw', 'i16'), ('enx', 'i16'), ('eny', 'i16'),
        ('enz', 'i16'), ('enA', 'array', 'aMi'), ('enB', 'array', 'aMk'), ('enC', 'array', 'aMj'),
        ('enD', 'array', 'aMl'), ('enE', 'i32'), ('enF', 'i16'), ('enG', 'i32'),
        ('enH', 'array', 'aMh'), ('enI', 'i32'), ('enJ', 'i32'), ('enK', 'i32[]'),
        ('enL', 'array', 'aMg'), ('enM', 'array', 'aMf'), ('enN', 'array', 'aMe'), ('atk', 'i32'),
        ('enO', 'i32'), ('enP', 'text'), ('enQ', 'i32'),
    ),
    'aMe': (
        ('enR', 'i8'), ('bcG', 'text'),
    ),
    'aMf': (
        ('enS', 'i32'), ('aYY', 'i32'),
    ),
    'aMg': (
        ('enT', 'text'), ('bdE', 'text[]'),
    ),
    'aMh': (
        ('item', 'i32'), ('enU', 'i8'), ('quantity_min', 'i16'), ('quantity_max', 'i16'),
        ('emi', 'i16'), ('elU', 'bool'), ('enV', 'i16'), ('rate', 'f64'), ('enW', 'i32[]'),
        ('enX', 'bool'),
    ),
    'aMi': (
        ('p', 'i32'), ('asQ', 'i8'), ('ehu', 'text'), ('enY', 'bool'), ('enZ', 'bool'),
        ('bKb', 'i32'), ('eoa', 'bool'), ('egY', 'i32'), ('efZ', 'i32'),
    ),
    'aMj': (
        ('p', 'i32'), ('bFV', 'i32'), ('efZ', 'i32'), ('eob', 'bool'),
    ),
    'aMk': (
        ('p', 'i32'), ('egn', 'i32'), ('eoc', 'i32'), ('eod', 'i32'), ('condition', 'text'),
        ('eik', 'f32'), ('loot_list', 'i32'), ('bKb', 'i32'), ('eof', 'i32'), ('eog', 'array', 'aMk.eog'),
        ('eoh', 'bool'),
    ),
    'aMk.eog': (
        ('epx', 'i32'), ('epy', 'i16'), ('elT', 'i16'),
    ),
    'aMl': (
        ('p', 'i32'), ('aJk', 'i32'), ('efZ', 'i32'),
    ),
    'aMm': (
        ('spell', 'i32'), ('eoi', 'i32'),
    ),
    'aMa': (
        ('id', 'i32'), ('emf', 'i16'), ('emg', 'array', 'aMb'),
    ),
    'aMb': (
        ('id', 'i32'), ('target', 'i32'), ('rate', 'f64'), ('bmW', 'i16'),
        ('quantity_min', 'i16'), ('quantity_max', 'i16'), ('emh', 'i16'), ('emi', 'i16'),
        ('is_list', 'bool'),
    ),
}
SPELL_CLASS = 'aNt'  # 66
PET_CLASS = 'aMy'  # 117
MOUNT_CLASS = 'aMq'  # 144
MONSTER_CLASS = 'aMd'  # 42
LOOT_LIST_CLASS = 'aMa'  # 39

EffectRecord = collections.namedtuple(
    'EffectRecord', 'id action_id container_id container_type root_container_type'
                    ' normal_or_critical area_shape area_size params criterion'
                    ' min_level max_level triggers target_mask display'
                    ' trigger_side trigger_target trigger_caster'
                    ' chance chance_per_level',
    defaults=('', None, None, (), 0, True, 0, 0, 0, 100.0, 0.0))
GroupRecord = collections.namedtuple('GroupRecord', 'id effect_ids')
# max_level is the stack cap. The cumulable flag controls the +N tooltip format.
StateRecord = collections.namedtuple('StateRecord', 'id bcw effect_ids max_level cumulable',
                                     defaults=(False,))
AbilityRecord = collections.namedtuple(
    'AbilityRecord', 'id category ddL cgI effect_ids')
AbilityCategoryRecord = collections.namedtuple(
    'AbilityCategoryRecord', 'id unlock_levels ability_ids')
SetRecord = collections.namedtuple('SetRecord', 'id elG item_ids bonuses')
# Spell costs are floats and range is in cells. Elements are fire 1, water 2, earth 3, air 4 and none 9.
# wakfu_client_code reads kinds 0 (active), 1 (passive from 1) and 2 (passive from 0).
SpellRecord = collections.namedtuple(
    'SpellRecord', 'id breed ap mp wp range_min range_max element unlock_level'
                   ' max_level effect_ids icon kind casts_per_target casts_per_turn cooldown')
# Resource costs use (client characteristic ID, value, value per level). Cases replace the base cost.
SpellCostRecord = collections.namedtuple('SpellCostRecord', 'id base cases')
# emm is the level cap. eop divides the per-level step.
PetRecord = collections.namedtuple('PetRecord', 'id item eoq eop emm')
MountRecord = collections.namedtuple('MountRecord', 'id item eop emm eoq')
DropRecord = collections.namedtuple('DropRecord', 'item rate quantity_min quantity_max')
HarvestRecord = collections.namedtuple('HarvestRecord', 'loot_list condition')
# Characteristics use (name, base, gain per level). Spell and state level -1 uses the monster level.
MonsterRecord = collections.namedtuple(
    'MonsterRecord', 'id family drops harvests picture properties level_min level_max'
                     ' characteristics spells states',
    defaults=((), 0, 0, (), (), ()))
MONSTER_CHARACTERISTICS = (
    ('HP', 'egr', 'emx'), ('WP', 'egu', 'emy'), ('AP', 'egs', 'emz'), ('MP', 'egt', 'emA'),
    ('RANGE', 'emp', 'emB'), ('INIT', 'egv', 'emC'), ('BLOCK', 'emr', 'emE'),
    ('WILLPOWER', 'ems', 'emF'), ('FEROCITY', 'emt', 'emG'),
    ('KO_TIME_BEFORE_DEATH', 'emw', None), ('TACKLE', 'emM', 'ena'), ('DODGE', 'emV', 'enj'),
    ('DMG_FIRE_PERCENT', 'emN', 'enb'), ('DMG_WATER_PERCENT', 'emO', 'enc'),
    ('DMG_EARTH_PERCENT', 'emP', 'end'), ('DMG_AIR_PERCENT', 'emQ', 'ene'),
    ('RES_FIRE_PERCENT', 'emR', 'enf'), ('RES_WATER_PERCENT', 'emS', 'eng'),
    ('RES_EARTH_PERCENT', 'emT', 'enh'), ('RES_AIR_PERCENT', 'emU', 'eni'))
LootRow = collections.namedtuple(
    'LootRow', 'id target is_list rate quantity_min quantity_max')
LootListRecord = collections.namedtuple('LootListRecord', 'id rows')


class TableError(ValueError):
    pass


def _signed_byte(value):
    value &= 0xff
    return value - 256 if value > 127 else value


class Reader:
    """Read primitives offset by a rolling byte, except floats and string bytes."""

    def __init__(self, buf, base, k, j):
        self.buf, self.base, self.k, self.j = buf, base, k, j
        self.pos = 0
        self.b = _signed_byte(k ^ j)

    def _roll(self):
        self.b = _signed_byte(self.b + self.k * self.pos + self.j)

    def _raw(self, fmt, size):
        try:
            value = struct.unpack_from('<' + fmt, self.buf, self.base + self.pos)[0]
        except struct.error as error:
            raise TableError('the table ends early: %s' % error) from error
        self.pos += size
        return value

    def i8(self):
        self._roll()
        return _signed_byte(self._raw('b', 1) - self.b)

    def boolean(self):
        self._roll()
        return self._raw('b', 1) != self.b

    def i16(self):
        self._roll()
        value = (self._raw('h', 2) - self.b) & 0xffff
        return value - 0x10000 if value & 0x8000 else value

    def i32(self):
        self._roll()
        value = (self._raw('i', 4) - self.b) & 0xffffffff
        return value - (1 << 32) if value & 0x80000000 else value

    def i64(self):
        self._roll()
        value = (self._raw('q', 8) - self.b) & 0xffffffffffffffff
        return value - (1 << 64) if value & (1 << 63) else value

    def f32(self):
        self._roll()
        return self._raw('f', 4)

    def text(self):
        size = self.i32()
        if size < 0 or self.base + self.pos + size > len(self.buf):
            raise TableError('a text runs past the end of the table')
        raw = bytes(self.buf[self.base + self.pos:self.base + self.pos + size])
        self.pos += size
        try:
            return raw.decode('utf-8')
        except UnicodeDecodeError as error:
            raise TableError('a text is not utf-8: %s' % error) from error

    def count(self):
        number = self.i32()
        if number < 0 or number > len(self.buf):
            raise TableError('a count of %d cannot be right' % number)
        return number

    def f64(self):
        self._roll()
        return self._raw('d', 8)

    def i16s(self):
        return [self.i16() for _ in range(self.count())]

    def i32s(self):
        return [self.i32() for _ in range(self.count())]

    def i64s(self):
        return [self.i64() for _ in range(self.count())]

    def f32s(self):
        return [self.f32() for _ in range(self.count())]

    def i8s(self):
        return [self.i8() for _ in range(self.count())]

    def texts(self):
        return [self.text() for _ in range(self.count())]


def read_container(buf, type_id):
    """Return ([(ID, offset, size, seed)], indexes, record reader)."""
    if len(buf) < 4:
        raise TableError('the table is shorter than its header')
    seed = struct.unpack_from('<i', buf, 0)[0] + SEED_OFFSET
    seed = ((seed + (1 << 31)) % (1 << 32)) - (1 << 31)
    head = Reader(buf, 0, type_id, seed)
    head.pos = 4
    entries = [(head.i64(), head.i32(), head.i32(), head.i8())
               for _ in range(head.count())]
    indexes = {}
    for _ in range(head.i8() & 0xff):
        unique = head.i8() != 0
        name = head.text()
        indexes[name] = {head.i64(): (head.i32() if unique else head.i32s())
                         for _ in range(head.count())}
    return entries, indexes, Reader(buf, head.pos, type_id, seed)


def _table(jar_path, entry_name):
    try:
        with zipfile.ZipFile(jar_path) as jar:
            return jar.read(entry_name)
    except KeyError as error:
        raise TableError('%s has no entry %s' % (jar_path, entry_name)) from error
    except zipfile.BadZipFile as error:
        raise TableError('%s is not a jar: %s' % (jar_path, error)) from error


def _read_item(reader):
    """Read client class aLO."""
    ident = reader.i32()
    reader.i16()
    gfx = reader.i32()
    reader.i32()
    reader.i32()
    level = reader.i16()
    pairs = reader.texts()
    kind = reader.i32()
    reader.i16()
    for _ in range(3):
        reader.i8()
    for _ in range(2):
        reader.i32()
    for _ in range(4):
        reader.boolean()
    rarity = reader.i16()
    reader.i8()
    reader.text()
    properties = reader.i32s()
    for _ in range(4):
        reader.i8()
    for _ in range(2):
        reader.f32()
    reader.i8()
    reader.i32s()
    actions = reader.count()
    action_rows = []
    for _ in range(actions):
        reader.i32()
        action = reader.i32()
        for _ in range(4):
            reader.boolean()
        reader.text()
        first, second = reader.texts(), reader.texts()
        action_rows.append([action, first, second])
    sub_records = 0
    if reader.i8() != 0:
        sub_records += 1
        reader.i8()
        reader.i8s()
        reader.i32s()
        reader.i32s()
        reader.boolean()
    if reader.i8() != 0:
        sub_records += 1
        reader.i32()
        reader.i8s()
        reader.boolean()
        reader.boolean()
    reader.i32()
    if len(pairs) % 2:
        raise TableError('item %d has an odd criteria list' % ident)
    criteria = [[pairs[index], pairs[index + 1]] for index in range(0, len(pairs), 2)]
    return ItemRecord(ident, level, kind, rarity, properties, criteria, actions,
                      sub_records, gfx, action_rows)


def read_items(jar_path):
    """Return {item ID: ItemRecord} from 35.jar."""
    buf = _table(jar_path, '%d.bin' % ITEM_TABLE)
    entries, _indexes, reader = read_container(buf, ITEM_TABLE)
    out = {}
    for ident, offset, size, seed in entries:
        reader.pos, reader.b = offset, seed
        record = _read_item(reader)
        if record.id != ident:
            raise TableError('record %d starts with id %d' % (ident, record.id))
        if reader.pos != offset + size:
            raise TableError('record %d ends at %d, its header says %d'
                             % (ident, reader.pos, offset + size))
        out[ident] = record
    return out


def _read_breed(reader):
    """Read client class aKe."""
    ident = reader.i32()
    name = reader.text()
    fields = [reader.i32() for _ in range(14)]
    reader.i8s()
    for _ in range(reader.count()):
        reader.f32()
    for _ in range(reader.count()):
        reader.i16()
    reader.i32s()
    for _ in range(reader.count()):
        reader.i16()
    reader.i16()
    base = dict(zip(BREED_FIELDS, fields[1:13]))
    return BreedRecord(ident, name, base)


def read_breeds(jar_path):
    """Return breed records from 86.jar."""
    buf = _table(jar_path, '%d.bin' % BREED_TABLE)
    entries, _indexes, reader = read_container(buf, BREED_TABLE)
    if not entries:
        raise TableError('the breed table has no record')
    out = []
    for ident, offset, size, seed in entries:
        reader.pos, reader.b = offset, seed
        record = _read_breed(reader)
        if record.id != ident:
            raise TableError('breed %d starts with id %d' % (ident, record.id))
        if reader.pos != offset + size:
            raise TableError('breed %d ends at %d, its header says %d'
                             % (ident, reader.pos, offset + size))
        out.append(record)
    return out


def _read_layout(reader, layout):
    return {name: getattr(reader, KIND_READERS[kind])() for name, kind in layout}


def _read_records(jar_path, table_id, read_one, label):
    """Return records in entry order. Each must match its declared size."""
    buf = _table(jar_path, '%d.bin' % table_id)
    entries, _indexes, reader = read_container(buf, table_id)
    out = []
    for ident, offset, size, seed in entries:
        reader.pos, reader.b = offset, seed
        record = read_one(reader)
        if record.id != ident:
            raise TableError('%s %d starts with id %d' % (label, ident, record.id))
        if reader.pos != offset + size:
            raise TableError('%s %d ends at %d, its header says %d'
                             % (label, ident, reader.pos, offset + size))
        out.append(record)
    return out


def _read_nested(reader, cls):
    values = {}
    for row in NESTED_LAYOUTS[cls]:
        name, kind = row[0], row[1]
        if kind == 'array':
            values[name] = [_read_nested(reader, row[2]) for _ in range(reader.count())]
        elif kind == 'map':
            entries = {}
            for _ in range(reader.count()):
                key = getattr(reader, KIND_READERS[row[2]])()
                entries[key] = _read_nested(reader, row[3])
            values[name] = entries
        else:
            values[name] = getattr(reader, KIND_READERS[kind])()
    return values


def _read_effect(reader):
    """Read client class aNy."""
    row = _read_layout(reader, STATIC_EFFECT_LAYOUT)
    return EffectRecord(
        row['id'], row['action_id'], row['container_id'],
        row['container_type'].strip(), row['root_container_type'].strip(),
        row['normal_or_critical'].strip(), row['area_shape'], row['area_size'],
        row['params'], row['text_etr'].strip(), row['int_etp'], row['int_etq'],
        tuple(tuple(row[name]) for name in TRIGGER_FIELDS),
        _target_mask(row['longs_esY']), row['flag_etA'],
        row['byte_etg'], row['byte_eth'], row['byte_eti'],
        row['chance'], row['chance_per_level'])


def _target_mask(values):
    """The client stores at most one target filter per effect."""
    if len(values) > 1:
        raise ValueError('effect target filter holds %d values' % len(values))
    return values[0] if values else 0


def _read_group(reader):
    """Read client class aKX."""
    row = _read_layout(reader, EFFECT_GROUP_LAYOUT)
    return GroupRecord(row['id'], row['effect_ids'])


def _read_state(reader):
    """Read client class aNx."""
    row = _read_layout(reader, STATE_LAYOUT)
    return StateRecord(row['id'], row['bcw'], row['efW'], row['aYh'], row['esA'])


def _read_ability(reader):
    """Read client class aJX."""
    row = _read_layout(reader, ABILITY_LAYOUT)
    return AbilityRecord(row['id'], row['category'], row['ddL'], row['cgI'],
                         row['effect_ids'])


def _read_ability_category(reader):
    """Read client class aJY."""
    row = _read_layout(reader, ABILITY_CATEGORY_LAYOUT)
    return AbilityCategoryRecord(row['id'], row['unlock_levels'], row['ability_ids'])


def _read_set(reader):
    """Read client class aLT, with set piece counts mapped to effect IDs."""
    ident = reader.i16()
    elg = reader.i32()
    item_ids = reader.i32s()
    bonuses = {}
    for _ in range(reader.count()):
        pieces = reader.i32()
        if pieces in bonuses:
            raise TableError('set %d lists %d pieces twice' % (ident, pieces))
        bonuses[pieces] = reader.i32s()
    return SetRecord(ident, elg, item_ids, bonuses)


def _read_spell(reader):
    """Read client class aNt."""
    row = _read_nested(reader, SPELL_CLASS)
    return SpellRecord(*(row[name] for name in SpellRecord._fields))


def _read_spell_cost(reader):
    row = _read_nested(reader, SPELL_CLASS)

    def costs(entries):
        return tuple((key, one['eso'], one['esp']) for key, one in sorted(entries.items()))

    return SpellCostRecord(row['id'], costs(row['erY']),
                           tuple(costs(case['esb']) for case in row['esa'].values()))


def _read_pet(reader):
    """Read client class aMy."""
    row = _read_nested(reader, PET_CLASS)
    return PetRecord(*(row[name] for name in PetRecord._fields))


def _read_mount(reader):
    """Read client class aMq."""
    row = _read_nested(reader, MOUNT_CLASS)
    return MountRecord(*(row[name] for name in MountRecord._fields))


def _read_monster(reader):
    """Read client class aMd, including inline drop and harvest records."""
    row = _read_nested(reader, MONSTER_CLASS)
    drops = [DropRecord(one['item'], one['rate'], one['quantity_min'], one['quantity_max'])
             for one in row['enH']]
    harvests = [HarvestRecord(one['loot_list'], one['condition']) for one in row['enB']]
    characteristics = [
        (name, row[base], row[gain] if gain else 0.0)
        for name, base, gain in MONSTER_CHARACTERISTICS if row[base] or gain and row[gain]]
    spells = [(one['spell'], one['eoi']) for one in row['enu']]
    states = list(zip(row['egG'][::3], row['egG'][1::3]))
    return MonsterRecord(row['id'], row['family'], drops, harvests, row['atk'], row['ent'],
                         row['eml'], row['emm'], characteristics, spells, states)


def _read_loot_list(reader):
    """Read client class aMa. A target with is_list set points to a loot list."""
    row = _read_nested(reader, LOOT_LIST_CLASS)
    rows = [LootRow(one['id'], one['target'], one['is_list'], one['rate'],
                    one['quantity_min'], one['quantity_max']) for one in row['emg']]
    return LootListRecord(row['id'], rows)


def read_effects(jar_path):
    """Return effect records from 68.jar."""
    return _read_records(jar_path, STATIC_EFFECT_TABLE, _read_effect, 'effect')


def read_effect_groups(jar_path):
    """Return effect group records from 29.jar."""
    return _read_records(jar_path, EFFECT_GROUP_TABLE, _read_group, 'effect group')


def read_item_sets(jar_path):
    """Return item set records from 36.jar."""
    return _read_records(jar_path, ITEM_SET_TABLE, _read_set, 'item set')


def read_states(jar_path):
    """Return state records from 67.jar."""
    return _read_records(jar_path, STATE_TABLE, _read_state, 'state')


def read_abilities(jar_path):
    """Return ability records from 135.jar."""
    return _read_records(jar_path, ABILITY_TABLE, _read_ability, 'ability')


def read_ability_categories(jar_path):
    """Return ability category records from 136.jar."""
    return _read_records(jar_path, ABILITY_CATEGORY_TABLE, _read_ability_category,
                         'ability category')


def read_spells(jar_path):
    """Return spell records from 66.jar."""
    return _read_records(jar_path, SPELL_TABLE, _read_spell, 'spell')


def read_spell_costs(jar_path):
    """Return only spells with class resource costs, as SpellCostRecord entries."""
    return [record for record in _read_records(
        jar_path, SPELL_TABLE, _read_spell_cost, 'spell') if record.base or any(record.cases)]


def read_pets(jar_path):
    """Return pet records from 117.jar."""
    return _read_records(jar_path, PET_TABLE, _read_pet, 'pet')


def read_mounts(jar_path):
    """Return mount records from 144.jar."""
    return _read_records(jar_path, MOUNT_TABLE, _read_mount, 'mount')


def read_monsters(jar_path):
    """Return monster records from 42.jar."""
    return _read_records(jar_path, MONSTER_TABLE, _read_monster, 'monster')


def read_loot_lists(jar_path):
    """Return loot list records from 39.jar."""
    return _read_records(jar_path, LOOT_LIST_TABLE, _read_loot_list, 'loot list')


def _decode_escapes(text):
    if '\\' not in text:
        return text
    out = []
    index = 0
    while index < len(text):
        char = text[index]
        index += 1
        if char != '\\':
            out.append(char)
            continue
        if index >= len(text):
            break
        char = text[index]
        index += 1
        if char == 'u':
            digits = text[index:index + 4]
            if not re.fullmatch(r'[0-9a-fA-F]{4}', digits):
                raise TableError('a malformed unicode escape in a text')
            out.append(chr(int(digits, 16)))
            index += 4
        else:
            out.append({'t': '\t', 'n': '\n', 'r': '\r', 'f': '\f'}.get(char, char))
    return ''.join(out)


def _properties(jar_path, language):
    """Return {key: text} from texts_<language>.properties in the jar."""
    name = 'texts_%s.properties' % language
    try:
        with zipfile.ZipFile(jar_path) as jar:
            body = jar.read(name).decode('utf-8')
    except KeyError as error:
        raise TableError('%s has no entry %s' % (jar_path, name)) from error
    except zipfile.BadZipFile as error:
        raise TableError('%s is not a jar: %s' % (jar_path, error)) from error
    return parse_properties(body)


def read_properties(path):
    try:
        with open(path, encoding='utf-8') as handle:
            return parse_properties(handle.read())
    except (OSError, UnicodeDecodeError) as error:
        raise TableError('%s cannot be read: %s' % (path, error)) from error


def parse_properties(body):
    """Return {key: text} from Java .properties text."""
    blank = ' \t\f'
    lines = re.split(r'\r\n|\r|\n', body)
    out = {}
    index = 0
    while index < len(lines):
        line = lines[index].lstrip(blank)
        index += 1
        if not line or line[0] in '#!':
            continue
        while index < len(lines) and (len(line) - len(line.rstrip('\\'))) % 2:
            line = line[:-1] + lines[index].lstrip(blank)
            index += 1
        end = 0
        while end < len(line) and line[end] not in '=:' + blank:
            end += 2 if line[end] == '\\' else 1
        rest = line[end:].lstrip(blank)
        if rest[:1] in ('=', ':') and rest:
            rest = rest[1:].lstrip(blank)
        out[_decode_escapes(line[:end])] = _decode_escapes(rest)
    return out


# Language file content keys use content.<family number>.<id>.
TEXT_FAMILIES = {
    'spell_names': 3, 'spell_descriptions': 4, 'monster_names': 7, 'state_names': 8,
    'area_names': 6, 'state_descriptions': 9, 'action_texts': 10, 'set_names': 20, 'effect_texts': 33,
    'item_type_names': 14, 'monster_family_names': 38, 'job_names': 43, 'ability_names': 146,
    'ability_category_names': 147, 'sidekick_item_names': 15,
    'sidekick_item_descriptions': 16, 'achievement_names': 62, 'instance_names': 77,
}
TEXT_KEY = re.compile(r'content\.(\d+)\.(\d+)')
# Class names use breed.<class number>.
KEY_FAMILIES = {'aptitude_texts': ('aptitude.', 'aptitudes.'),
                'rarity_names': ('item.rarity.',),
                'enchantment_texts': ('enchantment.',),
                'breed_texts': ('breed.', 'breedLongName.', 'breedLongDesc.'),
                'sidekick_texts': ('companionBackgroundText.',),
                'slot_names': ('desc.equipment.',),
                'breed_names': ('breed.',)}
BREED_KEY = re.compile(r'breed\.(\d+)')
ALL_TEXT_FAMILIES = tuple(TEXT_FAMILIES) + tuple(KEY_FAMILIES)


LABEL_KEYS = frozenset((
    'levelShort.custom', 'levelShort.customCumulable',
    'effect.description.merged.resistance', 'effect.description.merged.mastery'))
FIGHTER_WORDS = frozenset((
    'fighter', 'shield', 'glyph', 'paw', 'taque', 'tique', 'backstab', 'sidestab',
    'invisible', 'barrel', 'lucky', 'totem', 'puppet', 'enemy', 'ally', 'caster', 'serein',
    'exalte', 'deposit', 'bomb', 'seed', 'natural', 'unnatural', 'portal', 'rune1', 'rune2',
    'rune3', 'rune4', 'prey', 'chromatic', 'undrake', 'drake', 'ecnbi', 'ecnbr'))


def read_labels(jar_path, language):
    """Return ({label key: text}, {nation ID: name}) for a language jar."""
    labels, nations = {}, {}
    for key, text in _properties(jar_path, language).items():
        if key.startswith('critere.') or key in LABEL_KEYS or key in FIGHTER_WORDS:
            labels[key] = text
        elif key.startswith('nation.short.'):
            tail = key[len('nation.short.'):]
            if tail.isdigit():
                nations[int(tail)] = text
    return labels, nations


def read_texts(jar_path, language):
    """Return {family: {ID or full key: text}}. Class names use class numbers as IDs."""
    family_of = {number: family for family, number in TEXT_FAMILIES.items()}
    out = {family: {} for family in ALL_TEXT_FAMILIES}
    for key, text in _properties(jar_path, language).items():
        found = TEXT_KEY.fullmatch(key)
        if found:
            if int(found.group(1)) in family_of:
                out[family_of[int(found.group(1))]][int(found.group(2))] = text
            continue
        breed = BREED_KEY.fullmatch(key)
        if breed:
            out['breed_names'][int(breed.group(1))] = text
            continue
        for family in ('aptitude_texts', 'enchantment_texts', 'breed_texts', 'rarity_names',
                       'sidekick_texts', 'slot_names'):
            if key.startswith(KEY_FAMILIES[family]):
                out[family][key] = text
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print('usage: wakfu_client.py <35.jar>')
        return 2
    try:
        items = read_items(argv[0])
    except TableError as error:
        print('the item table cannot be read: %s' % error)
        return 1
    print('entries %d size or id mismatches 0' % len(items))
    return 0


if __name__ == '__main__':
    sys.exit(main())
