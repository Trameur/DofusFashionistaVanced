# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The search effort levels of the /setup/ page: Standard runs one search in the queue, High and Max one longer search."""
import math
from collections import namedtuple

from django.utils.translation import gettext, gettext_lazy as _

from fashionistapulp.lpproblem import TIME_LIMIT_SECONDS

EFFORT_STORAGE_KEY = 'fm_search_effort'
DEFAULT_EFFORT = 'standard'

EffortLevel = namedtuple('EffortLevel', 'key label scale threads')

EFFORT_LEVELS = (
    EffortLevel(DEFAULT_EFFORT, _('Standard'), 1, 1),
    EffortLevel('high', _('High'), 2, 2),
    EffortLevel('max', _('Max'), 4, 3),
)
EFFORT_BY_KEY = {level.key: level for level in EFFORT_LEVELS}


def scale_of(key):
    """Times the Standard solver limit one search gets at this level; an unknown key gets Standard's."""
    level = EFFORT_BY_KEY.get(key)
    return level.scale if level is not None else EFFORT_BY_KEY[DEFAULT_EFFORT].scale


def threads_of(key):
    """CBC threads one search asks for at this level; an unknown key gets Standard's."""
    level = EFFORT_BY_KEY.get(key)
    return level.threads if level is not None else EFFORT_BY_KEY[DEFAULT_EFFORT].threads


def chosen_level(request):
    """The level the visitor's device last chose, kept in a cookie by search_effort.js."""
    key = request.COOKIES.get(EFFORT_STORAGE_KEY)
    return key if key in EFFORT_BY_KEY else DEFAULT_EFFORT


def level_text(level, standard_seconds=TIME_LIMIT_SECONDS, wakfu=False):
    seconds = standard_seconds * level.scale
    values = {'seconds': seconds, 'minutes': int(math.ceil(seconds / 60.0))}
    if level.key == DEFAULT_EFFORT:
        if wakfu:
            return gettext('One search of up to %(seconds)s s. Enough for most builds.') % values
        from chardata.search_extension import EXTENSION_SECONDS
        values['extra'] = EXTENSION_SECONDS
        return gettext('Up to %(seconds)s seconds. If nobody is waiting, the search may run for '
                       'up to %(extra)s more seconds.') % values
    if level.key == 'max' and wakfu:
        return gettext('One search of up to %(minutes)s min, run one at a time. Mostly useful from '
                       'level 200: below, it usually ends on the same set as a shorter search.') % values
    if level.key == 'max':
        return gettext('One search of up to %(minutes)s min, run one at a time. Often ends on the '
                       'same set as a shorter search: meant for builds whose minimums are very '
                       'hard to reach.') % values
    return gettext('One search of up to %(minutes)s min. These searches run one at a time, so '
                   'yours may wait for its turn.') % values


def effort_context(standard_seconds=TIME_LIMIT_SECONDS, wakfu=False):
    """The search effort slider of the /setup/ page, Standard selected until the page reads the stored choice."""
    levels = [{'key': level.key, 'label': level.label,
               'text': level_text(level, standard_seconds, wakfu), 'index': index}
              for index, level in enumerate(EFFORT_LEVELS)]
    default = [level for level in levels if level['key'] == DEFAULT_EFFORT][0]
    return {'levels': levels, 'default': DEFAULT_EFFORT, 'default_index': default['index'],
            'default_label': default['label'], 'last_index': len(levels) - 1,
            'storage_key': EFFORT_STORAGE_KEY}
