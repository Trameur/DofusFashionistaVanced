# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The turn searches behind the compare page's rows: each answer is kept for every worker of the host, and a request stops at its CPU budget and leaves the rest to the next one."""
import hashlib
import json
import logging
import time

from django.conf import settings
from django.utils.translation import get_language

from chardata.spell_combo import BEST_TURN_CACHE_SECONDS, BEST_TURN_REVISION
from chardata.turn_limits import REQUEST_CPU_SECONDS, SearchStopped, keep_shared, read_shared, until
from fashionistapulp.combat.rules import load_rules

FAILED_KEPT_SECONDS = 300
BEST_TURN_FIELDS = ('total', 'later_total', 'melee_note', 'reach_note', 'buff_note', 'rank_note',
                    'crit_failure_note', 'hand_note', 'unfinished_note', 'stages', 'not_counted', 'target')
TURN_FIELDS = ('total', 'later_total', 'hp_share', 'turns', 'not_counted')
PANEL_FIELDS = ('total', 'has_shields', 'steals_apart', 'assumes_states', 'unfinished_note')

cpu_clock = time.thread_time


def _of_set(char, solution, saved=''):
    """Everything a turn reads of a set."""
    return (char.char_class, char.level, bytes(char.options or b''), bytes(char.minimal_solution or b''),
            char.weapon_forge, sorted(solution.get_stats_total().items()), saved)


def _only(found, fields):
    return {field: found.get(field) for field in fields} if found else None


class FightSearches(object):
    """The searches of one comparison: 'turn' each set's best turn, 'taken' the build target's turn on each set, 'win' the turns each set needs, 'defense' its defensive turn."""

    def __init__(self, builds, game_version, target=None):
        from chardata.defense_turn import VERSIONS
        self.game_version = game_version
        self.target = target
        self.builds = {build.id: build for build in builds}
        asked = (('turn', True),
                 ('taken', target is not None and target.kind == 'build'),
                 ('win', target is not None and target.hp),
                 ('defense', game_version in VERSIONS))
        self.steps = [(row, build.id) for row, wanted in asked if wanted for build in builds]
        self.found = {}
        self._keys = self._step_keys()
        self._read()

    @property
    def missing(self):
        return [step for step in self.steps if step not in self.found]

    def waiting(self, row):
        return any(kind == row for kind, _build_id in self.missing)

    def of(self, row):
        return {build_id: value for (kind, build_id), value in self.found.items() if kind == row}

    def run(self):
        """Search what is missing, in order, until the CPU budget is spent: a request goes over it by one search at most."""
        started = cpu_clock()
        self._read()
        with until(REQUEST_CPU_SECONDS):
            for place, step in enumerate(self.missing):
                if place and cpu_clock() - started >= REQUEST_CPU_SECONDS:
                    return
                try:
                    self._answer(step)
                except SearchStopped:
                    return

    def run_quick(self, row):
        """The answers of a row that the limit of the block around leaves time for."""
        for step in self.missing:
            if step[0] == row:
                try:
                    self._answer(step)
                except SearchStopped:
                    continue

    def _answer(self, step):
        try:
            value, kept_for = self._search(*step), BEST_TURN_CACHE_SECONDS
        except Exception:
            logging.getLogger(__name__).exception('%s failed for compared build %s', *step)
            value, kept_for = None, FAILED_KEPT_SECONDS
        self._keep(step, value, kept_for)

    def before(self, row):
        """{build id: what is known of a missing answer without its search}, for the note and the height of the blanks."""
        from chardata.duels import notes_before_the_turn, turn_on
        from chardata.spells_view import _best_defense
        known = {}
        for kind, build_id in self.missing:
            build = self.builds[build_id]
            if kind != row:
                continue
            if row == 'turn':
                known[build_id] = turn_on(build.char, build.solution, self.game_version, note_without_buffs=False,
                                          target=self.target, search=False)
            elif row == 'taken':
                known[build_id] = {'total': None, 'not_counted': notes_before_the_turn(
                    build.char, build.solution, self.target, self.game_version)}
            elif row == 'defense':
                known[build_id] = _best_defense(build.char, build.solution, self.game_version, search=False)
        return known

    def _step_keys(self):
        sets = {build.id: _of_set(build.char, build.solution, build.id if str(build.id).startswith('g') else '')
                for build in self.builds.values()}
        target = self.target
        on = '' if target is None else _of_set(*target.source) if target.source else target.token()
        rules = load_rules(self.game_version)
        shared = (BEST_TURN_REVISION, self.game_version, rules.key() if rules else None,
                  getattr(settings, 'SITE_VERSIONS', {}).get(self.game_version, ''), get_language())

        def key(*parts):
            return 'fight:' + hashlib.sha256(repr(shared + parts).encode('utf-8')).hexdigest()

        return {(row, build_id): key(row, sets[build_id], '' if row == 'defense' else on)
                for row, build_id in self.steps}

    def _read(self):
        missing = self.missing
        kept = read_shared([self._keys[step] for step in missing])
        self.found.update((step, json.loads(kept[self._keys[step]]))
                          for step in missing if self._keys[step] in kept)

    def _keep(self, step, value, kept_for):
        text = json.dumps(value)
        self.found[step] = json.loads(text)
        keep_shared(self._keys[step], text, kept_for)

    def _search(self, row, build_id):
        from chardata import duels
        from chardata.spells_view import _best_defense
        from fashionistapulp.structure import set_current_game_version
        build = self.builds[build_id]
        set_current_game_version(self.game_version)
        if row == 'turn':
            return _only(duels.turn_on(build.char, build.solution, self.game_version, note_without_buffs=False,
                                       target=self.target), BEST_TURN_FIELDS)
        if row == 'taken':
            return _only(duels.their_turn(build.char, build.solution, self.target, self.game_version), TURN_FIELDS)
        if row == 'win':
            combo = duels.turn_on(build.char, build.solution, self.game_version, note_without_buffs=False,
                                  target=self.target, count_turns=True)
            return combo.get('turns_to_take') if combo else None
        return _only(_best_defense(build.char, build.solution, self.game_version), PANEL_FIELDS)
