# -*- coding: utf-8 -*-
"""Format weapon costs, critical rates and hits for the encyclopedia and picker."""
from django.utils.translation import gettext as _
from fashionistapulp.game_versions import main_game

# Retro and Touch weapon heals have no element.
_ELEMENTLESS_HEAL_BY_VERSION = {'dofus3': False, 'beta': False, 'dofus2': False,
                                'touch': True, 'retro': True}
_ZERO_CRIT_HIDDEN_BY_VERSION = {'dofus3': True, 'beta': True, 'dofus2': True,
                                'touch': True, 'retro': False}
_ELEMENTLESS_HEAL_BY_VERSION['touchbeta'] = _ELEMENTLESS_HEAL_BY_VERSION['touch']
_ELEMENTLESS_HEAL_BY_VERSION['retrobeta'] = _ELEMENTLESS_HEAL_BY_VERSION['retro']
_ZERO_CRIT_HIDDEN_BY_VERSION['touchbeta'] = _ZERO_CRIT_HIDDEN_BY_VERSION['touch']
_ZERO_CRIT_HIDDEN_BY_VERSION['retrobeta'] = _ZERO_CRIT_HIDDEN_BY_VERSION['retro']
_ELEMENTLESS_HEAL_VERSIONS = {version for version, elementless
                              in _ELEMENTLESS_HEAL_BY_VERSION.items() if elementless}


def format_weapon_header(game_version, weapon_type, ap, crit_chance, crit_bonus):
    """Retro stores critical rates as X for a 1/X chance. Its data uses -1 for no crit."""
    retro = main_game(game_version) == 'retro'
    values = {'weapon_type': weapon_type, 'AP': ap,
              'crit_chance': crit_chance, 'crit_bonus': crit_bonus}

    has_crit = (crit_chance is not None and crit_bonus is not None
                and not (retro and (crit_chance <= 0 or weapon_type is None))
                and not (_ZERO_CRIT_HIDDEN_BY_VERSION.get(game_version, False)
                         and crit_chance == 0))
    if ap is None:
        segments = []
        if weapon_type is not None:
            segments.append('(%(weapon_type)s)' % values)
        if has_crit:
            segments.append(
                _('CH: 1/%(crit_chance)d (+%(crit_bonus)d)') % values if retro
                else _('CH: %(crit_chance)d%% (+%(crit_bonus)d)') % values)
        return ' '.join(segments)
    if not has_crit:
        if weapon_type is None:
            return _('AP: %(AP)d') % values
        return _('(%(weapon_type)s) AP: %(AP)d') % values

    if retro:
        return _('(%(weapon_type)s) AP: %(AP)d / CH: 1/%(crit_chance)d (+%(crit_bonus)d)') % values
    if weapon_type is None:
        return _('AP: %(AP)d / CH: %(crit_chance)d%% (+%(crit_bonus)d)') % values
    return _('(%(weapon_type)s) AP: %(AP)d / CH: %(crit_chance)d%% (+%(crit_bonus)d)') % values


def format_heal_hit(game_version, min_dam, max_dam, element, localized_elements):
    values = {'min': min_dam, 'max': max_dam}
    if main_game(game_version) in _ELEMENTLESS_HEAL_VERSIONS or element not in localized_elements:
        return _('%(min)d to %(max)d (HP restored)') % values
    values['element'] = localized_elements[element]
    return _('%(min)d to %(max)d %(element)s heals') % values


def format_weapon_hit(game_version, hit, localized_elements):
    element = getattr(hit, 'element', None)
    lo, hi = hit.min_dam, hit.max_dam
    span = {'min': lo, 'max': hi}
    flat = lo == hi

    if hit.steals:
        return _('%(min)d to %(max)d (%(element)s steal)') % {
            'min': lo, 'max': hi,
            'element': localized_elements.get(element, element)}
    if hit.heals:
        return format_heal_hit(game_version, lo, hi, element, localized_elements)
    if element == 'pushes':
        return (_('Pushes %(cells)d cells') % {'cells': lo} if flat
                else _('Pushes %(min)d to %(max)d cells') % span)
    if element == 'attracts':
        return (_('Attracts %(cells)d cells') % {'cells': lo} if flat
                else _('Attracts %(min)d to %(max)d cells') % span)
    if element == 'advances':
        return (_('Advances %(cells)d cells') % {'cells': lo} if flat
                else _('Advances %(min)d to %(max)d cells') % span)
    if element == 'steals':
        return (_('Steals %(kamas)d kamas') % {'kamas': lo} if flat
                else _('Steals %(min)d to %(max)d kamas') % span)
    if element == 'steals_mp':
        return (_('Steals %(mp)d MP') % {'mp': lo} if flat
                else _('Steals %(min)d to %(max)d MP') % span)
    if element == 'removes_ap':
        return (_('Removes %(ap)d AP') % {'ap': lo} if flat
                else _('Removes %(min)d to %(max)d AP') % span)
    if element == 'removes_mp':
        return (_('Removes %(mp)d MP') % {'mp': lo} if flat
                else _('Removes %(min)d to %(max)d MP') % span)
    return _('%(min)d to %(max)d (%(element)s)') % {
        'min': lo, 'max': hi,
        'element': localized_elements.get(element, element)}
