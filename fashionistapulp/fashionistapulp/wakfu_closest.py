# Copyright (C) 2026 The Dofus Fashionista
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

"""Closest achievable totals when a Wakfu build misses the requested minimums."""

import math
import time

from . import (wakfu_companions, wakfu_criteria, wakfu_defense, wakfu_presets, wakfu_runes,
               wakfu_sublimations)
from .wakfu_model import LIFE, SOLVE, WakfuBuild
from .wakfu_solve import _set_up

SHORT = 'sh'
SHORT_COST = -1000
MISSED_LIFE = 'shl'
TANGENT_STEP = 1.05


class ShortBuild(WakfuBuild):
    """A Wakfu build with a penalty for the share of each requested total it misses."""

    def __init__(self, *args, wanted, **options):
        super().__init__(*args, **options)
        self.wanted = dict(wanted)

    def _read_stat_keys(self):
        keys = super()._read_stat_keys() | set(self.wanted)
        return keys | {wakfu_defense.LIFE_PERCENT} if 'hp' in keys else keys

    def _minimums(self):
        super()._minimums()
        for key, required in sorted(self.wanted.items()):
            total = self.fight_total_expr(key)
            missable = max(0, required - (total.low + total.lowest))
            if key == 'hp':
                # A negative life percent raises the raw life needed to reach the minimum.
                self.problem.setup_variable(SHORT, key, 0, 100 * missable)
                self._life_minimum(required, [(1, SHORT, key)])
                self._missed_life(required)
                continue
            self.problem.setup_variable(SHORT, key, 0, missable)
            self.problem.restriction_lt_eq(
                total.low - required,
                [(-value, category, name) for value, category, name in total.terms]
                + [(-1, SHORT, key)])

    def _missed_life(self, required):
        """A column for the life missed once the percent of life counts.

        With W the life asked and L the life reached, it is 2 * (W - sqrt(W * L)): it falls as L
        rises, and is W - L near W. The square root of raw life times percent is concave, so its
        tangents hold it without a whole number column."""
        raw, percent = self.fight_total_expr('hp'), self.fight_total_expr(wakfu_defense.LIFE_PERCENT)
        shift = wakfu_defense.raw_life(self.level, {}) - self._base.get('hp', (0, 0))[0]
        wanted, beside = required + shift, raw.low + shift
        least = max(-99, math.floor(percent.low + percent.lowest))
        most = max(least, math.ceil(percent.low + percent.highest))
        self.problem.declare_variable('%s_hp' % MISSED_LIFE, 0, 2 * max(0, wanted), integer=False)
        self.problem.restriction_lt_eq(
            0, [((100 + least) / 100, SHORT, 'hp'), (-1, MISSED_LIFE, 'hp')])
        if wanted <= 0 or least == most:
            return
        slope = math.sqrt(wanted * (100 + least) / 100 / max(1, beside + raw.highest))
        steepest = math.sqrt(wanted * (100 + most) / 100 / max(1, beside + raw.lowest))
        while slope < steepest * TANGENT_STEP:
            self.problem.restriction_lt_eq(
                slope * beside + wanted / slope * (1 + percent.low / 100) - 2 * wanted,
                [(-slope, LIFE, 'hp'), (-wanted / slope / 100, LIFE, wakfu_defense.LIFE_PERCENT),
                 (-1, MISSED_LIFE, 'hp')])
            slope *= TANGENT_STEP

    def _objective(self):
        super()._objective()
        for key, required in self.wanted.items():
            self.problem.add_to_of(MISSED_LIFE if key == 'hp' else SHORT, key,
                                   SHORT_COST / max(1, abs(required)))
        self.problem.finish_objective_function()


def nearest_minimums(structure, *, level, class_id, preset, elements, minimums, seconds,
                     content='pvm', forbidden=(), locked=(), allow_legacy=False,
                     movement=None, state=None, aptitudes=SOLVE, battleground=False,
                     pet_level=None, mount_level=None, item_levels=None,
                     runes=wakfu_runes.OPTIMISTIC, rune_tier=None,
                     sublimations=wakfu_sublimations.OPTIMISTIC,
                     passives=wakfu_sublimations.SOLVE, reach=None, firm=()):
    """Return ({stat key: reached minimum}, None), or (None, reason) when no build fits."""
    role = wakfu_presets.role(class_id, preset, elements or (), level, content)
    forbidden, locked, _legacy = _set_up(structure, forbidden, locked, allow_legacy)
    rune_mode, rune_tier = wakfu_runes.read_options(structure, runes, rune_tier)
    base = wakfu_criteria.base_values(structure, class_id)
    wanted = {key: value for key, value in minimums.items() if key not in firm}
    role = role._replace(floors=tuple(sorted(
        (key, value) for key, value in minimums.items() if key in firm)))
    build = ShortBuild(
        structure, level, {}, forbidden, wanted=wanted, minimums=role.minimums(base),
        locked=locked, class_id=class_id, state=state or wakfu_criteria.start_state(),
        aptitudes=aptitudes, battleground=battleground,
        levels=wakfu_companions.read_levels(structure, pet_level, mount_level, item_levels),
        runes=rune_mode, rune_tier=rune_tier, sublimations=sublimations, passives=passives)
    worn = build.build().solve(time.monotonic() + seconds)
    if worn is None:
        return None, build.reason
    values = worn.solution_values
    reached = {key: required - round(values.get('%s_%s' % (SHORT, key)) or 0)
               for key, required in minimums.items()}
    if 'hp' in reached:
        own = base.get('hp', (0, 0))[0]
        reached['hp'] = min(minimums['hp'], wakfu_defense.counted_life(
            level, own + worn.totals.get('hp', 0),
            worn.totals.get(wakfu_defense.LIFE_PERCENT, 0), own))
    return reached, None
