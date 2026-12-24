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

"""The totals nearest to the minimums a player asks for, when no set reaches them all."""

import time

from . import (wakfu_companions, wakfu_criteria, wakfu_defense, wakfu_presets, wakfu_runes,
               wakfu_sublimations)
from .wakfu_model import SOLVE, WakfuBuild
from .wakfu_solve import _set_up

SHORT = 'sh'
SHORT_COST = -1000


class ShortBuild(WakfuBuild):
    """A WakfuBuild whose `wanted` totals may be missed, at a cost per share missed."""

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
            missable = max(0, required - total.low)
            if key == 'hp':
                # A percent of life under 0 asks for more raw life than the minimum
                self.problem.setup_variable(SHORT, key, 0, 100 * missable)
                self._life_minimum(required, [(1, SHORT, key)])
                continue
            self.problem.setup_variable(SHORT, key, 0, missable)
            self.problem.restriction_lt_eq(
                total.low - required,
                [(-value, category, name) for value, category, name in total.terms]
                + [(-1, SHORT, key)])

    def _objective(self):
        super()._objective()
        for key, required in self.wanted.items():
            self.problem.add_to_of(SHORT, key, SHORT_COST / max(1, abs(required)))
        self.problem.finish_objective_function()


def nearest_minimums(structure, *, level, class_id, preset, elements, minimums, seconds,
                     content='pvm', forbidden=(), locked=(), allow_legacy=False,
                     movement=None, state=None, aptitudes=SOLVE, battleground=False,
                     pet_level=None, mount_level=None, item_levels=None,
                     runes=wakfu_runes.OPTIMISTIC, rune_tier=None,
                     sublimations=wakfu_sublimations.OPTIMISTIC,
                     passives=wakfu_sublimations.SOLVE, reach=None, firm=()):
    """({stat key: lowest total a set can keep}, None), or (None, reason) when no set at all
    fits the rest of the choices. firm: keys of minimums every set keeps. The other arguments
    are those of wakfu_solve.solve_build."""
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
