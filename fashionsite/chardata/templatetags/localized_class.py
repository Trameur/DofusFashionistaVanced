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

"""Translate class names for display. Char.char_class and data-build-cls stay in English."""

from django import template

from chardata.model_wrappers import class_label, level_of
from chardata.translation_util import LOCALIZED_CHARACTER_CLASSES

register = template.Library()


@register.filter
def localized_class(char_class):
    return LOCALIZED_CHARACTER_CLASSES.get(char_class, char_class)


@register.filter
def class_in_game(char_class, game_version):
    return class_label(char_class, game_version)


@register.filter
def build_level(char):
    return level_of(char)
