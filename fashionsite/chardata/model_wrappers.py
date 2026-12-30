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

from chardata.translation_util import LOCALIZED_CHARACTER_CLASSES
from chardata.smart_build import ASPECT_TO_NAME, ASPECT_TO_SHORT_NAME

SHORT_NAME_TO_KEY = {v: k for k, v in ASPECT_TO_SHORT_NAME.items()}

def translate_build_name(build_name):
    if not build_name:
        return ''
    
    lookup_key = SHORT_NAME_TO_KEY.get(build_name, build_name.lower())
    if lookup_key in ASPECT_TO_NAME:
        return str(ASPECT_TO_NAME[lookup_key])
    
    if '/' in build_name:
        parts = build_name.split('/')
        translated_parts = []
        for part in parts:
            part = part.strip()
            if part:
                translated_parts.append(translate_build_name(part))
        return '/'.join(translated_parts)
    
    if ' ' in build_name:
        words = build_name.split(' ')
        translated_parts = []
        i = 0
        while i < len(words):
            matched = False
            if i + 1 < len(words):
                two_word = f"{words[i]} {words[i+1]}"
                lookup_key = SHORT_NAME_TO_KEY.get(two_word, two_word.lower())
                if lookup_key in ASPECT_TO_NAME:
                    translated_parts.append(str(ASPECT_TO_NAME[lookup_key]))
                    i += 2
                    matched = True
            
            if not matched:
                lookup_key = SHORT_NAME_TO_KEY.get(words[i], words[i].lower())
                translated_parts.append(str(ASPECT_TO_NAME.get(lookup_key, words[i])))
                i += 1
        
        return ' '.join(translated_parts)

    return build_name


FOCUS_ASPECTS = ('Vit', 'Glass Cannon', 'Dam', 'Heals', 'AP Red', 'MP Red',
                 'Crit', 'Res', 'Leecher', 'PP', 'Pods', 'Traps', 'Summons',
                 'Pushback', 'Non-Crit')


def build_label(char_build):
    if not char_build:
        return str(ASPECT_TO_NAME['balanced'])
    has_focus = any(focus in char_build for focus in FOCUS_ASPECTS)
    translated = translate_build_name(char_build)
    if has_focus:
        return translated
    return '%s %s' % (translated, ASPECT_TO_NAME['balanced'])


def char_build_label(char):
    if char.game_version == 'wakfu':
        from chardata.wakfu_builds import role_label
        return role_label(char)
    return build_label(char.char_build)


def level_of(char):
    if char.game_version == 'wakfu':
        from chardata.wakfu_builds import shown_level
        return shown_level(char)
    return char.level


def class_label(char_class, game_version=None):
    if game_version == 'wakfu':
        from chardata.wakfu_builds import class_label as wakfu_label
        return wakfu_label(char_class)
    return LOCALIZED_CHARACTER_CLASSES.get(char_class, char_class)


class WrappedChar(object):

    def __init__(self, char, inventory_changes=None):
        self.char = char
        self.inventory_changes = inventory_changes

    def gallery_refusal(self):
        from chardata.gallery_visibility import sentence_for
        return sentence_for(self.char, self.inventory_changes)

    def class_string(self):
        if self.char.game_version == 'wakfu':
            return class_label(self.char.char_class, 'wakfu')
        return LOCALIZED_CHARACTER_CLASSES.get(self.char.char_class, '')

    def class_avatar(self):
        from chardata.solution_view import get_class_avatar
        if self.char.game_version == 'wakfu':
            from chardata.wakfu_builds import class_picture
            return class_picture(self.char.char_class)
        return get_class_avatar(self.char)
    
    def build_string(self):
        return char_build_label(self.char)
