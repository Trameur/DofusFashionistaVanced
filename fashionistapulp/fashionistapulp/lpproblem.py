# -*- coding: utf-8 -*-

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

from .fashionista_config import get_fashionista_path
from pulp import (LpVariable, LpInteger, LpProblem, LpMaximize, LpMinimize, LpStatus,
                  LpStatusInfeasible, LpStatusOptimal, LpStatusNotSolved, LpSolution,
                  LpSolutionOptimal, LpSolutionNoSolutionFound, value)
import contextlib
import copy
import logging
import pulp
import os
import re
import shutil
import tempfile
import time
import uuid
import platform

logger = logging.getLogger(__name__)

#: CBC time limit in seconds, also shown on the solution page.
TIME_LIMIT_SECONDS = 90

logger.debug('System: %s', platform.system())
logger.debug('Machine: %s', platform.machine())

SOLVER = None

if platform.system() == 'Windows':
    logger.debug('Detected Windows system. Looking for CBC solver...')

    # PuLP's solver path can be set in ~/.pulp/pulp.cfg.
    pulp_cfg = os.path.join(os.path.expanduser("~"), ".pulp", "pulp.cfg")
    if os.path.exists(pulp_cfg):
        logger.debug('Found PuLP configuration at %s', pulp_cfg)
        try:
            SOLVER = pulp.PULP_CBC_CMD(msg=False, timeLimit=TIME_LIMIT_SECONDS)
            logger.debug('Using CBC solver from configuration')
        except Exception as e:
            logger.warning('Error loading solver from config: %s', e)

    if SOLVER is None:
        try:
            cbc_path = os.path.join(get_fashionista_path(), 'solvers', 'cbc', 'bin', 'cbc.exe')
            if os.path.isfile(cbc_path):
                logger.debug('Found CBC at %s', cbc_path)
                SOLVER = pulp.COIN_CMD(path=cbc_path, timeLimit=TIME_LIMIT_SECONDS)
            else:
                logger.debug('CBC not found at %s', cbc_path)
                SOLVER = pulp.PULP_CBC_CMD(msg=False, timeLimit=TIME_LIMIT_SECONDS)
                logger.debug('Using default PuLP solver')
        except Exception as e:
            logger.warning('Error setting up solver: %s', e)
            SOLVER = pulp.PULP_CBC_CMD(msg=False, timeLimit=TIME_LIMIT_SECONDS)
            logger.warning('Using minimal CBC solver')

elif platform.system() == 'Linux' and ('arm' in platform.machine() or 'aarch64' in platform.machine()):
    cbc_path = '/usr/bin/cbc'
    logger.debug('Detected ARM architecture. Using system-installed CBC at: %s', cbc_path)
    if not os.path.isfile(cbc_path):
        raise FileNotFoundError(f"CBC binary not found at {cbc_path}")
    SOLVER = pulp.COIN_CMD(path=cbc_path, timeLimit=TIME_LIMIT_SECONDS)
else:
    # The vendored Linux CBC can raise CoinError on Retro models.
    bundled_solver = pulp.PULP_CBC_CMD(msg=False, timeLimit=TIME_LIMIT_SECONDS)
    if bundled_solver.available():
        SOLVER = bundled_solver
        logger.debug("Detected non-ARM Linux system. Using PuLP's bundled CBC.")
    else:
        cbc_path = os.path.join(get_fashionista_path(), 'fashionistapulp', 'fashionistapulp', 'cbc')
        logger.debug('Detected non-ARM Linux system. Using project-specific CBC at: %s', cbc_path)
        if not os.path.isfile(cbc_path):
            raise FileNotFoundError(f"CBC binary not found at {cbc_path}")
        SOLVER = pulp.COIN_CMD(path=cbc_path, timeLimit=TIME_LIMIT_SECONDS)

if hasattr(SOLVER, 'path'):
    logger.debug('Using CBC solver at: %s', SOLVER.path)
else:
    logger.debug('Using default PuLP solver configuration')

#: The Windows CBC binary hangs with -threads.
_THREADS_SUPPORTED = platform.system() == 'Linux' and isinstance(SOLVER, pulp.PULP_CBC_CMD)
#: Minimum seconds remaining for a one-thread retry.
MIN_RERUN_SECONDS = 5
#: With these cuts CBC 2.10 can call optimal a set that is not.
_SOUND_PROOF = ('knapsackCuts off', 'probingCuts off')

_first_set_moment = None

_threads_wanted = 1
_threads_taker = None
_threads_failed = False
_threads_granted = None

_PARTIAL_SEARCH = re.compile(r'best objective (\S+) \(best possible (\S+)\)')
_SUMMARY_OBJECTIVE = re.compile(r'^Objective value:\s+(\S+)', re.M)
_SUMMARY_BOUND = re.compile(r'^(?:Upper|Lower) bound:\s+(\S+)', re.M)
_START_TAKEN = re.compile(r'MIPStart provided solution with cost')
_GAP_EXIT = re.compile(r'Exiting as integer gap of (\S+)')


def read_best_bound(log_text, objective):
    """Return CBC's best bound, or None if the log has no usable bound."""
    pairs = _PARTIAL_SEARCH.findall(log_text)[-1:]
    summary_objective = _SUMMARY_OBJECTIVE.search(log_text)
    summary_bound = _SUMMARY_BOUND.search(log_text)
    if summary_objective and summary_bound:
        pairs.append((summary_objective.group(1), summary_bound.group(1)))
    for printed_objective, printed_bound in pairs:
        try:
            printed_objective, bound = float(printed_objective), float(printed_bound)
        except ValueError:
            continue
        if abs(printed_objective + objective) < abs(printed_objective - objective):
            bound = -bound
        if bound >= objective - 1e-6 * max(1.0, abs(objective)):
            return max(bound, objective)
    for printed_gap in _GAP_EXIT.findall(log_text)[-1:]:
        try:
            return objective + abs(float(printed_gap))
        except ValueError:
            continue
    return None


@contextlib.contextmanager
def first_set_by(moment):
    """Within the block, a solve with no set to start from stops at this time.monotonic() moment."""
    global _first_set_moment
    previous, _first_set_moment = _first_set_moment, moment
    try:
        yield
    finally:
        _first_set_moment = previous


def first_set_is_awaited():
    """Whether the solve runs within first_set_by."""
    return _first_set_moment is not None


def seconds_for_a_first_set(seconds):
    """seconds cut to what first_set_by leaves, MIN_RERUN_SECONDS at least."""
    if _first_set_moment is None:
        return seconds
    left = max(_first_set_moment - time.monotonic(), MIN_RERUN_SECONDS)
    return left if seconds is None else min(seconds, left)


@contextlib.contextmanager
def threads_for(wanted, taker):
    """Yield the list of CBC thread counts granted within the block."""
    global _threads_wanted, _threads_taker, _threads_failed, _threads_granted
    previous = (_threads_wanted, _threads_taker, _threads_failed, _threads_granted)
    granted = []
    _threads_wanted, _threads_taker, _threads_failed, _threads_granted = wanted, taker, False, granted
    try:
        yield granted
    finally:
        _threads_wanted, _threads_taker, _threads_failed, _threads_granted = previous


def _threads_crashed():
    global _threads_failed
    _threads_failed = True


@contextlib.contextmanager
def _threads_taken(wanted=None):
    if _threads_taker is None or not _THREADS_SUPPORTED:
        _note_granted(1)
        yield 1
        return
    with _threads_taker(1 if _threads_failed else wanted or _threads_wanted) as threads:
        _note_granted(threads)
        yield threads


def _note_granted(threads):
    if _threads_granted is not None:
        _threads_granted.append(threads)


def _solver_for_run(warm_start, seed=None, gap=0, time_limit=None, threads=1, options=()):
    solver = copy.copy(SOLVER)
    if time_limit is not None:
        solver.timeLimit = min(time_limit, SOLVER.timeLimit or time_limit)
    solver.msg = False
    solver.tmpDir = tempfile.mkdtemp()
    solver.options = list(SOLVER.options) + list(options)
    if seed is not None:
        solver.options += ['randomSeed %d' % seed, 'randomCbcSeed %d' % seed]
    if warm_start and platform.system() == 'Windows':
        drive, path = os.path.splitdrive(solver.tmpDir)
        # CBC 2.10 resolves mips paths on Windows from its own directory unless rooted.
        if drive and drive.lower() == os.path.splitdrive(os.getcwd())[0].lower():
            solver.tmpDir = path
    solver.optionsDict = dict(SOLVER.optionsDict, warmStart=bool(warm_start),
                              logPath=os.path.join(solver.tmpDir,
                                                   'cbc-%s.log' % uuid.uuid4().hex))
    if gap:
        solver.optionsDict['gapRel'] = gap
    if threads > 1 and _THREADS_SUPPORTED:
        solver.optionsDict['threads'] = threads
    return solver


def _read_and_remove(path):
    try:
        with open(path, encoding='utf-8', errors='replace') as log_file:
            return log_file.read()
    except OSError:
        return ''
    finally:
        try:
            os.remove(path)
        except OSError:
            logger.debug('could not remove file %s', path)


def _solve(lp, warm_start, seed=None, gap=0, time_limit=None, whole=True, options=()):
    """Return the CBC log, retrying on one thread after a threaded crash; whole False drops the whole-number rule, options are CBC's own."""
    solver = crashed = None
    log_text = ''
    try:
        with _threads_taken(None if whole else 1) as threads:
            solver = _solver_for_run(warm_start, seed, gap, time_limit, threads, options)
            solver.mip = whole
            limit = solver.timeLimit
            started = time.monotonic()
            try:
                lp.solve(solver)
            except pulp.PulpSolverError:
                if threads <= 1:
                    raise
                crashed = solver
                _threads_crashed()
        if crashed is not None:
            with _threads_taken():
                solver = _solved_again_on_one_thread(lp, crashed, warm_start, seed, gap, started,
                                                     options)
        if (lp.status == LpStatusInfeasible and limit is not None
                and time.monotonic() - started >= limit):
            # CBC 2.10 can report "Integer infeasible" when preprocessing times out.
            lp.status = LpStatusNotSolved
    finally:
        if solver is not None:
            log_text = _read_and_remove(solver.optionsDict['logPath'])
        for used in (solver, crashed):
            if used is not None:
                shutil.rmtree(used.tmpDir, ignore_errors=True)
    return log_text


def _solved_again_on_one_thread(lp, crashed, warm_start, seed, gap, started, options):
    _read_and_remove(crashed.optionsDict['logPath'])
    logger.warning('CBC crashed on %s threads, the solve runs again on one',
                   crashed.optionsDict['threads'])
    left = None
    if crashed.timeLimit is not None:
        left = crashed.timeLimit - (time.monotonic() - started)
        if left < MIN_RERUN_SECONDS:
            raise pulp.PulpSolverError('CBC crashed on threads with %.1f s left' % left)
    solver = _solver_for_run(warm_start, seed, gap, left, options=options)
    try:
        lp.solve(solver)
    except pulp.PulpSolverError:
        _read_and_remove(solver.optionsDict['logPath'])
        shutil.rmtree(solver.tmpDir, ignore_errors=True)
        raise
    return solver


def _sum_or_zero(terms):
    return pulp.lpSum(terms) if terms else 0


class LpProblem2:
    
    def __init__(self):
        self.pulp_vars = {}
        self.pulp_lp = LpProblem("The Whiskas Problem", LpMaximize)
        self.objective_value = None
        self.best_bound = None
        self.start_objective = None
        self.start_accepted = None
        self.gap = 0

    def run(self, warm_start=None, seed=None, gap=0, time_limit=None):
        """warm_start maps variable names to values, gap is relative, and time_limit is in seconds."""
        problem_name = '/tmp/problem_%s' % str(uuid.uuid4())
        self.pulp_lp.name = problem_name
        self.gap = gap or 0
        objective = self.pulp_lp.objective
        self.objective_value = self.best_bound = self.start_objective = None
        self.start_accepted = None
        self.pulp_lp.status = LpStatusNotSolved
        self.pulp_lp.sol_status = LpSolutionNoSolutionFound
        if warm_start is not None:
            for variable in self.pulp_lp.variables():
                variable.varValue = warm_start.get(variable.name, 0)
            self.start_objective = value(objective)
            # CBC 2.10 reverses the mipstart objective sign on maximisation.
            self.pulp_lp.sense = LpMinimize
            self.pulp_lp.objective = -objective
        try:
            log_text = _solve(self.pulp_lp, warm_start is not None, seed, self.gap, time_limit,
                              options=_SOUND_PROOF)
        finally:
            if warm_start is not None:
                self.pulp_lp.sense = LpMaximize
                self.pulp_lp.objective = objective
        if warm_start is not None:
            self.start_accepted = bool(_START_TAKEN.search(log_text))
        if self.pulp_lp.status == LpStatusOptimal:
            self.objective_value = value(objective)
            if not self.solution_is_proven() and self.objective_value is not None:
                self.best_bound = read_best_bound(log_text, self.objective_value)
        logger.debug('Status: %s, Z = %s', LpStatus[self.pulp_lp.status], self.objective_value)

        tmpMps = os.path.join('%s-pulp.mps' % problem_name)
        tmpSol = os.path.join('%s-pulp.sol' % problem_name)
        try: os.remove(tmpMps)
        except: logger.debug('could not remove file %s', tmpMps)
        try: os.remove(tmpSol)
        except: logger.debug('could not remove file %s', tmpSol)

    def relaxation(self, time_limit=None):
        """{variable name: (value, reduced cost)} of the best solution without the whole-number rule, None when none came or time cut it short; forgets the last solution."""
        try:
            _solve(self.pulp_lp, False, time_limit=time_limit, whole=False)
            if self.pulp_lp.status != LpStatusOptimal or not self.search_finished():
                return None
            return {variable.name: (variable.varValue or 0, variable.dj or 0)
                    for variable in self.pulp_lp.variables()}
        finally:
            self.forget_solution()

    def forget_solution(self):
        """Back to no solution, after a solve that answered less than the whole problem."""
        self.objective_value = self.best_bound = None
        self.pulp_lp.status = LpStatusNotSolved
        self.pulp_lp.sol_status = LpSolutionNoSolutionFound

    def get_result(self):
        return {v.name: v.varValue for v in self.pulp_lp.variables()}

    def setup_variable(self, category, id, min_bound, max_bound):
        sanitized_id = str(id).replace(' ', '_').replace('-', '_')
        name = '%s_%s' % (category, sanitized_id)
        pulpVar = LpVariable(name, min_bound, max_bound, LpInteger)
        self.pulp_vars[name] = pulpVar

    def init_objective_function(self):
        self.obj_vars = {}

    def add_to_of(self, category, id, weight):
        sanitized_id = str(id).replace(' ', '_').replace('-', '_')
        var_name = '%s_%s' % (category, sanitized_id)
        if self.obj_vars.get(var_name) == None:
            self.obj_vars[var_name] = weight
        else:
            self.obj_vars[var_name] += weight

    def finish_objective_function(self):
        self.pulp_lp.objective = _sum_or_zero([value * self.pulp_vars[key] for key, value in
                         self.obj_vars.items() if key in self.pulp_vars])
        
    def restriction_lt_eq(self, max_bound, parcels):
        restriction = _sum_or_zero([parcel[0] * self.pulp_vars['%s_%s' % (parcel[1], str(parcel[2]).replace(' ', '_').replace('-', '_'))] 
                            for parcel in parcels]) <= max_bound
        self.pulp_lp += restriction
        return restriction
        

    def restriction_eq(self, max_bound, parcels):
        restriction = _sum_or_zero([parcel[0] * self.pulp_vars['%s_%s' % (parcel[1], str(parcel[2]).replace(' ', '_').replace('-', '_'))] 
                            for parcel in parcels]) == max_bound
        self.pulp_lp += restriction
        return restriction
        
    def get_status(self):
        return LpStatus[self.pulp_lp.status]

    def get_solution_status(self):
        """Return PuLP's solution status, which distinguishes an incumbent from a completed search."""
        return LpSolution[self.pulp_lp.sol_status]

    def solution_is_proven(self):
        """Return whether CBC closed the gap without a gap tolerance."""
        return self.search_finished() and not getattr(self, 'gap', 0)

    def search_finished(self):
        """Return whether CBC stopped with a proof or within the requested gap."""
        return self.pulp_lp.sol_status == LpSolutionOptimal

    def get_search_state(self):
        """Return the objective, best bound or None, start objective, start acceptance and nonzero values."""
        return {'objective': self.objective_value,
                'bound': self.best_bound,
                'start_objective': self.start_objective,
                'start_accepted': self.start_accepted,
                'values': {name: number for name, number in self.get_result().items()
                           if number}}
