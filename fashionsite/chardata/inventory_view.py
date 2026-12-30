# -*- coding: utf-8 -*-

# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Player inventory: folders of owned items, per user and game version."""

import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Count, OuterRef, Subquery
from django.db.models.functions import Coalesce
from django.http import JsonResponse
from django.shortcuts import redirect
from django.utils.translation import gettext as _
from django.utils import translation
from django.views.decorators.http import require_POST

from chardata.forgemagie_data import MAGEABLE_TYPES
from chardata.forgemagie_view import name_with_its_branch
from chardata.image_store import get_image_url
from chardata.inventory_changes import note_change
from chardata.models import InventoryFolder, InventoryItem
from chardata.roll_limits import encyclopedia_ranges, rolls_out_of_reach
# Screenshot reader languages with their Tesseract model names, shared with the text import
from chardata.screenshot_reader import OCR_LANGUAGES, language_options
from chardata.stat_icons import get_stat_icon_path
from chardata.translation_util import localized_stat_name, value_with_label
from chardata.util import safe_int, set_response, version_reverse
from fashionistapulp.dofus_constants import STAT_ORDER
from fashionistapulp.fashion_util import strip_accents
from fashionistapulp.structure import get_structure
from fashionistapulp.translation import get_supported_language
from static_s3.templatetags.static_s3 import static


MAX_FOLDERS_PER_VERSION = 30
MAX_ITEMS_PER_FOLDER = 500

LOCALIZED_UI = {
    'en': {
        'title': 'My Inventory',
        'subtitle': 'The items you own, grouped in folders (one per server, or any custom label).',
        'solver_hint': 'A build can be restricted to one folder on its Options page ("%(option)s").',
        'folders': 'Folders',
        'folder_placeholder': 'Server or folder name',
        'folder_create': 'Create folder',
        'folder_rename': 'Rename folder',
        'folder_name_taken': 'You already have a folder named "%(name)s".',
        'folder_refused': 'The folder "%(name)s" was not created: you already have %(limit)d folders, the limit.',
        'folder_delete': 'Delete folder',
        'folder_delete_confirm': 'Delete this folder and all the items in it?',
        'folders_none': 'No folder yet. Create the first one - use your server name or any custom label.',
        'folders_full': 'Limit of %d folders reached. Delete one to create another.',
        'items_title': 'Items',
        'add_item_label': 'Add an item',
        'add_item_placeholder': 'Type an item name (example: Gelano)',
        'no_results': 'No item found.',
        'item_level': 'Lvl.',
        'remove_item': 'Remove',
        'custom_rolls': 'Saved rolls:',
        'stats_as_listed': 'Stats as listed in the encyclopedia.',
        'no_items': 'This folder is empty. Add items with the search above, from the Smithmagic page, or from a solution.',
        'item_added': 'Added!',
        'edit_rolls': 'Edit rolls',
        'editor_save': 'Save',
        'editor_cancel': 'Cancel',
        'editor_add_stat': 'Add a stat…',
        'ocr_button': 'Add from a screenshot',
        'ocr_hint': 'Paste the image (Ctrl+V) or choose a file - a screenshot of the item tooltip works best. Detected values stay editable before adding.',
        'ocr_whole_build': 'Reading a whole build rather than one item? The text import takes one tooltip screenshot per piece.',
        'ocr_choose': 'Choose an image…',
        'ocr_lang': 'Screenshot language:',
        'ocr_loading': 'Loading the OCR engine…',
        'ocr_reading': 'Reading the screenshot…',
        'ocr_failed': 'Could not read the screenshot.',
        'ocr_pick_item': 'Detected item',
        'ocr_no_item': 'Item not recognized - try the search above instead.',
        'ocr_stats': 'Detected stats',
        'ocr_add': 'Add to this folder',
        'to_forgemagie': 'Open in Smithmagic',
        'text_button': 'Add from text',
        'text_hint': 'Paste the item name and its stats, one per line, or type them. Nothing is downloaded; the item name is sent to this site so we can find it in our catalogue.',
        'text_read': 'Read this text',
        'text_placeholder': 'Item name\n201 Vitality\n15 Strength',
        'ocr_out_of_range': 'Outside the encyclopedia range ({min} to {max}). Check this value.',
        'rolls_out_of_reach': 'Not accepted here: {limits}.',
        'roll_limit': '{name}, above {max}',
    },
    'fr': {
        'title': 'Mon Inventaire',
        'subtitle': 'Les objets que tu possèdes, regroupés en dossiers (un par serveur, ou un nom personnalisé).',
        'solver_hint': 'Un build peut être restreint à un dossier depuis sa page Options (« %(option)s »).',
        'folders': 'Dossiers',
        'folder_placeholder': 'Nom du serveur ou du dossier',
        'folder_create': 'Créer le dossier',
        'folder_rename': 'Renommer le dossier',
        'folder_name_taken': 'Tu as déjà un dossier nommé « %(name)s ».',
        'folder_refused': 'Le dossier « %(name)s » n’a pas été créé : tu as déjà %(limit)d dossiers, c’est la limite.',
        'folder_delete': 'Supprimer le dossier',
        'folder_delete_confirm': 'Supprimer ce dossier et tous les objets qu’il contient ?',
        'folders_none': 'Aucun dossier pour l’instant. Crée le premier - utilise le nom de ton serveur ou un nom personnalisé.',
        'folders_full': 'Limite de %d dossiers atteinte. Supprimes-en un pour en créer un autre.',
        'items_title': 'Objets',
        'add_item_label': 'Ajouter un objet',
        'add_item_placeholder': 'Tape un nom d’objet (exemple : Gelano)',
        'no_results': 'Aucun objet trouvé.',
        'item_level': 'Niv.',
        'remove_item': 'Retirer',
        'custom_rolls': 'Jets enregistrés :',
        'stats_as_listed': 'Stats telles que listées dans l’encyclopédie.',
        'no_items': 'Ce dossier est vide. Ajoute des objets via la recherche ci-dessus, depuis la page Forgemagie, ou depuis une solution.',
        'item_added': 'Ajouté !',
        'edit_rolls': 'Modifier les jets',
        'editor_save': 'Enregistrer',
        'editor_cancel': 'Annuler',
        'editor_add_stat': 'Ajouter une stat…',
        'ocr_button': 'Ajouter depuis une capture d’écran',
        'ocr_hint': 'Colle l’image (Ctrl+V) ou choisis un fichier - une capture de l’infobulle de l’objet marche le mieux. Les valeurs détectées restent modifiables avant l’ajout.',
        'ocr_whole_build': 'Tu lis un build entier plutôt qu’un objet ? L’import de texte prend une capture d’infobulle par pièce.',
        'ocr_choose': 'Choisir une image…',
        'ocr_lang': 'Langue de la capture :',
        'ocr_loading': 'Chargement du moteur OCR…',
        'ocr_reading': 'Lecture de la capture…',
        'ocr_failed': 'Impossible de lire la capture.',
        'ocr_pick_item': 'Objet détecté',
        'ocr_no_item': 'Objet non reconnu - utilise plutôt la recherche ci-dessus.',
        'ocr_stats': 'Stats détectées',
        'ocr_add': 'Ajouter dans ce dossier',
        'to_forgemagie': 'Ouvrir en forgemagie',
        'text_button': 'Ajouter depuis du texte',
        'text_hint': 'Colle le nom de l’objet et ses stats, une par ligne, ou tape-les. Rien n’est téléchargé ; le nom de l’objet est envoyé à ce site pour le retrouver dans notre catalogue.',
        'text_read': 'Lire ce texte',
        'text_placeholder': 'Nom de l’objet\n201 Vitalité\n15 Force',
        'ocr_out_of_range': 'Hors de la fourchette d’encyclopédie ({min} à {max}). Vérifie cette valeur.',
        'rolls_out_of_reach': 'Non accepté ici : {limits}.',
        'roll_limit': '{name}, au-dessus de {max}',
    },
    'es': {
        'title': 'Mi Inventario',
        'subtitle': 'Los objetos que posees, agrupados en carpetas (una por servidor, o un nombre personalizado).',
        'solver_hint': 'Un build puede restringirse a una carpeta desde su página de Opciones («%(option)s»).',
        'folders': 'Carpetas',
        'folder_placeholder': 'Nombre del servidor o de la carpeta',
        'folder_create': 'Crear carpeta',
        'folder_rename': 'Renombrar carpeta',
        'folder_name_taken': 'Ya tienes una carpeta llamada «%(name)s».',
        'folder_refused': 'La carpeta «%(name)s» no se ha creado: ya tienes %(limit)d carpetas, el límite.',
        'folder_delete': 'Eliminar carpeta',
        'folder_delete_confirm': '¿Eliminar esta carpeta y todos los objetos que contiene?',
        'folders_none': 'Todavía no hay carpetas. Crea la primera - usa el nombre de tu servidor o un nombre personalizado.',
        'folders_full': 'Has llegado al límite de %d carpetas. Elimina una para crear otra.',
        'items_title': 'Objetos',
        'add_item_label': 'Añadir un objeto',
        'add_item_placeholder': 'Escribe el nombre de un objeto (ejemplo: Gelanillo)',
        'no_results': 'No se encontró ningún objeto.',
        'item_level': 'Niv.',
        'remove_item': 'Quitar',
        'custom_rolls': 'Tiradas guardadas:',
        'stats_as_listed': 'Características tal como aparecen en la enciclopedia.',
        'no_items': 'Esta carpeta está vacía. Añade objetos con la búsqueda de arriba, desde la página de Forjamagia o desde una solución.',
        'item_added': '¡Añadido!',
        'edit_rolls': 'Editar tiradas',
        'editor_save': 'Guardar',
        'editor_cancel': 'Cancelar',
        'editor_add_stat': 'Añadir una característica…',
        'ocr_button': 'Añadir desde una captura de pantalla',
        'ocr_hint': 'Pega la imagen (Ctrl+V) o elige un archivo - una captura de la descripción del objeto funciona mejor. Los valores detectados se pueden editar antes de añadir.',
        'ocr_whole_build': '¿Lees un build entero y no un solo objeto? La importación de texto acepta una captura de descripción por pieza.',
        'ocr_choose': 'Elegir una imagen…',
        'ocr_lang': 'Idioma de la captura:',
        'ocr_loading': 'Cargando el motor OCR…',
        'ocr_reading': 'Leyendo la captura…',
        'ocr_failed': 'No se pudo leer la captura.',
        'ocr_pick_item': 'Objeto detectado',
        'ocr_no_item': 'Objeto no reconocido - usa la búsqueda de arriba.',
        'ocr_stats': 'Características detectadas',
        'ocr_add': 'Añadir a esta carpeta',
        'to_forgemagie': 'Abrir en forjamagia',
        'text_button': 'Añadir desde texto',
        'text_hint': 'Pega el nombre del objeto y sus características, una por línea, o escríbelas. No se descarga nada; el nombre del objeto se envía a este sitio para localizarlo en nuestro catálogo.',
        'text_read': 'Leer este texto',
        'text_placeholder': 'Nombre del objeto\n201 Vitalidad\n15 Fuerza',
        'ocr_out_of_range': 'Fuera del rango de la enciclopedia ({min} a {max}). Comprueba este valor.',
        'rolls_out_of_reach': 'No se acepta aquí: {limits}.',
        'roll_limit': '{name}, por encima de {max}',
    },
    'pt': {
        'title': 'Meu Inventário',
        'subtitle': 'Os itens que você possui, agrupados em pastas (uma por servidor, ou um nome personalizado).',
        'solver_hint': 'Um build pode ser restrito a uma pasta na página de Opções ("%(option)s").',
        'folders': 'Pastas',
        'folder_placeholder': 'Nome do servidor ou da pasta',
        'folder_create': 'Criar pasta',
        'folder_rename': 'Renomear pasta',
        'folder_name_taken': 'Você já tem uma pasta chamada "%(name)s".',
        'folder_refused': 'A pasta "%(name)s" não foi criada: você já tem %(limit)d pastas, o limite.',
        'folder_delete': 'Excluir pasta',
        'folder_delete_confirm': 'Excluir esta pasta e todos os itens dela?',
        'folders_none': 'Nenhuma pasta ainda. Crie a primeira - use o nome do seu servidor ou um nome personalizado.',
        'folders_full': 'Limite de %d pastas atingido. Exclua uma para criar outra.',
        'items_title': 'Itens',
        'add_item_label': 'Adicionar um item',
        'add_item_placeholder': 'Digite o nome de um item (exemplo: Gelanel)',
        'no_results': 'Nenhum item encontrado.',
        'item_level': 'Nv.',
        'remove_item': 'Remover',
        'custom_rolls': 'Rolagens salvas:',
        'stats_as_listed': 'Atributos como listados na enciclopédia.',
        'no_items': 'Esta pasta está vazia. Adicione itens pela busca acima, pela página de Forjamagia ou por uma solução.',
        'item_added': 'Adicionado!',
        'edit_rolls': 'Editar rolagens',
        'editor_save': 'Salvar',
        'editor_cancel': 'Cancelar',
        'editor_add_stat': 'Adicionar um atributo…',
        'ocr_button': 'Adicionar a partir de uma captura de tela',
        'ocr_hint': 'Cole a imagem (Ctrl+V) ou escolha um arquivo - uma captura da janela do item funciona melhor. Os valores detectados podem ser editados antes de adicionar.',
        'ocr_whole_build': 'Lendo um build inteiro e não um item só? A importação de texto aceita uma captura da descrição por peça.',
        'ocr_choose': 'Escolher uma imagem…',
        'ocr_lang': 'Idioma da captura:',
        'ocr_loading': 'Carregando o mecanismo de OCR…',
        'ocr_reading': 'Lendo a captura…',
        'ocr_failed': 'Não foi possível ler a captura.',
        'ocr_pick_item': 'Item detectado',
        'ocr_no_item': 'Item não reconhecido - use a busca acima.',
        'ocr_stats': 'Atributos detectados',
        'ocr_add': 'Adicionar a esta pasta',
        'to_forgemagie': 'Abrir na forjamagia',
        'text_button': 'Adicionar a partir de texto',
        'text_hint': 'Cole o nome do item e os seus atributos, um por linha, ou escreva-os. Nada é baixado; o nome do item é enviado a este site para o encontrarmos no nosso catálogo.',
        'text_read': 'Ler este texto',
        'text_placeholder': 'Nome do item\n201 Vitalidade\n15 Força',
        'ocr_out_of_range': 'Fora do intervalo da enciclopédia ({min} a {max}). Verifique este valor.',
        'rolls_out_of_reach': 'Não aceito aqui: {limits}.',
        'roll_limit': '{name}, acima de {max}',
    },
    'de': {
        'title': 'Mein Inventar',
        'subtitle': 'Die Gegenstände, die du besitzt, in Ordnern gruppiert (einer pro Server oder ein eigener Name).',
        'solver_hint': 'Ein Build kann auf seiner Optionen-Seite auf einen Ordner beschränkt werden ("%(option)s").',
        'folders': 'Ordner',
        'folder_placeholder': 'Server- oder Ordnername',
        'folder_create': 'Ordner erstellen',
        'folder_rename': 'Ordner umbenennen',
        'folder_name_taken': 'Du hast schon einen Ordner namens "%(name)s".',
        'folder_refused': 'Der Ordner "%(name)s" wurde nicht erstellt: Du hast schon %(limit)d Ordner, das ist die Grenze.',
        'folder_delete': 'Ordner löschen',
        'folder_delete_confirm': 'Diesen Ordner und alle Gegenstände darin löschen?',
        'folders_none': 'Noch kein Ordner. Erstelle den ersten - mit deinem Servernamen oder einem eigenen Namen.',
        'folders_full': 'Grenze von %d Ordnern erreicht. Lösche einen, um einen neuen zu erstellen.',
        'items_title': 'Gegenstände',
        'add_item_label': 'Gegenstand hinzufügen',
        'add_item_placeholder': 'Gegenstandsname eingeben (Beispiel: Gelano)',
        'no_results': 'Kein Gegenstand gefunden.',
        'item_level': 'St.',
        'remove_item': 'Entfernen',
        'custom_rolls': 'Gespeicherte Würfe:',
        'stats_as_listed': 'Werte wie in der Enzyklopädie gelistet.',
        'no_items': 'Dieser Ordner ist leer. Füge Gegenstände über die Suche oben, die Schmiedmagie-Seite oder eine Lösung hinzu.',
        'item_added': 'Hinzugefügt!',
        'edit_rolls': 'Würfe bearbeiten',
        'editor_save': 'Speichern',
        'editor_cancel': 'Abbrechen',
        'editor_add_stat': 'Wert hinzufügen…',
        'ocr_button': 'Aus einem Screenshot hinzufügen',
        'ocr_hint': 'Füge das Bild ein (Strg+V) oder wähle eine Datei - ein Screenshot des Gegenstand-Tooltips funktioniert am besten. Erkannte Werte bleiben vor dem Hinzufügen bearbeitbar.',
        'ocr_whole_build': 'Einen ganzen Build statt eines Gegenstands lesen? Der Textimport nimmt einen Tooltip-Screenshot pro Teil.',
        'ocr_choose': 'Bild auswählen…',
        'ocr_lang': 'Sprache des Screenshots:',
        'ocr_loading': 'OCR-Engine wird geladen…',
        'ocr_reading': 'Screenshot wird gelesen…',
        'ocr_failed': 'Screenshot konnte nicht gelesen werden.',
        'ocr_pick_item': 'Erkannter Gegenstand',
        'ocr_no_item': 'Gegenstand nicht erkannt - nutze stattdessen die Suche oben.',
        'ocr_stats': 'Erkannte Werte',
        'ocr_add': 'In diesen Ordner hinzufügen',
        'to_forgemagie': 'In der Schmiedmagie öffnen',
        'text_button': 'Aus Text hinzufügen',
        'text_hint': 'Füge den Namen des Gegenstands und seine Werte ein, einen pro Zeile, oder tippe sie ab. Es wird nichts heruntergeladen; der Name des Gegenstands wird an diese Seite geschickt, damit wir ihn in unserem Katalog finden.',
        'text_read': 'Diesen Text lesen',
        'text_placeholder': 'Name des Gegenstands\n201 Vitalität\n15 Stärke',
        'ocr_out_of_range': 'Außerhalb der Enzyklopädie-Spanne ({min} bis {max}). Bitte prüfen.',
        'rolls_out_of_reach': 'Hier nicht angenommen: {limits}.',
        'roll_limit': '{name}, über {max}',
    },
}


def _ui_text():
    language = get_supported_language()
    if language not in LOCALIZED_UI:
        language = 'en'
    text = LOCALIZED_UI[language]
    return dict(text, solver_hint=text['solver_hint'] % {'option': _('Only items from my inventory')},
                folders_full=text['folders_full'] % MAX_FOLDERS_PER_VERSION)


def _localized_label(label, language):
    if not label:
        return ''
    with translation.override(language):
        return localized_stat_name(label)


def _get_stat_icon_url(stat_key):
    icon_path = get_stat_icon_path(stat_key)
    if icon_path is None:
        return None
    return static(icon_path)


def get_user_folders(user, game_version):
    return (InventoryFolder.objects
            .filter(user=user, game_version=game_version)
            .order_by('name'))


def parse_custom_stats(raw, structure, require_object=False):
    """Validate a {stat_key: value} JSON map; unknown keys / junk dropped."""
    try:
        data = json.loads(raw) if raw else None
    except (TypeError, ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        return None if require_object else {}
    cleaned = {}
    for key, value in list(data.items())[:60]:
        if structure.get_stat_by_key(str(key)) is None:
            continue
        try:
            value = int(value)
        except (TypeError, ValueError, OverflowError):
            continue
        cleaned[str(key)] = max(-9999, min(99999, value))
    return cleaned


def _custom_stat_lines(structure, item, custom_stats, language):
    """Display lines for saved rolls, colored against the encyclopedia value."""
    base = {}
    if item is not None:
        for stat_id, stat_value in item.stats:
            stat = structure.get_stat_by_id(stat_id)
            if stat is not None:
                base[stat.key] = base.get(stat.key, 0) + stat_value
    lines = []
    for key, value in sorted(custom_stats.items(),
                             key=lambda pair: STAT_ORDER.get(pair[0], 9999)):
        stat = structure.get_stat_by_key(key)
        if stat is None:
            continue
        base_value = int(round(base.get(key, 0)))
        lines.append({
            'text': value_with_label(value, _localized_label(stat.name, language)),
            'icon_url': _get_stat_icon_url(key),
            'over': value > base_value,
            'under': value < base_value,
        })
    return lines


def _editor_rows(structure, item, custom_stats, language):
    """Editable lines: the item's encyclopedia stats plus any saved extra keys (exos)."""
    base = {}
    for stat_id, stat_value in item.stats:
        stat = structure.get_stat_by_id(stat_id)
        if stat is not None:
            base[stat.key] = base.get(stat.key, 0) + stat_value
    keys = set(base)
    keys.update(key for key in custom_stats
                if structure.get_stat_by_key(key) is not None)
    ranges = encyclopedia_ranges(structure, item)
    rows = []
    for key in sorted(keys, key=lambda current: STAT_ORDER.get(current, 9999)):
        stat = structure.get_stat_by_key(key)
        base_value = int(round(base.get(key, 0)))
        rows.append({
            'key': key,
            'name': _localized_label(stat.name, language),
            'icon': _get_stat_icon_url(key),
            'base': base_value,
            'value': custom_stats.get(key, base_value),
            'low': ranges[key][0] if key in ranges else None,
            'high': ranges[key][1] if key in ranges else None,
        })
    return rows


# In-game tooltips abbreviate stat words ("Dmg Neutre", "% Rés. Terre").
_OCR_ABBREVIATIONS = {
    'fr': [('dommages', 'dmg'), ('dommage', 'dmg'), ('resistance', 'res')],
    'en': [('damage', 'dmg'), ('resistance', 'res'), ('resist', 'res')],
    'es': [('danos', 'dmg'), ('dano', 'dmg'), ('resistencia', 'res')],
    'pt': [('danos', 'dmg'), ('dano', 'dmg'), ('resistencia', 'res')],
    'de': [('schaden', 'dmg'), ('resistenz', 'res')],
}

# Tooltip labels with no derivable mapping from our stat names ("% Critique"
# vs "Coups Critiques").
_OCR_MANUAL_ALIASES = {
    'fr': {'critique': 'ch', 'soin': 'heals', 'po': 'range'},
    'en': {'critical': 'ch', 'heal': 'heals'},
    'es': {'critico': 'ch', 'curacion': 'heals'},
    'pt': {'critico': 'ch', 'cura': 'heals',
           # Names our copied texts used to carry
           '% danos corpo a corpo': 'permedam', '% danos distancia': 'perrandam',
           '% danos feiticos': 'perspedam', '% danos armas': 'perweadam'},
    'de': {'kritisch': 'ch', 'heilung': 'heals'},
}


def _ocr_normalize(value):
    """Server twin of the page's JS normalizer."""
    value = strip_accents(value).lower()
    for char in ".'’":
        value = value.replace(char, ' ')
    return ' '.join(value.split())


def _ocr_name_variants(normalized, lang):
    variants = {normalized}
    for old, new in _OCR_ABBREVIATIONS.get(lang, []):
        variants.update(v.replace(old, new) for v in list(variants) if old in v)
    # Singular forms ("invocations" -> "invocation").
    for variant in list(variants):
        singular = ' '.join(word[:-1] if len(word) > 3 and word.endswith('s')
                            else word for word in variant.split(' '))
        variants.add(singular)
    return variants


def _ocr_stat_lexicon(structure):
    """{lang: {normalized stat name: stat key}}, to map OCR'd lines and guess the screenshot's language."""
    lexicon = {}
    for lang, _tess in OCR_LANGUAGES:
        names = []
        for stat in structure.get_stats_list():
            if stat.key == 'hp' or stat.key.startswith('pvp'):
                continue
            with translation.override(lang):
                words = [_(stat.name), localized_stat_name(stat.name, structure.game_version)]
            names.extend((_ocr_normalize(word), stat.key) for word in words if word)

        entries = {}
        for normalized, key in names:
            entries[normalized] = key
        for normalized, key in names:
            sources = {normalized}
            if normalized.startswith('% '):
                sources.add(normalized[2:])
            for source in sources:
                for variant in _ocr_name_variants(source, lang):
                    entries.setdefault(variant, key)
        for alias, key in _OCR_MANUAL_ALIASES.get(lang, {}).items():
            entries.setdefault(alias, key)
        lexicon[lang] = entries
    return lexicon


def _addable_stat_options(structure, language):
    options = []
    for stat in structure.get_stats_list():
        if stat.key == 'hp' or stat.key.startswith('pvp'):
            continue
        options.append({
            'key': stat.key,
            'name': _localized_label(stat.name, language),
            'icon': _get_stat_icon_url(stat.key),
        })
    options.sort(key=lambda entry: STAT_ORDER.get(entry['key'], 9999))
    return options


def refused_rolls_text(structure, limits):
    t = _ui_text()
    language = get_supported_language()
    named = [t['roll_limit'].format(
        name=_localized_label(structure.get_stat_by_key(key).name, language), max=limits[key])
        for key in sorted(limits, key=lambda key: STAT_ORDER.get(key, 9999))]
    return t['rolls_out_of_reach'].format(limits='; '.join(named))


def refused_roll_template():
    """refused_rolls_text of one roll, its {name} and {max} left for the page to fill."""
    t = _ui_text()
    return t['rolls_out_of_reach'].format(limits=t['roll_limit'])


def _refused_rolls(structure, limits):
    return JsonResponse({
        'ok': False, 'error': 'rolls', 'limits': limits,
        'message': refused_rolls_text(structure, limits),
    }, status=400)


def _counted_folders(user, game_version):
    held = (InventoryItem.objects.filter(folder=OuterRef('pk')).order_by()
            .values('folder').annotate(held=Count('id')).values('held'))
    return get_user_folders(user, game_version).annotate(
        item_count=Coalesce(Subquery(held), 0))


def _folder_payload(folders):
    return [{'id': folder.id, 'name': folder.name,
             'count': folder.item_count} for folder in folders]


@login_required
def inventory(request):
    game_version = getattr(request, 'game_version', 'dofus3')
    structure = get_structure(game_version)
    language = get_supported_language()
    t = _ui_text()

    folders = list(_counted_folders(request.user, game_version))
    selected_id = safe_int(request.GET.get('folder'), None)
    selected = None
    for folder in folders:
        if folder.id == selected_id:
            selected = folder
            break
    if selected is None and folders:
        selected = folders[0]

    items = []
    editor_data = {}
    if selected is not None:
        for row in selected.items.order_by('-added_time'):
            item = structure.get_item_by_id(row.item_id)
            custom_stats = parse_custom_stats(row.custom_stats, structure)
            if item is None:
                items.append({
                    'id': row.id,
                    'name': _('Unknown item #%(id)s') % {'id': row.item_id},
                    'level': '',
                    'type_name': '',
                    'image_url': '',
                    'custom_lines': [],
                    'missing': True,
                })
                continue
            type_name = structure.get_type_name_by_id(item.type)
            items.append({
                'id': row.id,
                'name': name_with_its_branch(structure, item, language),
                'level': item.level,
                'type_name': _localized_label(type_name, language),
                'image_url': static(get_image_url(type_name, item.name)),
                'custom_lines': _custom_stat_lines(structure, item, custom_stats, language),
                'mageable': type_name in MAGEABLE_TYPES,
                'missing': False,
            })
            editor_data[str(row.id)] = {
                'rows': _editor_rows(structure, item, custom_stats, language),
            }

    return set_response(request, 'chardata/inventory.html', {
        'request': request,
        'char_id': 0,
        't': t,
        'folders': [{'id': folder.id, 'name': folder.name,
                     'count': folder.item_count,
                     'selected': selected is not None and folder.id == selected.id}
                    for folder in folders],
        'folders_full': len(folders) >= MAX_FOLDERS_PER_VERSION,
        'selected_folder': selected,
        'inventory_items': items,
        'items_count': len(items),
        'editor_data': editor_data,
        'stat_options': _addable_stat_options(structure, language),
        'ocr_lexicon': _ocr_stat_lexicon(structure),
        'ocr_languages': language_options(language),
        'search_url': version_reverse(request, 'forgemagie_items'),
        'add_url': version_reverse(request, 'inventory_add'),
        'remove_url': version_reverse(request, 'inventory_remove'),
        'update_url': version_reverse(request, 'inventory_update'),
    })


@login_required
def inventory_folders(request):
    """JSON folder list for the current game version."""
    game_version = getattr(request, 'game_version', 'dofus3')
    folders = _counted_folders(request.user, game_version)
    return JsonResponse({'folders': _folder_payload(folders)})


def _folder_name(raw):
    return (raw or '').strip()[:50]


def _create_folder(user, game_version, name):
    name = _folder_name(name)
    if not name:
        return None
    if (InventoryFolder.objects
            .filter(user=user, game_version=game_version).count()
            >= MAX_FOLDERS_PER_VERSION):
        return None
    folder, _created = InventoryFolder.objects.get_or_create(
        user=user, game_version=game_version, name=name)
    return folder


@login_required
@require_POST
def inventory_folder_add(request):
    game_version = getattr(request, 'game_version', 'dofus3')
    folder = _create_folder(request.user, game_version,
                            request.POST.get('name'))
    if request.POST.get('json'):
        if folder is None:
            return JsonResponse({'ok': False}, status=400)
        return JsonResponse({'ok': True, 'folder': {
            'id': folder.id, 'name': folder.name,
            'count': folder.items.count()}})
    url = version_reverse(request, 'inventory')
    if folder is not None:
        url = '%s?folder=%d' % (url, folder.id)
    elif _folder_name(request.POST.get('name')):
        messages.warning(request, _ui_text()['folder_refused'] % {
            'name': _folder_name(request.POST.get('name')), 'limit': MAX_FOLDERS_PER_VERSION})
    return redirect(url)


@login_required
@require_POST
def inventory_folder_rename(request):
    folder = InventoryFolder.objects.filter(
        id=safe_int(request.POST.get('folder_id'), None), user=request.user,
        game_version=getattr(request, 'game_version', 'dofus3')).first()
    url = version_reverse(request, 'inventory')
    if folder is None:
        return redirect(url)
    name = _folder_name(request.POST.get('name'))
    if name:
        try:
            with transaction.atomic():
                InventoryFolder.objects.filter(pk=folder.pk).update(name=name)
        except IntegrityError:
            messages.warning(request, _ui_text()['folder_name_taken'] % {'name': name})
    return redirect('%s?folder=%d' % (url, folder.id))


@login_required
@require_POST
def inventory_folder_delete(request):
    game_version = getattr(request, 'game_version', 'dofus3')
    folder_id = safe_int(request.POST.get('folder_id'), None)
    if folder_id is not None:
        with transaction.atomic():
            for folder in InventoryFolder.objects.select_for_update().filter(
                    id=folder_id, user=request.user, game_version=game_version):
                folder.delete()
        note_change(request.user, game_version)
    return redirect(version_reverse(request, 'inventory'))


@login_required
@require_POST
def inventory_add(request):
    """Add one owned item to a folder, with optional stats JSON of its real rolls."""
    game_version = getattr(request, 'game_version', 'dofus3')
    structure = get_structure(game_version)

    item_id = safe_int(request.POST.get('item_id'), None)
    item = structure.get_item_by_id(item_id) if item_id is not None else None
    if item is None:
        return JsonResponse({'ok': False, 'error': 'item'}, status=400)
    custom_stats = parse_custom_stats(request.POST.get('stats'), structure)
    out_of_reach = rolls_out_of_reach(structure, item, custom_stats)
    if out_of_reach:
        return _refused_rolls(structure, out_of_reach)

    folder = None
    folder_id = safe_int(request.POST.get('folder_id'), None)
    if folder_id is not None:
        folder = InventoryFolder.objects.filter(
            id=folder_id, user=request.user, game_version=game_version).first()
    if folder is None and request.POST.get('new_folder_name'):
        folder = _create_folder(request.user, game_version,
                                request.POST.get('new_folder_name'))
    if folder is None:
        return JsonResponse({'ok': False, 'error': 'folder'}, status=400)

    if folder.items.count() >= MAX_ITEMS_PER_FOLDER:
        return JsonResponse({'ok': False, 'error': 'full'}, status=400)

    try:
        with transaction.atomic():
            InventoryItem.objects.create(
                folder=folder,
                item_id=item.id,
                custom_stats=json.dumps(custom_stats) if custom_stats else '')
    except IntegrityError:
        return JsonResponse({'ok': False, 'error': 'folder'}, status=400)
    note_change(request.user, game_version)

    return JsonResponse({'ok': True, 'folder_id': folder.id,
                         'count': folder.items.count()})


@login_required
@require_POST
def inventory_update(request):
    """Replace an owned item's saved rolls with the posted snapshot."""
    inv_id = safe_int(request.POST.get('id'), None)
    row = (InventoryItem.objects
           .filter(id=inv_id, folder__user=request.user,
                   folder__game_version=getattr(request, 'game_version', 'dofus3'))
           .select_related('folder').first())
    if row is None:
        return JsonResponse({'ok': False}, status=400)
    structure = get_structure(row.folder.game_version)
    custom_stats = parse_custom_stats(request.POST.get('stats'), structure, require_object=True)
    if custom_stats is None:
        return JsonResponse({'ok': False}, status=400)
    item = structure.get_item_by_id(row.item_id)
    out_of_reach = item is not None and rolls_out_of_reach(
        structure, item, custom_stats, parse_custom_stats(row.custom_stats, structure))
    if out_of_reach:
        return _refused_rolls(structure, out_of_reach)
    saved = InventoryItem.objects.filter(pk=row.pk, folder_id=row.folder_id).update(
        custom_stats=json.dumps(custom_stats) if custom_stats else '')
    if not saved:
        return JsonResponse({'ok': False}, status=400)
    note_change(request.user, row.folder.game_version)
    return JsonResponse({'ok': True})


@login_required
@require_POST
def inventory_remove(request):
    inv_id = safe_int(request.POST.get('id'), None)
    if inv_id is not None:
        InventoryItem.objects.filter(
            id=inv_id, folder__user=request.user,
            folder__game_version=getattr(request, 'game_version', 'dofus3')).delete()
        note_change(request.user, getattr(request, 'game_version', 'dofus3'))
    return JsonResponse({'ok': True})
