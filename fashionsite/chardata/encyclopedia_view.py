from collections import Counter, defaultdict
import json
import logging
import re
import sqlite3

from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.conf import settings
from django.db.models import Count, Max
from django.shortcuts import redirect
from django.utils.formats import number_format
from django.utils.translation import get_language, gettext as _, ngettext
from django.utils import translation

from chardata.context_processors import ACTIVE_GAME_VERSIONS, listed_game_versions
from chardata.monster_damage import add_damage_lines, per_grade
from chardata.pagination import pagination_items
from chardata.retired_sets import retired_set_name
from chardata.image_store import get_image_url, _static_exists, list_static_dir
from chardata.official_site import (
    get_item_link, get_monster_link, get_resource_link, get_set_link)
from chardata.spell_tips import spell_tip_for
from chardata.stat_icons import get_stat_icon_path
from chardata.util import safe_int, set_response, version_reverse
from chardata.util import shared_build_path
from fashionistapulp.dofus_constants import STAT_ORDER, type_names_for
from fashionistapulp.fashionista_config import get_items_db_path
from fashionistapulp.fashion_util import is_same_item_name, strip_accents
from fashionistapulp.game_versions import get_game_version, version_keys
from fashionistapulp.item_flags import flag_lines
from fashionistapulp.modelresult import sets_equipped_text, wisdom_per_ap_mp_dodge_point
from fashionistapulp.spell_text import fold_spell_blocks
from fashionistapulp.structure import get_structure
from fashionistapulp.translation import SUPPORTED_LANGUAGES, get_supported_language

from chardata.url_language import (build_alternate_urls,
                                   language_from_stale_slug,
                                   reader_language,
                                   mark_varies_on_cookie,
                                   redirect_target_for_user,
                                   redirect_to_own_address)
from chardata.stat_range import format_stat_range, get_stat_range
from chardata.weapon_header import format_weapon_header, format_weapon_hit
from chardata.translation_util import (localized_stat_name, stat_label_for_count,
                                       LOCALIZED_ELEMENTS, LOCALIZED_WEAPON_TYPES)
from chardata.wear_conditions import a_new_build_can_wear, condition_texts
from static_s3.templatetags.static_s3 import static


LOCALIZED_UI = {
    'en': {
        'title': 'Encyclopedia',
        'subtitle': 'Search items and browse sets, monsters and drops for this game version.',
        'search_label': 'Search',
        'search_placeholder': 'Item name (example: Gelano)',
        'type_label': 'Type',
        'all_types': 'All types',
        'min_level': 'Min level',
        'max_level': 'Max level',
        'stat_filters': 'Stat filters (minimum value)',
        'stat_label': 'Stat',
        'min_value_label': 'Min value',
        'add_stat_filter': 'Add stat filter',
        'remove_stat_filter': 'Remove',
        'order_stats': 'Order by stats',
        'order_direction_label': 'Direction',
        'direction_desc': 'Descending',
        'direction_asc': 'Ascending',
        'add_order_stat': 'Add order stat',
        'apply_filters': 'Apply filters',
        'clear_filters': 'Clear',
        'results': 'Results',
        'resources_label': 'Resources',
        'no_results': 'No items match your filters.',
        'item_level': 'Lvl.',
        'open_item': 'Open item details',
        'details_title': 'Item details',
        'set_label': 'Set',
        'stats_label': 'Stats',
        'conditions_label': 'Conditions',
        'or_label': 'OR',
        'and_label': 'AND',
        'extra_effects_label': 'Extra effects',
        'weapon_details_label': 'Weapon details',
        'description_label': 'Description',
        'additional_info_label': 'Additional information',
        'weight_label': 'Weight',
        'recipe_label': 'Recipe',
        'dropped_by_label': 'Dropped by',
        'show_more_drops_label': 'Show more',
        'similar_items_label': 'Other items of this type and level',
        'builds_using_label': 'Builds wearing this item',
        'builds_using_set_label': 'Builds wearing this set',
        'build_around_label': 'Build a set around this item',
        'build_around_set_label': 'Build around this set',
        'craft_job_label': 'Crafted by',
        'no_recipe': 'No recipe available.',
        'recipe_unknown_ingredient': 'Unknown ingredient',
        'item_not_found': 'Item not found in the encyclopedia.',
        'pet_feedable_label': 'Possible bonuses (when fed)',
        'resource_kind_label': 'Resource',
        'ingredient_kind_label': 'Ingredient',
        'used_to_craft_label': 'Used to craft',
        'set_items_label': 'Items',
        'sort_label': 'Sort by',
        'sort_name': 'Name',
        'sort_level': 'Level',
        'resource_not_found': 'Resource not found in the encyclopedia.',
        'missing_item_title': 'Item unavailable in this version',
        'missing_monster_title': 'Monster unavailable in this version',
        'missing_resource_title': 'Resource unavailable in this version',
        'missing_item_message': 'The item %(name)s does not exist in the %(version)s encyclopedia. Each Dofus version has its own items, drops and data.',
        'missing_monster_message': 'The monster %(name)s does not exist in the %(version)s encyclopedia. Each Dofus version has its own monsters, drops and data.',
        'missing_set_title': 'Set unavailable in this version',
        'missing_set_message': 'The set %(name)s does not exist in the %(version)s encyclopedia. Each Dofus version has its own sets, items and bonuses.',
        'missing_retired_set_title': 'Set removed from the game',
        'missing_retired_set_message': '%(name)s has been removed from %(game)s and no longer exists in the game. Its items may still exist, but without a set bonus.',
        'missing_sets_link': 'See the %(game)s sets',
        'missing_resource_message': 'The resource %(name)s does not exist in the %(version)s encyclopedia. Each Dofus version has its own resources, drops and data.',
        'missing_back_to_encyclopedia': 'Back to this version\'s encyclopedia',
        'missing_available_in': 'It exists in:',
        'also_in_label': 'Also in',
    },
    'fr': {
        'title': 'Encyclopédie',
        'subtitle': 'Recherche les objets et parcours les panoplies, monstres et drops de cette version.',
        'search_label': 'Recherche',
        'search_placeholder': "Nom de l'objet (exemple : Gelano)",
        'type_label': 'Type',
        'all_types': 'Tous les types',
        'min_level': 'Niveau min',
        'max_level': 'Niveau max',
        'stat_filters': 'Filtres de caractéristiques (valeur minimale)',
        'stat_label': 'Caractéristique',
        'min_value_label': 'Valeur min',
        'add_stat_filter': 'Ajouter un filtre',
        'remove_stat_filter': 'Supprimer',
        'order_stats': 'Trier par caractéristiques',
        'order_direction_label': 'Ordre',
        'direction_desc': 'Décroissant',
        'direction_asc': 'Croissant',
        'add_order_stat': 'Ajouter un tri',
        'apply_filters': 'Appliquer les filtres',
        'clear_filters': 'Effacer',
        'results': 'Résultats',
        'resources_label': 'Ressources',
        'no_results': 'Aucun objet ne correspond à tes filtres.',
        'item_level': 'Niv.',
        'open_item': 'Ouvrir les détails',
        'details_title': "Détails de l'objet",
        'set_label': 'Panoplie',
        'stats_label': 'Caractéristiques',
        'conditions_label': 'Conditions',
        'or_label': 'OU',
        'and_label': 'ET',
        'extra_effects_label': 'Effets supplémentaires',
        'weapon_details_label': "Détails de l'arme",
        'description_label': 'Description',
        'additional_info_label': 'Informations supplémentaires',
        'weight_label': 'Poids',
        'recipe_label': 'Recette',
        'dropped_by_label': 'Droppé par',
        'show_more_drops_label': 'Voir plus',
        'similar_items_label': 'Autres objets du même type et niveau',
        'builds_using_label': 'Builds qui portent cet objet',
        'builds_using_set_label': 'Builds qui portent cette panoplie',
        'build_around_label': 'Construire un build autour de cet objet',
        'build_around_set_label': 'Construire un build autour de cette panoplie',
        'craft_job_label': 'Fabriqué par',
        'no_recipe': 'Aucune recette disponible.',
        'recipe_unknown_ingredient': 'Ingrédient inconnu',
        'item_not_found': "Objet introuvable dans l'encyclopédie.",
        'pet_feedable_label': 'Bonus possibles (selon le nourrissage)',
        'resource_kind_label': 'Ressource',
        'ingredient_kind_label': 'Ingrédient',
        'used_to_craft_label': 'Sert à fabriquer',
        'set_items_label': 'Objets',
        'sort_label': 'Trier par',
        'sort_name': 'Nom',
        'sort_level': 'Niveau',
        'resource_not_found': "Ressource introuvable dans l'encyclopédie.",
        'missing_item_title': 'Objet indisponible dans cette version',
        'missing_monster_title': 'Monstre indisponible dans cette version',
        'missing_resource_title': 'Ressource indisponible dans cette version',
        'missing_item_message': "L'objet %(name)s n'existe pas dans l'encyclopédie %(version)s. Chaque version de Dofus a ses propres objets, drops et données.",
        'missing_monster_message': "Le monstre %(name)s n'existe pas dans l'encyclopédie %(version)s. Chaque version de Dofus a ses propres monstres, drops et données.",
        'missing_set_title': 'Panoplie indisponible dans cette version',
        'missing_set_message': "La panoplie %(name)s n'existe pas dans l'encyclopédie %(version)s. Chaque version de Dofus a ses propres panoplies, objets et bonus.",
        'missing_retired_set_title': 'Panoplie retirée du jeu',
        'missing_retired_set_message': "%(name)s a été retirée de %(game)s et n'existe plus dans le jeu. Ses objets existent peut-être encore, mais sans bonus de panoplie.",
        'missing_sets_link': 'Voir les panoplies de %(game)s',
        'missing_resource_message': "La ressource %(name)s n'existe pas dans l'encyclopédie %(version)s. Chaque version de Dofus a ses propres ressources, drops et données.",
        'missing_back_to_encyclopedia': "Retourner à l'encyclopédie de cette version",
        'missing_available_in': 'Il existe dans :',
        'also_in_label': 'Aussi sur',
    },
    'es': {
        'title': 'Enciclopedia',
        'subtitle': 'Busca objetos y explora sets, monstruos y drops de esta versión.',
        'search_label': 'Búsqueda',
        'search_placeholder': 'Nombre del objeto (ejemplo: Gelanillo)',
        'type_label': 'Tipo',
        'all_types': 'Todos los tipos',
        'min_level': 'Nivel mín',
        'max_level': 'Nivel máx',
        'stat_filters': 'Filtros de características (valor mínimo)',
        'stat_label': 'Característica',
        'min_value_label': 'Valor mín',
        'add_stat_filter': 'Añadir filtro',
        'remove_stat_filter': 'Eliminar',
        'order_stats': 'Ordenar por características',
        'order_direction_label': 'Dirección',
        'direction_desc': 'Descendente',
        'direction_asc': 'Ascendente',
        'add_order_stat': 'Añadir criterio de orden',
        'apply_filters': 'Aplicar filtros',
        'clear_filters': 'Limpiar',
        'results': 'Resultados',
        'resources_label': 'Recursos',
        'no_results': 'No hay objetos con esos filtros.',
        'item_level': 'Niv.',
        'open_item': 'Abrir detalles del objeto',
        'details_title': 'Detalles del objeto',
        'set_label': 'Set',
        'stats_label': 'Características',
        'conditions_label': 'Condiciones',
        'or_label': 'O',
        'and_label': 'Y',
        'extra_effects_label': 'Efectos extra',
        'weapon_details_label': 'Detalles del arma',
        'description_label': 'Descripción',
        'additional_info_label': 'Información adicional',
        'weight_label': 'Peso',
        'recipe_label': 'Receta',
        'dropped_by_label': 'Soltado por',
        'show_more_drops_label': 'Ver más',
        'similar_items_label': 'Otros objetos del mismo tipo y nivel',
        'builds_using_label': 'Builds que llevan este objeto',
        'builds_using_set_label': 'Builds que llevan este set',
        'build_around_label': 'Construir un build en torno a este objeto',
        'build_around_set_label': 'Construir un build en torno a este set',
        'craft_job_label': 'Fabricado por',
        'no_recipe': 'No hay receta disponible.',
        'recipe_unknown_ingredient': 'Ingrediente desconocido',
        'item_not_found': 'Objeto no encontrado en la enciclopedia.',
        'pet_feedable_label': 'Bonus posibles (según la comida)',
        'resource_kind_label': 'Recurso',
        'ingredient_kind_label': 'Ingrediente',
        'used_to_craft_label': 'Se usa para fabricar',
        'set_items_label': 'Objetos',
        'sort_label': 'Ordenar por',
        'sort_name': 'Nombre',
        'sort_level': 'Nivel',
        'resource_not_found': 'Recurso no encontrado en la enciclopedia.',
        'missing_item_title': 'Objeto no disponible en esta versión',
        'missing_monster_title': 'Monstruo no disponible en esta versión',
        'missing_resource_title': 'Recurso no disponible en esta versión',
        'missing_item_message': 'El objeto %(name)s no existe en la enciclopedia de %(version)s. Cada versión de Dofus tiene sus propios objetos, drops y datos.',
        'missing_monster_message': 'El monstruo %(name)s no existe en la enciclopedia de %(version)s. Cada versión de Dofus tiene sus propios monstruos, drops y datos.',
        'missing_set_title': 'Set no disponible en esta versión',
        'missing_set_message': 'El set %(name)s no existe en la enciclopedia de %(version)s. Cada versión de Dofus tiene sus propios sets, objetos y bonus.',
        'missing_retired_set_title': 'Set retirado del juego',
        'missing_retired_set_message': '%(name)s se ha retirado de %(game)s y ya no existe en el juego. Puede que sus objetos sigan existiendo, pero sin bonus de set.',
        'missing_sets_link': 'Ver los sets de %(game)s',
        'missing_resource_message': 'El recurso %(name)s no existe en la enciclopedia de %(version)s. Cada versión de Dofus tiene sus propios recursos, drops y datos.',
        'missing_back_to_encyclopedia': 'Volver a la enciclopedia de esta versión',
        'missing_available_in': 'Existe en:',
        'also_in_label': 'También en',
    },
    'pt': {
        'title': 'Enciclopédia',
        'subtitle': 'Busque itens e explore conjuntos, monstros e drops desta versão.',
        'search_label': 'Pesquisa',
        'search_placeholder': 'Nome do item (exemplo: Gelanel)',
        'type_label': 'Tipo',
        'all_types': 'Todos os tipos',
        'min_level': 'Nível mín',
        'max_level': 'Nível máx',
        'stat_filters': 'Filtros de atributos (valor mínimo)',
        'stat_label': 'Atributo',
        'min_value_label': 'Valor mín',
        'add_stat_filter': 'Adicionar filtro',
        'remove_stat_filter': 'Remover',
        'order_stats': 'Ordenar por atributos',
        'order_direction_label': 'Direção',
        'direction_desc': 'Decrescente',
        'direction_asc': 'Crescente',
        'add_order_stat': 'Adicionar critério de ordenação',
        'apply_filters': 'Aplicar filtros',
        'clear_filters': 'Limpar',
        'results': 'Resultados',
        'resources_label': 'Recursos',
        'no_results': 'Nenhum item corresponde aos filtros.',
        'item_level': 'Nv.',
        'open_item': 'Abrir detalhes do item',
        'details_title': 'Detalhes do item',
        'set_label': 'Conjunto',
        'stats_label': 'Atributos',
        'conditions_label': 'Condições',
        'or_label': 'OU',
        'and_label': 'E',
        'extra_effects_label': 'Efeitos extras',
        'weapon_details_label': 'Detalhes da arma',
        'description_label': 'Descrição',
        'additional_info_label': 'Informações adicionais',
        'weight_label': 'Peso',
        'recipe_label': 'Receita',
        'dropped_by_label': 'Dropado por',
        'show_more_drops_label': 'Ver mais',
        'similar_items_label': 'Outros itens do mesmo tipo e nível',
        'builds_using_label': 'Builds que usam este item',
        'builds_using_set_label': 'Builds que usam este conjunto',
        'build_around_label': 'Montar um build em torno deste item',
        'build_around_set_label': 'Montar um build em torno deste conjunto',
        'craft_job_label': 'Fabricado por',
        'no_recipe': 'Receita não disponível.',
        'recipe_unknown_ingredient': 'Ingrediente desconhecido',
        'item_not_found': 'Item não encontrado na enciclopédia.',
        'pet_feedable_label': 'Bônus possíveis (conforme alimentado)',
        'resource_kind_label': 'Recurso',
        'ingredient_kind_label': 'Ingrediente',
        'used_to_craft_label': 'Usado para fabricar',
        'set_items_label': 'Itens',
        'sort_label': 'Ordenar por',
        'sort_name': 'Nome',
        'sort_level': 'Nível',
        'resource_not_found': 'Recurso não encontrado na enciclopédia.',
        'missing_item_title': 'Item indisponível nesta versão',
        'missing_monster_title': 'Monstro indisponível nesta versão',
        'missing_resource_title': 'Recurso indisponível nesta versão',
        'missing_item_message': 'O item %(name)s não existe na enciclopédia de %(version)s. Cada versão de Dofus tem seus próprios itens, drops e dados.',
        'missing_monster_message': 'O monstro %(name)s não existe na enciclopédia de %(version)s. Cada versão de Dofus tem seus próprios monstros, drops e dados.',
        'missing_set_title': 'Conjunto indisponível nesta versão',
        'missing_set_message': 'O conjunto %(name)s não existe na enciclopédia %(version)s. Cada versão de Dofus tem os seus próprios conjuntos, itens e bônus.',
        'missing_retired_set_title': 'Conjunto removido do jogo',
        'missing_retired_set_message': '%(name)s foi removido de %(game)s e não existe mais no jogo. Seus itens ainda podem existir, mas sem bônus de conjunto.',
        'missing_sets_link': 'Ver os conjuntos de %(game)s',
        'missing_resource_message': 'O recurso %(name)s não existe na enciclopédia de %(version)s. Cada versão de Dofus tem seus próprios recursos, drops e dados.',
        'missing_back_to_encyclopedia': 'Voltar para a enciclopédia desta versão',
        'missing_available_in': 'Existe em:',
        'also_in_label': 'Também em',
    },
    'de': {
        'title': 'Enzyklopädie',
        'subtitle': 'Suche Items und durchstöbere Sets, Monster und Drops dieser Version.',
        'search_label': 'Suche',
        'search_placeholder': 'Gegenstandsname (Beispiel: Gelano)',
        'type_label': 'Typ',
        'all_types': 'Alle Typen',
        'min_level': 'Mindeststufe',
        'max_level': 'Höchststufe',
        'stat_filters': 'Wertefilter (Mindestwert)',
        'stat_label': 'Wert',
        'min_value_label': 'Mindestwert',
        'add_stat_filter': 'Filter hinzufügen',
        'remove_stat_filter': 'Entfernen',
        'order_stats': 'Nach Werten sortieren',
        'order_direction_label': 'Richtung',
        'direction_desc': 'Absteigend',
        'direction_asc': 'Aufsteigend',
        'add_order_stat': 'Sortierung hinzufügen',
        'apply_filters': 'Filter anwenden',
        'clear_filters': 'Zurücksetzen',
        'results': 'Ergebnisse',
        'resources_label': 'Ressourcen',
        'no_results': 'Keine Gegenstände entsprechen den Filtern.',
        'item_level': 'Stufe',
        'open_item': 'Gegenstandsdetails öffnen',
        'details_title': 'Gegenstandsdetails',
        'set_label': 'Set',
        'stats_label': 'Werte',
        'conditions_label': 'Bedingungen',
        'or_label': 'ODER',
        'and_label': 'UND',
        'extra_effects_label': 'Zusatzeffekte',
        'weapon_details_label': 'Waffendetails',
        'description_label': 'Beschreibung',
        'additional_info_label': 'Weitere Informationen',
        'weight_label': 'Gewicht',
        'recipe_label': 'Rezept',
        'dropped_by_label': 'Beute von',
        'show_more_drops_label': 'Mehr anzeigen',
        'similar_items_label': 'Andere Gegenstände dieser Art und Stufe',
        'builds_using_label': 'Builds mit diesem Gegenstand',
        'builds_using_set_label': 'Builds mit diesem Set',
        'build_around_label': 'Einen Build um diesen Gegenstand herum bauen',
        'build_around_set_label': 'Einen Build um dieses Set herum bauen',
        'craft_job_label': 'Hergestellt von',
        'no_recipe': 'Kein Rezept verfügbar.',
        'recipe_unknown_ingredient': 'Unbekannte Zutat',
        'item_not_found': 'Gegenstand nicht in der Enzyklopädie gefunden.',
        'pet_feedable_label': 'Mögliche Boni (je nach Fütterung)',
        'resource_kind_label': 'Ressource',
        'ingredient_kind_label': 'Zutat',
        'used_to_craft_label': 'Wird verwendet für',
        'set_items_label': 'Items',
        'sort_label': 'Sortieren nach',
        'sort_name': 'Name',
        'sort_level': 'Stufe',
        'resource_not_found': 'Ressource nicht in der Enzyklopädie gefunden.',
        'missing_item_title': 'Gegenstand in dieser Version nicht verfügbar',
        'missing_monster_title': 'Monster in dieser Version nicht verfügbar',
        'missing_resource_title': 'Ressource in dieser Version nicht verfügbar',
        'missing_item_message': 'Der Gegenstand %(name)s existiert nicht in der Enzyklopädie für %(version)s. Jede Dofus-Version hat eigene Gegenstände, Drops und Daten.',
        'missing_monster_message': 'Das Monster %(name)s existiert nicht in der Enzyklopädie für %(version)s. Jede Dofus-Version hat eigene Monster, Drops und Daten.',
        'missing_set_title': 'Set in dieser Version nicht verfügbar',
        'missing_set_message': 'Das Set %(name)s existiert in der %(version)s-Enzyklopädie nicht. Jede Dofus-Version hat ihre eigenen Sets, Gegenstände und Boni.',
        'missing_retired_set_title': 'Set aus dem Spiel entfernt',
        'missing_retired_set_message': '%(name)s wurde aus %(game)s entfernt und existiert im Spiel nicht mehr. Seine Gegenstände gibt es vielleicht noch, aber ohne Setbonus.',
        'missing_sets_link': 'Alle Sets von %(game)s ansehen',
        'missing_resource_message': 'Die Ressource %(name)s existiert nicht in der Enzyklopädie für %(version)s. Jede Dofus-Version hat eigene Ressourcen, Drops und Daten.',
        'missing_back_to_encyclopedia': 'Zur Enzyklopädie dieser Version',
        'missing_available_in': 'Gibt es in:',
        'also_in_label': 'Auch in',
    },
}


NON_SEARCHABLE_STAT_KEYS = {
    'hp',
}

# Fed pet variant ids start here, same as itemscraper/store_{retro,touch}_pet_bonuses.py
PET_VARIANT_ID_BASE_BY_VERSION = {'dofus3': None, 'beta': None, 'dofus2': None,
                                   'retro': 10_000_000, 'touch': 200_000_000}
PET_VARIANT_ID_BASE_BY_VERSION['touchbeta'] = PET_VARIANT_ID_BASE_BY_VERSION['touch']
PET_VARIANT_ID_BASE_BY_VERSION['retrobeta'] = PET_VARIANT_ID_BASE_BY_VERSION['retro']
PET_VARIANT_ID_BASE = PET_VARIANT_ID_BASE_BY_VERSION['retro']


def _ui_text():
    language = get_supported_language()
    if language not in LOCALIZED_UI:
        language = 'en'
    return LOCALIZED_UI[language]


def _normalized_text(value):
    if not value:
        return ''
    return strip_accents(value).lower().strip()


# Ankama's placeholder for a name missing in every language, also in slug form
_PLACEHOLDER_NAME = re.compile(r'^\[?UNKNOWN[ _-]?TEXT[ _-]?ID', re.IGNORECASE)


def has_display_name(names):
    return any(name and not _PLACEHOLDER_NAME.match(name.strip())
               for name in (names or {}).values())


def _normalized_slug(value):
    """Slug of a name, same function as the one building the urls."""
    from chardata.official_site import _slugify_name
    return _slugify_name(value, '')


def _localized_label(label, language):
    if not label:
        return ''
    with translation.override(language):
        return _(label)


def _piece_label(type_name, ankama_type, language):
    return _localized_label('Mount' if ankama_type == 'mounts' else type_name, language)


def _localized_stat(stat_name, language, game_version=None):
    if not stat_name:
        return ''
    with translation.override(language):
        return localized_stat_name(stat_name, game_version)


def _counted_stat(stat_name, language, game_version, count):
    if not stat_name:
        return ''
    with translation.override(language):
        return stat_label_for_count(stat_name, count, game_version)


def _is_searchable_stat_key(stat_key):
    if not stat_key:
        return False
    return stat_key not in NON_SEARCHABLE_STAT_KEYS and not stat_key.startswith('pvp')


def _get_stat_icon_url(stat_key):
    icon_path = get_stat_icon_path(stat_key)
    if icon_path is None:
        return None
    return static(icon_path)


def _get_stats_map(item):
    structure = get_structure()
    stats = {}
    for stat_id, stat_value in item.stats:
        stat = structure.get_stat_by_id(stat_id)
        if stat is None:
            continue
        stats[stat.key] = stats.get(stat.key, 0) + stat_value
    return stats


def _find_weapon_for_variants(structure, variant_items):
    names_to_try = []
    touch_flags = []

    for item in variant_items:
        if item is None:
            continue
        if item.name:
            names_to_try.append(item.name)
        if item.or_name:
            names_to_try.append(item.or_name)
        touch_flags.append(bool(item.dofus_touch))

    # Deduplicate while preserving order.
    seen_names = set()
    ordered_names = []
    for name in names_to_try:
        if name in seen_names:
            continue
        seen_names.add(name)
        ordered_names.append(name)

    flags_to_try = []
    for flag in touch_flags + [False, True]:
        if flag not in flags_to_try:
            flags_to_try.append(flag)

    # Retro and Touch have several weapons with the same name
    for item in variant_items:
        weapon = structure.get_weapon_for_item(item)
        if weapon is not None and getattr(weapon, 'base_hit', None):
            return weapon

    for name in ordered_names:
        for dofus_touch in flags_to_try:
            weapon = structure.get_weapon_by_name(name, dofus_touch)
            if weapon is not None and getattr(weapon, 'base_hit', None):
                return weapon

    return None


def _get_weapon_detail_lines(structure, variant_items, language):
    weapon = _find_weapon_for_variants(structure, variant_items)
    if weapon is None or not hasattr(weapon, 'base_hit') or weapon.base_hit is None:
        return []

    with translation.override(language):
        weapon_type_obj = structure.get_weapon_type_by_id(weapon.weapon_type)
        weapon_type_name = weapon_type_obj.name if weapon_type_obj is not None else ''
        localized_weapon_type = (
            LOCALIZED_WEAPON_TYPES.get(weapon_type_name, weapon_type_name)
            if weapon_type_name else None)

        header = format_weapon_header(
            structure.game_version, localized_weapon_type, weapon.ap,
            weapon.crit_chance, weapon.crit_bonus)
        lines = [header] if header else []

        for hit in weapon.base_hit:
            lines.append(format_weapon_hit(structure.game_version, hit,
                                           LOCALIZED_ELEMENTS))

    return lines


def _get_pet_feedable_bonuses(structure, grouped_variants, language,
                              variant_id_base=PET_VARIANT_ID_BASE):
    """Maxed stats a pet can be fed toward, one per variant."""
    bonuses = []
    for variant in sorted(grouped_variants, key=lambda current: current.id):
        if variant.id < variant_id_base:
            continue
        for stat_id, stat_value in variant.stats:
            stat = structure.get_stat_by_id(stat_id)
            if stat is None:
                continue
            rounded_value = int(round(stat_value))
            bonuses.append({
                'text': '%d%s%s' % (
                    rounded_value,
                    '' if stat.name.startswith('%') else ' ',
                    _localized_stat(stat.name, language, structure.game_version),
                ),
                'icon_url': _get_stat_icon_url(stat.key),
            })
    return bonuses


def _item_cap_lines(structure, item, language):
    """The "Max." lines the game caps a stat with while this item is worn."""
    lines = []
    for stat_id, max_value in getattr(item, 'max_caps', None) or ():
        stat = structure.get_stat_by_id(stat_id)
        if stat is not None:
            lines.append(_('Max. %(stat)s %(value)d') % {
                'stat': _localized_stat(stat.name, language, structure.game_version),
                'value': max_value})
    return lines


def _get_set_bonuses(structure, item_set, language):
    """Set bonuses grouped by number of pieces worn."""
    if item_set is None or not (getattr(item_set, 'bonus', None)
                                or getattr(item_set, 'max_caps', None)
                                or getattr(item_set, 'localized_extras', None)):
        return []
    by_pieces = {}
    for num_items, stat_id, value in item_set.bonus:
        stat = structure.get_stat_by_id(stat_id)
        if stat is None:
            continue
        by_pieces.setdefault(num_items, []).append((
            STAT_ORDER.get(stat.key, 9999),
            {
                'name': _counted_stat(stat.name, language, structure.game_version,
                                      int(round(value))),
                'value': int(round(value)),
                'icon_url': _get_stat_icon_url(stat.key),
            },
        ))
    # Some sets cap a stat, e.g. Cire Momore's Curse: 2 MP max at six pieces
    caps_by_pieces = {}
    for num_items, stat_id, max_value in getattr(item_set, 'max_caps', None) or []:
        stat = structure.get_stat_by_id(stat_id)
        if stat is None:
            continue
        caps_by_pieces.setdefault(num_items, []).append((
            STAT_ORDER.get(stat.key, 9999),
            {
                'name': _counted_stat(stat.name, language, structure.game_version,
                                      int(round(max_value))),
                'value': int(round(max_value)),
                'icon_url': _get_stat_icon_url(stat.key),
            },
        ))

    extras_by_pieces = {}
    for num_pieces, by_language in (getattr(item_set, 'localized_extras', None) or {}).items():
        extras, tooltips = fold_spell_blocks(by_language.get(language, by_language.get('en', [])))
        if extras:
            extras_by_pieces[num_pieces] = [
                {'text': line, 'spell_tip': spell_tip_for(line, tooltips)} for line in extras]

    groups = []
    for num_pieces in sorted(set(by_pieces) | set(caps_by_pieces) | set(extras_by_pieces)):
        lines = [line for _, line in sorted(by_pieces.get(num_pieces, []),
                                            key=lambda pair: pair[0])]
        caps = [line for _, line in sorted(caps_by_pieces.get(num_pieces, []),
                                           key=lambda pair: pair[0])]
        groups.append({'num_pieces': num_pieces, 'lines': lines, 'caps': caps,
                       'extras': extras_by_pieces.get(num_pieces, [])})
    return groups


def _items_with_recipe(game_version, item_ids):
    """The subset of internal item ids that carry their own item_recipes rows."""
    item_ids = sorted({item_id for item_id in item_ids if item_id is not None})
    if not item_ids:
        return set()
    conn = None
    try:
        conn = sqlite3.connect(get_items_db_path(game_version))
        cursor = conn.cursor()
        if not _db_table_exists(cursor, 'item_recipes'):
            return set()
        holes = ','.join('?' * len(item_ids))
        return {row[0] for row in cursor.execute(
            "SELECT DISTINCT item FROM item_recipes WHERE item IN (%s)" % holes,
            item_ids)}
    except sqlite3.Error:
        return set()
    finally:
        if conn is not None:
            conn.close()


def _get_set_items(structure, item_set, language, game_version):
    """Item cards for the set page."""
    cards = []
    seen = set()
    matched_items = []
    for item_id in structure.get_available_set_items(item_set):
        item = structure.get_item_by_id(item_id)
        if item is None or not getattr(item, 'ankama_id', None):
            continue
        if item.ankama_id in seen:
            continue
        seen.add(item.ankama_id)
        matched_items.append(item)

    recipe_ids = _items_with_recipe(game_version, (item.id for item in matched_items))
    for item in matched_items:
        type_name = structure.get_type_name_by_id(item.type)
        display_name = _get_display_name_for_group(structure, [item], language)
        cards.append({
            'ankama_id': item.ankama_id,
            'name': display_name,
            'level': item.level,
            'type_name': _piece_label(type_name, item.ankama_type, language),
            'image_url': static(get_image_url(type_name, item.name, game_version)),
            'detail_url': get_item_link(item.ankama_type, item.ankama_id,
                                        display_name, game_version=game_version),
            'has_recipe': item.id in recipe_ids,
        })
    cards.sort(key=lambda card: (-(card['level'] or 0), (card['name'] or '').lower()))
    return cards


def json_for_ld(data):
    # Rendered |safe inside a <script>: escape what could close the tag
    payload = json.dumps(data, ensure_ascii=False)
    return payload.replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')


def _breadcrumb_jsonld(crumbs):
    """schema.org BreadcrumbList as JSON. crumbs: [(name, absolute_url)]."""
    return json_for_ld({
        '@context': 'https://schema.org',
        '@type': 'BreadcrumbList',
        'itemListElement': [
            {'@type': 'ListItem', 'position': i + 1, 'name': name, 'item': url}
            for i, (name, url) in enumerate(crumbs)
        ],
    })


def _absolute_versioned_url(path, game_version='dofus3', language=None):
    """Absolute url of a hub page, prefixed with the language being served."""
    if not path.startswith('/'):
        path = '/%s' % path
    if game_version and game_version != 'dofus3':
        path = '/%s%s' % (game_version, path)
    # Language prefix goes first, like i18n_patterns
    if language is None:
        language = get_language()
    if language and language != settings.LANGUAGE_CODE:
        path = '/%s%s' % (language, path)
    return 'https://dofusfashionista.gg%s' % path


# Query keys the paginated hubs read, anything else (utm_source, fbclid) is noise
_FILTER_KEYS = frozenset((
    # /encyclopedia/
    'q', 'type', 'min_level', 'max_level', 'stat_key', 'stat_min',
    'order_rows_json', 'order_key', 'order_dir', 'order_stat',
    'order_direction',
    # /encyclopedia/sets/ and /encyclopedia/monsters/
    'sort', 'drop_kind', 'weak',
))
# Numbered stat filters: stat1, stat1_min, stat2...
_FILTER_PREFIX = 'stat'


def _is_filter(key):
    if key in _FILTER_KEYS:
        return True
    if not key.startswith(_FILTER_PREFIX):
        return False
    rest = key[len(_FILTER_PREFIX):]
    if rest.endswith('_min'):
        rest = rest[:-len('_min')]
    return rest.isdigit()


def _paginated_canonical(request, path, game_version, page_obj):
    """Canonical of a list page, in the url's language; filtered views point at the plain list."""
    from chardata.url_language import split_language_prefix
    prefix, _rest = split_language_prefix(request.path_info)
    url = _absolute_versioned_url(path, game_version,
                                  language=prefix.lstrip('/') or settings.LANGUAGE_CODE)
    # Tracking params and empty values (?q=) are not filters
    filters = {key for key, valeur in request.GET.lists()
               if key != 'page' and _is_filter(key)
               and any((v or '').strip() for v in valeur)}
    number = getattr(page_obj, 'number', 1) or 1
    if filters or number <= 1:
        return url
    return '%s?page=%d' % (url, number)


def _stat_amount_text(item, stat_id, best_value):
    """"7 to 10" when the roll varies, "10" when it is fixed."""
    stat_range = get_stat_range(item, stat_id)
    if stat_range is None:
        return '%d' % best_value
    return format_stat_range(*stat_range)


def _stat_count(item, stat_id, stat_value):
    """The count a stat label agrees with: the value, or 0 for a rolled range."""
    if get_stat_range(item, stat_id) is not None:
        return 0
    return int(round(stat_value))


def _get_stat_lines(structure, item, language):
    stat_lines = []
    for stat_id, stat_value in sorted(
        item.stats,
        key=lambda stat_pair: STAT_ORDER.get(structure.get_stat_by_id(stat_pair[0]).key, 9999),
    ):
        stat = structure.get_stat_by_id(stat_id)
        if stat is None:
            continue
        rounded_value = int(round(stat_value))
        stat_lines.append({
            'text': '%s%s%s' % (
                _stat_amount_text(item, stat_id, rounded_value),
                '' if stat.name.startswith('%') else ' ',
                _counted_stat(stat.name, language, structure.game_version,
                              _stat_count(item, stat_id, stat_value)),
            ),
            'negative': stat_value < 0,
            'icon_url': _get_stat_icon_url(stat.key),
        })
    return stat_lines


def _collect_unique_items(structure):
    items = []
    seen_ids = set()
    for type_name in type_names_for(structure.game_version):
        for item in structure.get_unique_items_by_type_and_level(type_name, 200):
            if item.id in seen_ids or item.removed:
                continue
            seen_ids.add(item.id)
            items.append(item)
    return items


# Keyed on id(structure): a process that drops a structure calls forget_structure_caches
_light_core_cache = {}
_light_index_cache = {}


def _get_light_core(structure):
    key = id(structure)
    cached = _light_core_cache.get(key)
    if cached is not None:
        return cached

    grouped_items = {}
    for item in _collect_unique_items(structure):
        grouped_items.setdefault(_get_item_group_key(item), []).append(item)

    entries = []
    for _, variants in grouped_items.items():
        item = _get_group_representative(variants)
        # 'or' placeholders (e.g. Gelano) have no ankama id or stats, or_items does
        if not getattr(item, 'ankama_id', None):
            _or_variants = (structure.or_items.get(item.name)
                            or structure.dt_or_items.get(item.name) or [])
            _real_variant = next((v for v in _or_variants if getattr(v, 'ankama_id', None)), None)
            if _real_variant is not None:
                item = _real_variant
        search_names = [
            structure.get_item_name_in_language(item, search_language)
            for search_language in SUPPORTED_LANGUAGES
        ]
        search_names.append(item.or_name)
        entries.append({
            'item': item,
            'variant_items': variants,
            'level': item.level,
            'raw_type_name': structure.get_type_name_by_id(item.type),
            'stats_map': _get_stats_map(item),
            'search_blob': _normalized_text(' '.join(name or '' for name in search_names)),
        })
    _light_core_cache[key] = entries
    return entries


def _get_light_index(structure, language):
    key = (id(structure), language)
    cached = _light_index_cache.get(key)
    if cached is not None:
        return cached

    entries = []
    for core_entry in _get_light_core(structure):
        display_name = _get_display_name_for_group(
            structure, core_entry['variant_items'], language)
        entries.append({
            'item': core_entry['item'],
            'name': display_name,
            'level': core_entry['level'],
            'raw_type_name': core_entry['raw_type_name'],
            'stats_map': core_entry['stats_map'],
            'search_blob': core_entry['search_blob'],
        })
    _light_index_cache[key] = entries
    return entries


SIMILAR_ITEMS_SHOWN = 6


def _item_title_detail(item):
    if not (item.get('type_name') and item.get('level')):
        return ''
    return _('%(type)s, level %(level)s') % {'type': item['type_name'], 'level': item['level']}


def _level_title_detail(rows):
    span = _grade_level_span(rows or [])
    return '%s %s' % (_monster_ui_text()['level_label'], span) if span else ''


def _set_seo_description(set_name, set_items, set_bonuses):
    """Meta description of a set page: pieces, levels and full set bonus."""
    morceaux = []
    niveaux = [i.get('level') for i in (set_items or []) if i.get('level')]
    if set_items and niveaux:
        bas, haut = min(niveaux), max(niveaux)
        if bas == haut:
            morceaux.append(_('%(name)s: %(count)s items, level %(level)s.') % {
                'name': set_name, 'count': len(set_items), 'level': bas})
        else:
            morceaux.append(
                _('%(name)s: %(count)s items, levels %(low)s to %(high)s.') % {
                    'name': set_name, 'count': len(set_items),
                    'low': bas, 'high': haut})

    # Full set bonus
    complet = None
    for bonus in (set_bonuses or []):
        if not complet or (bonus.get('num_pieces') or 0) > (complet.get('num_pieces') or 0):
            complet = bonus
    fortes = []
    for ligne in ((complet or {}).get('lines') or []):
        if ligne.get('value') and ligne.get('name'):
            fortes.append('%s %s' % (ligne['value'], ligne['name']))
        if len(fortes) >= 3:
            break

    while fortes:
        essai = morceaux + [_('%(count)s pieces: %(stats)s.') % {
            'count': complet.get('num_pieces'), 'stats': ', '.join(fortes)}]
        texte = ' '.join(essai)
        if len(texte) <= DESCRIPTION_BUDGET or len(fortes) <= 1:
            return texte
        fortes.pop()
    return ' '.join(morceaux)


def _resource_seo_description(resource_name, kind_label, used_in):
    """Meta description of a resource page: how many recipes use it."""
    if not used_in:
        return ''
    return ngettext('%(name)s: a Dofus %(kind)s used in %(count)s crafting recipe.',
                    '%(name)s: a Dofus %(kind)s used in %(count)s crafting recipes.',
                    len(used_in)) % {
        'name': resource_name, 'kind': (kind_label or '').lower() or 'resource',
        'count': len(used_in)}


# Roughly where a search engine cuts the snippet
DESCRIPTION_BUDGET = 155
MONSTER_DESCRIPTION_BUDGET = 142


def _monster_seo_description(name, grades, weakness, drops, spells):
    """Meta description of a monster page: level, weakness, then the drops and the rest that fit."""
    span = _grade_level_span(grades)
    text = (_('%(name)s: Dofus monster, level %(level)s.') % {'name': name, 'level': span} if span
            else _('%(name)s: Dofus monster.') % {'name': name})
    if weakness:
        text += ' ' + _('Weakness: %(element)s.') % {'element': weakness}
    names = list(dict.fromkeys(drop['name'] for drop in drops))[:4]
    while names:
        longer = text + ' ' + _('Drops: %(drops)s.') % {'drops': ', '.join(names)}
        if len(longer) <= MONSTER_DESCRIPTION_BUDGET:
            text = longer
            break
        names.pop()
    for shown, sentence in ((spells, _('See the spells it casts.')),
                            (grades and drops, _('Its resistances and drop rates.'))):
        longer = text + ' ' + sentence
        if shown and len(longer) <= MONSTER_DESCRIPTION_BUDGET:
            text = longer
    return text


def _item_seo_description(item, item_set_name, stat_lines, popularity):
    """Meta description of an item page: type, level, set, top stats, usage."""
    morceaux = []
    if item.get('type_name') and item.get('level'):
        if item_set_name:
            morceaux.append(_('%(name)s: %(type)s, level %(level)s, %(set)s.') % {
                'name': item['name'], 'type': item['type_name'],
                'level': item['level'], 'set': item_set_name})
        else:
            morceaux.append(_('%(name)s: %(type)s, level %(level)s.') % {
                'name': item['name'], 'type': item['type_name'],
                'level': item['level']})

    fortes = []
    for ligne in (stat_lines or []):
        valeur = ligne.get('amount_text') or ligne.get('value')
        nom = ligne.get('name')
        if valeur and nom:
            fortes.append('%s %s' % (valeur, nom))
        if len(fortes) >= 3:
            break

    usage = ''
    if popularity and popularity.get('share'):
        usage = _('Worn in %(share)s of the builds that can equip it.') % {
            'share': popularity['share']}

    # Over budget: drop stats one by one, keep the usage sentence
    while True:
        assemble = list(morceaux)
        if fortes:
            assemble.append('%s.' % ', '.join(fortes))
        if usage:
            assemble.append(usage)
        texte = ' '.join(assemble)
        if len(texte) <= DESCRIPTION_BUDGET or len(fortes) <= 1:
            return texte
        fortes.pop()


def _written_share(part):
    # number_format cuts the digits it does not show
    return '%s %%' % number_format('%.1f' % part, 1)


def _get_popularity(ankama_id, game_version):
    """Builds wearing this item and share of those that could, or None."""
    from chardata.models import ItemPopularity
    try:
        ligne = ItemPopularity.objects.filter(
            ankama_id=ankama_id, game_version=game_version).first()
    except Exception:
        return None
    if ligne is None or not ligne.builds:
        return None
    part = ligne.share
    return {
        'builds': ligne.builds,
        'share': None if part is None else _written_share(part),
    }


def _get_builds_using(ankama_id, game_version, limit=6):
    """Shared builds wearing this item, most viewed first, from the reindex_builds_by_item index."""
    from chardata.encoded_char_id import encode_char_id
    from chardata.models import ItemInSharedBuild
    try:
        lignes = (ItemInSharedBuild.objects
                  .filter(ankama_id=ankama_id, game_version=game_version)
                  .select_related('char')
                  .order_by('-char__view_count', '-char__modified_time')
                  [:limit * 3])
    except Exception:
        # Optional block, never break the page
        return []
    builds = []
    for ligne in lignes:
        build = ligne.char
        if build is None or build.deleted or not build.link_shared:
            continue
        builds.append(_build_link(build))
        if len(builds) >= limit:
            break
    return builds


def _build_link(build):
    return {
        'url': shared_build_path(build),
        'name': build.char_name or build.name,
        'char_class': build.char_class,
        'level': build.level,
        'views': build.view_count,
    }


SET_PIECES_WORN = 2


def _get_builds_using_set(ankama_ids, game_version, limit=6):
    """Shared builds wearing at least two pieces of a set, most pieces first, then most viewed."""
    from chardata.models import Char, ItemInSharedBuild
    try:
        ranked = list(ItemInSharedBuild.objects
                      .filter(ankama_id__in=ankama_ids, game_version=game_version,
                              char__deleted=False, char__link_shared=True)
                      .values('char_id')
                      .annotate(pieces=Count('id'), views=Max('char__view_count'))
                      .filter(pieces__gte=SET_PIECES_WORN)
                      .order_by('-pieces', '-views', '-char_id')
                      .values_list('char_id', flat=True)[:limit])
        builds = Char.objects.in_bulk(ranked)
    except Exception:
        # Optional block, never break the page
        return []
    return [_build_link(builds[char_id]) for char_id in ranked if char_id in builds]


# Stats a build is built around: similar items must grant them too
RARE_STATS = {4: 'ap', 5: 'mp', 19: 'range', 18: 'summon'}

# Level gap past which two items no longer compare
LEVEL_WINDOW = 10


def _stat_ids(item, positive_only=False):
    """Stat ids an item carries, or only the positive ones."""
    lignes = getattr(item, 'stats', None) or []
    return {stat_id for stat_id, value in lignes
            if not positive_only or (value or 0) > 0}


def _get_similar_items(structure, language, game_version, item, limit=None):
    """Same-slot items granting the same rare stats, ranked by shared stats and level."""
    limit = limit or SIMILAR_ITEMS_SHOWN
    from chardata.lock_forbid import get_default_exclusions
    hidden = set(get_default_exclusions(None))
    slot = structure.get_type_name_by_id(item.type)
    here = (item.ankama_type or '', item.ankama_id)
    level = item.level or 0
    mine = _stat_ids(item)
    rare = _stat_ids(item, positive_only=True) & set(RARE_STATS)

    dedans, dehors = [], []
    for entry in _get_light_index(structure, language):
        other = entry['item']
        if entry['raw_type_name'] != slot:
            continue
        if ((other.ankama_type or ''), other.ankama_id) == here:
            continue
        if not other.ankama_id or not other.ankama_type:
            continue
        if other.id in hidden:
            continue
        if rare and not rare <= _stat_ids(other, positive_only=True):
            continue

        distance = abs((entry['level'] or 0) - level)
        # A shared stat outweighs a close level
        proximity = max(0.0, 1.0 - distance / float(LEVEL_WINDOW))
        score = len(mine & _stat_ids(other)) + proximity * 2
        (dedans if distance <= LEVEL_WINDOW else dehors).append(
            (-score, distance, entry['name'] or '', entry))

    dedans.sort(key=lambda row: row[:3])
    # Rare stat only: fill up from outside the level window
    if rare and len(dedans) < limit:
        dehors.sort(key=lambda row: (row[1], row[2]))
        dedans.extend(dehors[:limit - len(dedans)])

    out = []
    for _score, _distance, _name, entry in dedans[:limit]:
        other = entry['item']
        link = get_item_link(other.ankama_type, other.ankama_id,
                             entry['name'] or other.name,
                             game_version=game_version)
        if not link:
            continue
        out.append({
            'name': entry['name'] or other.name,
            'level': entry['level'],
            'url': link,
            'image_url': static(get_image_url(slot, other.name, game_version)),
        })
    return out

def _get_item_group_key(item):
    ankama_type = (item.ankama_type or '').strip().lower()
    if item.ankama_id and ankama_type:
        return ('ankama', ankama_type, int(item.ankama_id))
    return ('item', int(item.id))


def _get_group_representative(items):
    # Prefer active entries, then lower item id for deterministic behavior.
    sorted_items = sorted(items, key=lambda current: (current.removed, current.id))
    return sorted_items[0]


def _split_variant_suffix(name):
    if not name:
        return '', False

    value = name.strip()
    patterns = [
        r'^(.*?)(?:\s*\(#\d+\))$',
        r'^(.*?)(?:\s*#\d+)$',
        r'^(.*?)(?:\s+\d+)$',
    ]

    for pattern in patterns:
        match = re.match(pattern, value)
        if match is not None:
            base = match.group(1).strip(' -_')
            return base, True

    return value, False


def _get_display_name_for_group(structure, variant_items, language):
    representative = _get_group_representative(variant_items)
    representative_name = structure.get_item_name_in_language(representative, language)

    if len(variant_items) < 2:
        return representative_name

    base_names = []
    all_have_suffix = True
    for variant in variant_items:
        variant_name = structure.get_item_name_in_language(variant, language)
        base_name, has_suffix = _split_variant_suffix(variant_name)
        all_have_suffix = all_have_suffix and has_suffix
        base_names.append(base_name)

    if all_have_suffix and len({_normalized_text(name) for name in base_names}) == 1:
        return base_names[0]

    return representative_name


def _condition_text(structure, stat_id, value, is_max, language):
    """Equip condition as "Stat > n" or "Stat < n"."""
    stat = structure.get_stat_by_id(stat_id)
    if stat is None:
        return None
    label = _localized_stat(stat.name, language, structure.game_version)
    return ('%s < %d' % (label, value + 1) if is_max
            else '%s > %d' % (label, value - 1))


def _build_wide_condition_texts(item):
    weird = getattr(item, 'weird_conditions', None) or {}
    texts = []
    cap = weird.get('light_set')
    if cap:
        cap = 2 if cap is True else cap
        texts.append(_('Set bonus < 2') if cap <= 1 else _('Set bonus < 3'))
    if weird.get('sets_equipped'):
        texts.append(sets_equipped_text(weird['sets_equipped']))
    if weird.get('prysmaradite'):
        texts.append(_('Prysmaradite < 1'))
    return texts


def _format_condition_groups(structure, variant_items, language):
    """Condition groups: all gates in a group hold, a build needs one group."""
    groups = []
    for variant in variant_items:
        def order(pair):
            stat = structure.get_stat_by_id(pair[0])
            return STAT_ORDER.get(stat.key, 9999) if stat else 9999

        shared = []
        exact = set(variant.min_stats_to_equip) & set(variant.max_stats_to_equip)
        for stat_id, value in sorted(exact, key=order):
            stat = structure.get_stat_by_id(stat_id)
            if stat is not None:
                shared.append('%s = %d' % (_localized_stat(
                    stat.name, language, structure.game_version), value))
        for stat_id, value in sorted(variant.min_stats_to_equip, key=order):
            text = _condition_text(structure, stat_id, value, False, language)
            if text and (stat_id, value) not in exact:
                shared.append(text)
        for stat_id, value in sorted(variant.max_stats_to_equip, key=order):
            text = _condition_text(structure, stat_id, value, True, language)
            if text and (stat_id, value) not in exact:
                shared.append(text)
        with translation.override(language):
            shared.extend(condition_texts(structure.game_version, variant))
            shared.extend(_build_wide_condition_texts(variant))

        branches = getattr(variant, 'or_conditions', None) or []
        if not branches:
            if shared:
                groups.append(shared)
            continue
        for branch in branches:
            parts = list(shared)
            for stat_id, is_max, value in sorted(
                    branch, key=lambda gate: order((gate[0],))):
                text = _condition_text(structure, stat_id, value, is_max, language)
                if text:
                    parts.append(text)
            if parts:
                groups.append(parts)

    return groups


def _get_ankama_type_aliases(ankama_type):
    normalized = (ankama_type or '').strip().lower()
    alias_map = {
        'mount': {'mount', 'mounts'},
        'mounts': {'mount', 'mounts'},
        'pet': {'pet', 'pets'},
        'pets': {'pet', 'pets'},
        'equipment': {'equipment', 'equipement', 'equipements', 'equipments'},
    }
    return alias_map.get(normalized, {normalized})


def _version_label(game_version):
    return dict(ACTIVE_GAME_VERSIONS).get(game_version, 'Dofus 3')


def _humanize_missing_slug(slug, fallback):
    value = re.sub(r'[-_]+', ' ', slug or '').strip()
    value = re.sub(r'\s+', ' ', value)
    if not value:
        return fallback
    return value[:1].upper() + value[1:]


def _resolve_missing_item_name(ankama_type, ankama_id, slug, language, current_game_version):
    fallback = _humanize_missing_slug(slug, '#%s' % ankama_id)
    target_types = _get_ankama_type_aliases(ankama_type)
    for game_version in version_keys():
        if game_version == current_game_version:
            continue
        try:
            structure = get_structure(game_version)
            for item in structure.get_concatenated_items_lists():
                item_type = (item.ankama_type or '').strip().lower()
                if item.ankama_id == ankama_id and item_type in target_types:
                    name = structure.get_item_name_in_language(item, language)
                    return name or item.or_name or item.name or fallback
        except Exception:
            continue
    return fallback


def _resolve_missing_monster_name(monster_id, slug, language, current_game_version,
                                  current_name=None):
    if current_name and not current_name.startswith('#'):
        return current_name
    fallback = _humanize_missing_slug(slug, '#%s' % monster_id)
    if not has_display_name({language: fallback}):
        fallback = '#%s' % monster_id
    for game_version in version_keys():
        if game_version == current_game_version:
            continue
        conn = None
        try:
            conn = sqlite3.connect(get_items_db_path(game_version))
            cursor = conn.cursor()
            if not _db_table_exists(cursor, 'monster_names'):
                continue
            name = _get_monster_display_name(cursor, monster_id, language)
            if (name and not name.startswith('#')
                    and has_display_name({language: name})):
                return name
        except Exception:
            continue
        finally:
            if conn is not None:
                conn.close()
    return fallback


def _resolve_missing_resource_name(subtype, ankama_id, slug, language,
                                   current_game_version, current_name=None):
    if current_name:
        return current_name
    fallback = _humanize_missing_slug(slug, '#%s' % ankama_id)
    for game_version in version_keys():
        if game_version == current_game_version:
            continue
        conn = None
        try:
            conn = sqlite3.connect(get_items_db_path(game_version))
            cursor = conn.cursor()
            if not _db_table_exists(cursor, 'item_recipe_ingredient_names'):
                continue
            cursor.execute(
                """
                SELECT COALESCE(
                    (SELECT name FROM item_recipe_ingredient_names
                     WHERE ingredient_ankama_id = ?
                       AND ingredient_subtype = ?
                       AND language = ? LIMIT 1),
                    (SELECT name FROM item_recipe_ingredient_names
                     WHERE ingredient_ankama_id = ?
                       AND ingredient_subtype = ?
                       AND language = 'en' LIMIT 1))
                """,
                (ankama_id, subtype, language, ankama_id, subtype))
            row = cursor.fetchone()
            if row and row[0]:
                return row[0]
        except Exception:
            continue
        finally:
            if conn is not None:
                conn.close()
    return fallback


def _agreeing_candidates(candidates, slug):
    """(game_version, english_name, payload) candidates naming the same entity."""
    if not candidates:
        return []
    premier = candidates[0][1]
    if all(is_same_item_name(premier, nom) for _v, nom, _p in candidates):
        return candidates
    cible = _normalized_slug(slug or '')
    if not cible:
        return []
    return [c for c in candidates
            if _normalized_slug(c[1] or '') == cible]


def _versions_carrying(kind, current_version, language, slug=None,
                       ankama_type=None, ankama_id=None, monster_id=None,
                       subtype=None, set_id=None):
    """[{label, name, url}] for every other version carrying the entity."""
    candidates = []
    try:
        for game_version, label in listed_game_versions():
            if game_version == current_version:
                continue
            if kind == 'item' and ankama_id:
                target_types = _get_ankama_type_aliases(ankama_type)
                structure = get_structure(game_version)
                for item in structure.get_concatenated_items_lists():
                    item_type = (item.ankama_type or '').strip().lower()
                    if (item.ankama_id == ankama_id and item_type in target_types
                            and not item.removed):
                        nom = structure.get_item_name_in_language(item, language)
                        candidates.append((game_version, item.name, {
                            'label': label,
                            'name': nom or item.name,
                            'url': _item_page_link(game_version,
                                                   item.ankama_type, ankama_id,
                                                   nom or item.name, language),
                        }))
                        break
            elif kind == 'monster' and monster_id:
                entry = _get_monster_core_by_id(game_version).get(monster_id)
                if entry is None:
                    continue
                names = entry.get('names') or {}
                nom = names.get(language) or names.get('en')
                if not nom:
                    continue
                candidates.append((game_version, names.get('en'), {
                    'label': label,
                    'name': nom,
                    'url': get_monster_link(monster_id, nom, game_version),
                }))
            elif kind == 'resource' and ankama_id and subtype:
                nom = _version_resource_keys(game_version).get((subtype, ankama_id))
                if not nom:
                    continue
                candidates.append((game_version, nom, {
                    'label': label,
                    'name': nom,
                    'url': get_resource_link(subtype, ankama_id, nom,
                                             game_version),
                }))
            elif kind == 'set' and set_id:
                structure = get_structure(game_version)
                item_set = structure.sets_dict.get(set_id)
                if item_set is None or not structure.get_available_set_items(item_set):
                    continue
                en = item_set.localized_names.get('en') or item_set.name
                nom = item_set.localized_names.get(language) or en
                candidates.append((game_version, en, {
                    'label': label,
                    'name': nom,
                    'url': get_set_link(set_id, nom, game_version),
                }))
    except Exception:
        logging.getLogger(__name__).exception(
            'could not list the versions carrying %s', kind)
        return []
    return [payload for _v, _nom, payload
            in _agreeing_candidates(candidates, slug)]


def _encyclopedia_missing_response(request, kind, requested_name,
                                   elsewhere=None, status=404, sets_url=None):
    """The page for an entity this version lacks, 404 or 410 for a set the game removed; elsewhere lists the versions that carry it."""
    t = _ui_text()
    game_version = getattr(request, 'game_version', 'dofus3')
    version_label = _version_label(game_version)
    game_name = get_game_version(game_version).game_name
    title = t['missing_%s_title' % kind]
    message = t['missing_%s_message' % kind] % {
        'name': requested_name,
        'version': version_label,
        'game': game_name,
    }
    encyclopedia_url = version_reverse(request, 'encyclopedia')
    canonical_url = _absolute_versioned_url('/encyclopedia/', game_version)
    # No leaf: the missing page has no url of its own
    breadcrumb_jsonld = _breadcrumb_jsonld([
        ('Dofus Fashionista', _absolute_versioned_url('/')),
        (t.get('title') or 'Encyclopedia', canonical_url),
    ])
    response = set_response(
        request,
        'chardata/encyclopedia_missing.html',
        {
            'request': request,
            'char_id': 0,
            't': t,
            'canonical_url': canonical_url,
            'noindex': True,
            'breadcrumb_jsonld': breadcrumb_jsonld,
            'missing': {
                'title': title,
                'message': message,
                'name': requested_name,
                'version_label': version_label,
                'encyclopedia_url': encyclopedia_url,
                'cta_label': t['missing_back_to_encyclopedia'],
                'elsewhere': elsewhere or [],
                'elsewhere_label': t['missing_available_in'],
                'sets_url': sets_url,
                'sets_label': t['missing_sets_link'] % {'game': game_name},
            },
        })
    response.status_code = status
    return response


# Icons by ankama id; dofus3 and beta share an id space, the others get a subdirectory
_INGREDIENT_ICON_DIRS = {'dofus3': '', 'beta': '', 'touch': 'touch/',
                         'retro': 'retro/', 'dofus2': 'dofus2/'}
_INGREDIENT_ICON_DIRS['touchbeta'] = _INGREDIENT_ICON_DIRS['touch']
_INGREDIENT_ICON_DIRS['retrobeta'] = _INGREDIENT_ICON_DIRS['retro']
_resource_search_index_cache = {}


_ingredient_icon_ids_cache = {}


def _ingredient_icon_ids(game_version):
    """Ids with a local ingredient icon, listed once per process."""
    subdir = _INGREDIENT_ICON_DIRS.get(game_version)
    if subdir is None:
        return frozenset()
    cached = _ingredient_icon_ids_cache.get(subdir)
    if cached is None:
        cached = frozenset(
            int(name.split('-')[0])
            for name in list_static_dir('chardata/resources/%s60x60' % subdir)
            if name.endswith('-60-60.png') and name.split('-')[0].isdigit())
        _ingredient_icon_ids_cache[subdir] = cached
    return cached


RECIPE_LOCAL_TYPES = ('equipment', 'mount', 'pet')


def _recipe_lookups(cursor, recipe_rows, language, has_recipe_names_table):
    """Ingredient names and the items they point at, in two queries."""
    pairs = [(row[1], row[2]) for row in recipe_rows]
    names = {}
    if pairs and has_recipe_names_table:
        holes = ','.join('(?,?)' * 1 for _ in pairs)
        flat = [value for pair in pairs for value in pair]
        rows = cursor.execute(
            """
            SELECT ingredient_ankama_id, ingredient_subtype, language, name
            FROM item_recipe_ingredient_names
            WHERE language IN (?, 'en')
              AND (ingredient_ankama_id, ingredient_subtype) IN (VALUES %s)
            """ % holes, [language] + flat).fetchall()
        english = {}
        for ankama_id, subtype, lang, name in rows:
            target = names if lang == language else english
            target.setdefault((ankama_id, subtype), name)
        for key, name in english.items():
            names.setdefault(key, name)

    local = {}
    wanted = {(row[1], (row[2] or '').lower()) for row in recipe_rows}
    ids = sorted({ankama_id for ankama_id, subtype in wanted})
    if ids:
        holes = ','.join('?' * len(ids))
        types = ','.join('?' * len(RECIPE_LOCAL_TYPES))
        rows = cursor.execute(
            """
            SELECT ankama_id, ankama_type, id, name, dofustouch FROM items
            WHERE ankama_id IN (%s) AND ankama_type IN (%s)
              AND COALESCE(removed, 0) = 0
            ORDER BY dofustouch ASC
            """ % (holes, types), ids + list(RECIPE_LOCAL_TYPES)).fetchall()
        for row in rows:
            local.setdefault((row[0], row[1]), row)
    return names, local


def _ingredient_icon_url(game_version, ankama_id):
    subdir = _INGREDIENT_ICON_DIRS.get(game_version)
    if subdir is None or ankama_id not in _ingredient_icon_ids(game_version):
        return None
    return static('chardata/resources/%s60x60/%d-60-60.png' % (subdir, ankama_id))


# Dofus 2 has no monster artwork and must not borrow another version's
_MONSTER_IMAGE_DIRS = {'dofus3': '', 'beta': '', 'dofus2': None, 'touch': 'touch/',
                       'retro': 'retro/'}
_MONSTER_IMAGE_DIRS['touchbeta'] = _MONSTER_IMAGE_DIRS['touch']
_MONSTER_IMAGE_DIRS['retrobeta'] = _MONSTER_IMAGE_DIRS['retro']
_monster_image_ids_cache = {}


def _monster_image_ids(game_version):
    """Ids with local monster artwork, listed once per process."""
    subdir = _MONSTER_IMAGE_DIRS.get(game_version)
    if subdir is None:
        return frozenset()
    cached = _monster_image_ids_cache.get(subdir)
    if cached is None:
        cached = frozenset(
            int(name[:-5])
            for name in list_static_dir('chardata/monsters/%s96' % subdir)
            if name.endswith('.webp') and name[:-5].isdigit())
        _monster_image_ids_cache[subdir] = cached
    return cached


def _monster_image_url(game_version, monster_id):
    if monster_id in _monster_image_ids(game_version):
        subdir = _MONSTER_IMAGE_DIRS[game_version]
        return static('chardata/monsters/%s96/%d.webp' % (subdir, monster_id))
    return None


def _get_resource_search_index(game_version):
    cached = _resource_search_index_cache.get(game_version)
    if cached is not None:
        return cached

    conn = None
    try:
        conn = sqlite3.connect(get_items_db_path(game_version))
        cursor = conn.cursor()
        cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'item_recipe_ingredient_names'")
        if cursor.fetchone() is None:
            _resource_search_index_cache[game_version] = []
            return []
        rows = cursor.execute(
            """SELECT ingredient_ankama_id, ingredient_subtype, language, name
               FROM item_recipe_ingredient_names""").fetchall()
    except sqlite3.Error:
        return []
    finally:
        if conn is not None:
            conn.close()

    names_by_key = {}
    for ankama_id, subtype, row_lang, name in rows:
        if not name or not row_lang:
            continue
        names_by_key.setdefault((ankama_id, subtype), {})[row_lang] = name

    entries = []
    for (ankama_id, subtype), names in names_by_key.items():
        normalized_names = [_normalized_text(name) for name in names.values() if name]
        if not normalized_names:
            continue
        entries.append({
            'ankama_id': ankama_id,
            'subtype': subtype,
            'names': names,
            'normalized_names': normalized_names,
            'search_blob': ' '.join(normalized_names),
        })
    _resource_search_index_cache[game_version] = entries
    return entries


_version_item_keys_cache = {}


def _version_item_keys(game_version):
    """(ankama_type, ankama_id) -> name for everything in a version's pool."""
    cached = _version_item_keys_cache.get(game_version)
    if cached is not None:
        return cached
    keys = {}
    conn = None
    try:
        conn = sqlite3.connect(get_items_db_path(game_version))
        for ankama_type, ankama_id, name in conn.execute(
                "SELECT ankama_type, ankama_id, name FROM items "
                "WHERE ankama_id IS NOT NULL AND ankama_type IS NOT NULL "
                "AND COALESCE(removed, 0) = 0"):
            keys[(ankama_type, ankama_id)] = name
    except sqlite3.Error:
        keys = {}
    finally:
        if conn is not None:
            conn.close()
    _version_item_keys_cache[game_version] = keys
    return keys


_item_groups_cache = {}


def forget_structure_caches():
    _light_core_cache.clear()
    _light_index_cache.clear()
    _item_groups_cache.clear()


def _item_groups(structure):
    """Rows of each item by group key, grouped as the item page groups them."""
    key = id(structure)
    groups = _item_groups_cache.get(key)
    if groups is None:
        groups = {}
        for item in structure.get_concatenated_items_lists():
            groups.setdefault(_get_item_group_key(item), []).append(item)
        _item_groups_cache[key] = groups
    return groups


def _item_page_link(game_version, ankama_type, ankama_id, name, language):
    """Address of an item page as that page names itself in `language`, None for a removed item."""
    if not ankama_type or not ankama_id:
        return None
    structure = get_structure(game_version)
    group_key = ('ankama', ankama_type.strip().lower(), int(ankama_id))
    variants = _item_groups(structure).get(group_key)
    if variants:
        if all(variant.removed for variant in variants):
            return None
        name = _get_display_name_for_group(structure, variants, language) or name
    with translation.override(language):
        return get_item_link(ankama_type, ankama_id, name,
                             game_version=game_version)


def _other_versions_with_item(current_version, ankama_type, ankama_id, name,
                              language=None):
    """Cross-version item links; only Dofus 3 and Beta share ids, so names must match."""
    if not ankama_type or not ankama_id:
        return []
    links = []
    # Compare on the english name both pools store
    here = _version_item_keys(current_version).get((ankama_type, ankama_id))
    for game_version, label in listed_game_versions():
        if game_version == current_version:
            continue
        there = _version_item_keys(game_version).get((ankama_type, ankama_id))
        if is_same_item_name(here, there):
            if language is None:
                url = get_item_link(ankama_type, ankama_id, name,
                                    game_version=game_version)
            else:
                url = _item_page_link(game_version, ankama_type, ankama_id,
                                      name, language)
            links.append({'label': label, 'url': url})
    return links


_version_resource_keys_cache = {}


def _version_resource_keys(game_version):
    """(subtype, ankama_id) -> english name, for ingredients used in a recipe."""
    cached = _version_resource_keys_cache.get(game_version)
    if cached is not None:
        return cached
    keys = {}
    conn = None
    try:
        conn = sqlite3.connect(get_items_db_path(game_version))
        cursor = conn.cursor()
        if (_db_table_exists(cursor, 'item_recipes')
                and _db_table_exists(cursor, 'item_recipe_ingredient_names')):
            for subtype, ankama_id, name in cursor.execute(
                    """SELECT DISTINCT r.ingredient_subtype, r.ingredient_ankama_id,
                              n.name
                       FROM item_recipes r
                       JOIN item_recipe_ingredient_names n
                         ON n.ingredient_ankama_id = r.ingredient_ankama_id
                        AND n.ingredient_subtype = r.ingredient_subtype
                      WHERE n.language = 'en'"""):
                keys[(subtype, ankama_id)] = name
    except sqlite3.Error:
        keys = {}
    finally:
        if conn is not None:
            conn.close()
    _version_resource_keys_cache[game_version] = keys
    return keys


_resource_names_by_key_cache = {}


def _resource_names_by_key(game_version):
    """(ankama_id, subtype) -> {language: name} for a version's ingredients."""
    cached = _resource_names_by_key_cache.get(game_version)
    if cached is None:
        cached = {(entry['ankama_id'], entry['subtype']): entry['names']
                  for entry in _get_resource_search_index(game_version)}
        _resource_names_by_key_cache[game_version] = cached
    return cached


def _other_versions_with_resource(current_version, subtype, ankama_id, name,
                                  language=None):
    """Cross-version resource links; ingredient ids collide, so names must match."""
    links = []
    here = _version_resource_keys(current_version).get((subtype, ankama_id))
    for game_version, label in listed_game_versions():
        if game_version == current_version:
            continue
        there = _version_resource_keys(game_version).get((subtype, ankama_id))
        if is_same_item_name(here, there):
            name_there = name
            if language is not None:
                names = _resource_names_by_key(game_version).get(
                    (ankama_id, subtype)) or {}
                name_there = names.get(language) or names.get('en') or name
            links.append({
                'label': label,
                'url': get_resource_link(subtype, ankama_id, name_there,
                                         game_version),
            })
    return links


def _set_item_ankama_ids(structure, item_set):
    """Ankama ids of a set's items."""
    ids = set()
    for item_id in structure.get_available_set_items(item_set):
        item = structure.get_item_by_id(item_id)
        ankama_id = getattr(item, 'ankama_id', None)
        if ankama_id:
            ids.add(ankama_id)
    return ids


def _other_versions_with_set(current_version, set_id, language):
    """Cross-version set links; set ids collide (11 is Cawwot on dofus3, Wabbit on Retro)."""
    current_structure = get_structure(current_version)
    current_set = current_structure.sets_dict.get(set_id)
    if current_set is None or not getattr(current_set, 'items', None):
        return []
    current_ids = _set_item_ankama_ids(current_structure, current_set)
    current_en = _normalized_text(
        current_set.localized_names.get('en') or current_set.name or '')
    links = []
    for game_version, label in listed_game_versions():
        if game_version == current_version:
            continue
        other_structure = get_structure(game_version)
        item_set = other_structure.sets_dict.get(set_id)
        if item_set is None or not other_structure.get_available_set_items(item_set):
            continue
        other_en = _normalized_text(
            item_set.localized_names.get('en') or item_set.name or '')
        other_ids = _set_item_ankama_ids(other_structure, item_set)
        union = current_ids | other_ids
        same_name = bool(current_en) and current_en == other_en
        enough_overlap = bool(union) and len(current_ids & other_ids) >= 0.5 * len(union)
        if not (same_name or enough_overlap):
            continue
        name = (item_set.localized_names.get(language)
                or item_set.localized_names.get('en') or item_set.name)
        if not name:
            continue
        links.append({
            'label': label,
            'url': get_set_link(set_id, name, game_version=game_version),
            'item_count': len(other_ids),
        })
    return links


def _search_resources(game_version, normalized_search, language, limit=48):
    """Ingredients matching the search: (entries capped at limit, total)."""
    if not normalized_search:
        return [], 0

    hits = []
    for entry in _get_resource_search_index(game_version):
        if normalized_search not in entry['search_blob']:
            continue
        names = entry['names']
        display = names.get(language) or names.get('en') or next(iter(names.values()))
        hits.append({
            'name': display,
            'starts': any(name.startswith(normalized_search)
                          for name in entry['normalized_names']),
            'subtype': entry['subtype'],
            'ankama_id': entry['ankama_id'],
        })
    hits.sort(key=lambda h: (not h['starts'], (h['name'] or '').lower()))
    return [{
        'name': h['name'],
        'url': get_resource_link(h['subtype'], h['ankama_id'], h['name'], game_version),
        'image_url': _ingredient_icon_url(game_version, h['ankama_id']),
    } for h in hits[:limit]], len(hits)


def _search_monsters(game_version, normalized_search, language, limit=48):
    """Monsters matching the search: (entries capped at limit, total)."""
    if not normalized_search:
        return [], 0
    hits = []
    for monster in _get_monster_index(game_version, language):
        if normalized_search not in monster['search_blob']:
            continue
        hits.append({
            'name': monster['name'],
            'starts': any(alias.startswith(normalized_search)
                          for alias in monster['name_aliases']),
            'url': monster['url'],
            'id': monster.get('id'),
        })
    hits.sort(key=lambda h: (not h['starts'], (h['name'] or '').lower()))
    entries = hits[:limit]
    for h in entries:
        del h['starts']
        monster_id = h.pop('id')
        h['image_url'] = (_monster_image_url(game_version, monster_id)
                          if monster_id is not None else None)
    return entries, len(hits)


def _get_item_extra_info(representative_item, language, t, game_version='dofus3',
                         variant_items=None):
    default_data = {
        'description': None,
        'pods': None,
        'recipe': [],
        'used_in': [],
        'drops': [],
        'craft_job': None,
    }

    if representative_item is None:
        return default_data

    drop_item_ids = sorted({
        int(item.id) for item in (variant_items or [representative_item])
        if item is not None and getattr(item, 'id', None) is not None
    })

    conn = None
    try:
        conn = sqlite3.connect(get_items_db_path(game_version))
        cursor = conn.cursor()

        cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'item_descriptions'"
        )
        if cursor.fetchone() is not None:
            cursor.execute(
                "SELECT description FROM item_descriptions WHERE item = ? AND language = ?",
                (representative_item.id, language),
            )
            row = cursor.fetchone()
            if row is None and language != 'en':
                cursor.execute(
                    "SELECT description FROM item_descriptions WHERE item = ? AND language = 'en'",
                    (representative_item.id,),
                )
                row = cursor.fetchone()
            if row is not None:
                default_data['description'] = row[0]

        cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'item_extra_info'"
        )
        if cursor.fetchone() is not None:
            cursor.execute(
                "SELECT pods FROM item_extra_info WHERE item = ?",
                (representative_item.id,),
            )
            row = cursor.fetchone()
            if row is not None:
                default_data['pods'] = row[0]

        cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'item_recipes'"
        )
        has_recipe_table = cursor.fetchone() is not None
        cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'item_recipe_ingredient_names'"
        )
        has_recipe_names_table = cursor.fetchone() is not None

        if has_recipe_table:
            cursor.execute(
                """
                SELECT position, ingredient_ankama_id, ingredient_subtype, quantity
                FROM item_recipes
                WHERE item = ?
                ORDER BY position ASC
                """,
                (representative_item.id,),
            )
            recipe_rows = cursor.fetchall()
            ingredient_names, local_items = _recipe_lookups(
                cursor, recipe_rows, language, has_recipe_names_table)

            for _, ingredient_ankama_id, ingredient_subtype, quantity in recipe_rows:
                ingredient_name = ingredient_names.get(
                    (ingredient_ankama_id, ingredient_subtype))

                resolved_ingredient = ingredient_name is not None
                if not ingredient_name:
                    ingredient_name = '%s #%s' % (t['recipe_unknown_ingredient'], ingredient_ankama_id)

                local_item_url = None
                local_item_types = {
                    'equipment': 'equipment',
                    'mounts': 'mount',
                    'mount': 'mount',
                    'pet': 'pet',
                    'pets': 'pet',
                }
                local_type = local_item_types.get((ingredient_subtype or '').lower())
                if local_type:
                    local_item = local_items.get((ingredient_ankama_id, local_type))
                    if local_item is not None:
                        local_name = local_item[3]
                        local_item_url = get_item_link(local_item[1], local_item[0], local_name, game_version)

                # Not an item we carry: link its resource page
                resource_url = None
                if local_item_url is None and resolved_ingredient:
                    resource_url = get_resource_link(
                        ingredient_subtype, ingredient_ankama_id, ingredient_name, game_version)

                ingredient_image = _ingredient_icon_url(game_version,
                                                        ingredient_ankama_id)

                default_data['recipe'].append({
                    'name': ingredient_name,
                    'quantity': quantity,
                    'subtype': ingredient_subtype,
                    'ankama_id': ingredient_ankama_id,
                    'local_item_url': local_item_url,
                    'resource_url': resource_url,
                    'image_url': ingredient_image,
                })

            if (getattr(representative_item, 'ankama_id', None)
                    and getattr(representative_item, 'ankama_type', None)):
                ingredient_subtypes = sorted(_get_ankama_type_aliases(
                    representative_item.ankama_type))
                placeholders = ', '.join('?' for _ in ingredient_subtypes)
                cursor.execute(
                    """
                    SELECT DISTINCT i.ankama_id, i.ankama_type, i.name, i.level, it.name,
                           COALESCE(
                               (SELECT item_names.name
                                FROM item_names
                                WHERE item_names.item = i.id
                                  AND item_names.language = ?
                                LIMIT 1),
                               (SELECT item_names.name
                                FROM item_names
                                WHERE item_names.item = i.id
                                  AND item_names.language = 'en'
                                LIMIT 1),
                               i.name
                           ) AS localized_name
                    FROM item_recipes r
                    JOIN items i ON i.id = r.item
                    LEFT JOIN item_types it ON it.id = i.type
                    WHERE r.ingredient_ankama_id = ?
                      AND r.ingredient_subtype IN (%s)
                      AND COALESCE(i.removed, 0) = 0
                    ORDER BY i.level DESC, localized_name ASC
                    """ % placeholders,
                    (language, representative_item.ankama_id) + tuple(ingredient_subtypes))
                for (item_ankama_id, item_ankama_type, item_name, item_level,
                     item_type_name, localized_item_name) in cursor.fetchall():
                    default_data['used_in'].append({
                        'name': localized_item_name,
                        'level': item_level,
                        'type_name': _piece_label(item_type_name, item_ankama_type, language),
                        'url': get_item_link(item_ankama_type, item_ankama_id,
                                             localized_item_name, game_version=game_version),
                        'image_url': static(get_image_url(
                            item_type_name, item_name, game_version)),
                    })

        cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'item_craft_jobs'"
        )
        if cursor.fetchone() is not None:
            # Job 1 ("Base") is Ankama's placeholder, not a profession
            cursor.execute(
                """
                SELECT cj.level,
                       (SELECT name FROM job_names
                        WHERE job_ankama_id = cj.job_ankama_id AND language = ?),
                       (SELECT name FROM job_names
                        WHERE job_ankama_id = cj.job_ankama_id AND language = 'en')
                FROM item_craft_jobs cj
                WHERE cj.item = ? AND cj.job_ankama_id != 1
                """,
                (language, representative_item.id),
            )
            row = cursor.fetchone()
            if row is not None:
                level, name_loc, name_en = row
                job_name = name_loc or name_en
                if job_name:
                    default_data['craft_job'] = {'name': job_name, 'level': level}

        cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'item_drops'"
        )
        if cursor.fetchone() is not None and drop_item_ids:
            placeholders = ', '.join('?' for _ in drop_item_ids)
            cursor.execute(
                """
                SELECT d.monster_ankama_id, MAX(d.rate) AS rate,
                       (SELECT name FROM monster_names
                        WHERE monster_ankama_id = d.monster_ankama_id AND language = ?),
                       (SELECT name FROM monster_names
                        WHERE monster_ankama_id = d.monster_ankama_id AND language = 'en'),
                       MIN(COALESCE(d.conditions, '')) AS conditions
                FROM item_drops d
                WHERE d.item IN (%s)
                GROUP BY d.monster_ankama_id
                ORDER BY rate DESC
                """ % placeholders,
                (language,) + tuple(drop_item_ids),
            )
            drop_rows = cursor.fetchall()
            level_spans = _monster_level_spans(
                cursor, [row[0] for row in drop_rows])
            drops_ui = _monster_ui_text()
            level_label = drops_ui['level_label']
            for monster_id, rate, name_loc, name_en, conditions in drop_rows:
                monster_name = name_loc or name_en or ('#%s' % monster_id)
                span = level_spans.get(monster_id)
                default_data['drops'].append({
                    'name': monster_name,
                    'rate': rate,
                    'url': get_monster_link(monster_id, monster_name, game_version),
                    'level': _drop_level_text(span, level_label),
                    'level_min': span[0] if span else None,
                    # MIN gives '' when any drop has no condition
                    'has_conditions': bool(conditions),
                    'conditions_text': _drop_conditions_text(conditions, drops_ui),
                })
            default_data['drops'].sort(
                key=lambda d: (-d['rate'],
                               d['level_min'] if d['level_min'] is not None else 10 ** 9))

    except Exception:
        return default_data
    finally:
        if conn is not None:
            conn.close()

    return default_data


MAX_ORDER_ROWS = 12
MAX_STAT_ROWS = 12


def encyclopedia(request):
    structure = get_structure()
    language = get_supported_language()
    game_version = getattr(request, 'game_version', 'dofus3')
    t = _ui_text()

    search_text = (request.GET.get('q') or '').strip()
    selected_type = (request.GET.get('type') or '').strip()
    min_level = safe_int(request.GET.get('min_level'), None)
    max_level = safe_int(request.GET.get('max_level'), None)

    selected_stat_filters = []
    selected_stat_rows = []
    selected_stat_orders = []
    selected_order_rows = []

    stat_keys = request.GET.getlist('stat_key')
    stat_mins = request.GET.getlist('stat_min')

    if not stat_keys and not stat_mins:
        # Backward compatibility with earlier indexed query params.
        idx = 1
        while idx <= MAX_STAT_ROWS and (('stat%d' % idx) in request.GET
                                        or ('stat%d_min' % idx) in request.GET):
            stat_keys.append(request.GET.get('stat%d' % idx, ''))
            stat_mins.append(request.GET.get('stat%d_min' % idx, ''))
            idx += 1

    row_count = min(max(len(stat_keys), len(stat_mins), 1), MAX_STAT_ROWS)
    for idx in range(row_count):
        stat_key = (stat_keys[idx] if idx < len(stat_keys) else '').strip()
        stat_min_raw = (stat_mins[idx] if idx < len(stat_mins) else '').strip()
        stat_min = safe_int(stat_min_raw, None)

        if stat_key and not _is_searchable_stat_key(stat_key):
            stat_key = ''

        selected_stat_rows.append({
            'key': stat_key,
            'min': '' if stat_min_raw == '' else stat_min_raw,
        })
        if stat_key and stat_min is not None and stat_min > 0 and _is_searchable_stat_key(stat_key):
            selected_stat_filters.append((stat_key, stat_min))

    order_keys = []
    order_dirs = []

    order_rows_json = (request.GET.get('order_rows_json') or '').strip()
    if order_rows_json:
        try:
            parsed_rows = json.loads(order_rows_json)
            if isinstance(parsed_rows, list):
                # DATA_UPLOAD_MAX_NUMBER_FIELDS does not cap JSON rows
                for row in parsed_rows[:MAX_ORDER_ROWS]:
                    if not isinstance(row, dict):
                        continue
                    order_keys.append(str(row.get('key', '')).strip())
                    order_dirs.append(str(row.get('dir', '')).strip().lower())
        except (TypeError, ValueError):
            order_keys = []
            order_dirs = []

    if not order_keys and not order_dirs:
        order_keys = request.GET.getlist('order_key')
        order_dirs = request.GET.getlist('order_dir')

    if not order_keys and not order_dirs:
        # Backward compatibility for earlier single-field ordering params.
        legacy_order_key = (request.GET.get('order_stat') or '').strip()
        legacy_order_dir = (request.GET.get('order_direction') or '').strip().lower()
        if legacy_order_key or legacy_order_dir:
            order_keys = [legacy_order_key]
            order_dirs = [legacy_order_dir]

    order_row_count = min(max(len(order_keys), len(order_dirs), 1), MAX_ORDER_ROWS)
    for idx in range(order_row_count):
        order_key = (order_keys[idx] if idx < len(order_keys) else '').strip()
        order_dir = (order_dirs[idx] if idx < len(order_dirs) else '').strip().lower()

        if order_key and not _is_searchable_stat_key(order_key):
            order_key = ''
        if order_dir not in ('asc', 'desc'):
            order_dir = 'desc'

        selected_order_rows.append({
            'key': order_key,
            'dir': order_dir,
        })

        if order_key and _is_searchable_stat_key(order_key):
            selected_stat_orders.append((order_key, order_dir))

    normalized_search = _normalized_text(search_text) if search_text else ''
    resource_results = []
    monster_results = []
    resource_total = 0
    monster_total = 0
    if normalized_search:
        resource_results, resource_total = _search_resources(
            game_version, normalized_search, language)
        monster_results, monster_total = _search_monsters(
            game_version, normalized_search, language)
    filtered_items = []
    for entry in _get_light_index(structure, language):
        if selected_type and entry['raw_type_name'] != selected_type:
            continue
        if min_level is not None and entry['level'] < min_level:
            continue
        if max_level is not None and entry['level'] > max_level:
            continue
        if normalized_search and normalized_search not in entry['search_blob']:
            continue

        stats_map = entry['stats_map']
        stat_filter_failed = False
        for stat_key, stat_min in selected_stat_filters:
            if stats_map.get(stat_key, 0) < stat_min:
                stat_filter_failed = True
                break
        if stat_filter_failed:
            continue
        filtered_items.append(entry)

    if selected_stat_orders:
        def _sort_key(entry):
            values = []
            for stat_key, order_dir in selected_stat_orders:
                stat_value = entry['stats_map'].get(stat_key, 0)
                values.append(stat_value if order_dir == 'asc' else -stat_value)
            values.append(-entry['level'])
            values.append((entry['name'] or '').lower())
            return tuple(values)

        filtered_items = sorted(filtered_items, key=_sort_key)
    else:
        filtered_items = sorted(filtered_items, key=lambda entry: (-entry['level'], (entry['name'] or '').lower()))

    # 39 fills a 3-column grid exactly.
    paginator = Paginator(filtered_items, 39)
    page = request.GET.get('page', 1)
    try:
        page_obj = paginator.page(page)
    except PageNotAnInteger:
        page_obj = paginator.page(1)
    except EmptyPage:
        page_obj = paginator.page(paginator.num_pages)

    # Full cards for the current page only
    cards = []
    for entry in page_obj.object_list:
        item = entry['item']
        display_name = entry['name']
        type_name = entry['raw_type_name']
        item_set = None
        if getattr(item, 'set', None) is not None:
            item_set = (structure.sets_dict.get(item.set)
                        or structure.dt_sets_dict.get(item.set))
        cards.append({
            'id': item.id,
            'ankama_id': item.ankama_id,
            'ankama_type': item.ankama_type,
            'name': display_name,
            'or_name': item.or_name,
            'level': item.level,
            'type_name': _piece_label(type_name, item.ankama_type, language),
            'image_url': static(get_image_url(type_name, item.name, game_version)),
            'detail_url': get_item_link(item.ankama_type, item.ankama_id,
                                        display_name, game_version=game_version),
            'set_id': item_set.id if item_set else None,
            'set_name': (item_set.localized_names.get(language)
                         or item_set.localized_names.get('en') or item_set.name) if item_set else None,
            'set_url': get_set_link(
                item_set.id,
                (item_set.localized_names.get(language)
                 or item_set.localized_names.get('en') or item_set.name),
                game_version=game_version) if item_set else None,
            'stat_lines': _get_stat_lines(structure, item, language),
            'stats_map': entry['stats_map'],
        })
    page_obj.object_list = cards

    query_without_page = request.GET.copy()
    if 'page' in query_without_page:
        del query_without_page['page']
    page_query_prefix = query_without_page.urlencode()
    if page_query_prefix:
        page_query_prefix = '%s&' % page_query_prefix

    stat_options = [
        {
            'key': stat.key,
            'name': _localized_label(structure.get_stat_by_key(stat.key).name, language),
            'icon_url': _get_stat_icon_url(stat.key) or '',
        }
        for stat in structure.get_stats_list()
        if _is_searchable_stat_key(stat.key)
    ]
    stat_options = sorted(stat_options, key=lambda entry: STAT_ORDER.get(entry['key'], 9999))

    type_options = [
        {
            'value': type_name,
            'label': _localized_label(type_name, language),
        }
        for type_name in type_names_for(game_version)
    ]

    return set_response(
        request,
        'chardata/encyclopedia.html',
        {
            'request': request,
            'char_id': 0,
            't': t,
            'mt': _monster_ui_text(),
            'canonical_url': _paginated_canonical(
                request, '/encyclopedia/', game_version, page_obj),
            'breadcrumb_jsonld': _breadcrumb_jsonld([
                ('Dofus Fashionista', _absolute_versioned_url('/')),
                (t.get('title') or 'Encyclopedia',
                 _paginated_canonical(request, '/encyclopedia/', game_version,
                                      page_obj)),
            ]),
            'items_page': page_obj,
            'page_links': pagination_items(page_obj),
            'items_count': len(filtered_items),
            'resource_results': resource_results,
            'monster_results': monster_results,
            'resource_total': resource_total,
            'monster_total': monster_total,
            'result_family_count': sum(
                1 for hits in (filtered_items, resource_results, monster_results)
                if hits),
            'search_text': search_text,
            'selected_type': selected_type,
            'min_level': '' if min_level is None else min_level,
            'max_level': '' if max_level is None else max_level,
            'type_options': type_options,
            'selected_stat_filters': selected_stat_filters,
            'selected_stat_rows': selected_stat_rows,
            'selected_order_rows': selected_order_rows,
            'stat_options': stat_options,
            'page_query_prefix': page_query_prefix,
        },
    )


def encyclopedia_set(request, set_id, slug=None):
    structure = get_structure()
    language = get_supported_language()
    t = _ui_text()

    set_id = safe_int(set_id, None)
    # sets_dict holds the bonus-bearing set.
    item_set = None
    if set_id is not None:
        item_set = structure.sets_dict.get(set_id) or structure.dt_sets_dict.get(set_id)
    if item_set is None or structure.is_hidden_set(item_set):
        game_version = getattr(request, 'game_version', 'dofus3')
        retired_name = retired_set_name(game_version, set_id, language)
        if retired_name is not None:
            return _encyclopedia_missing_response(
                request, 'retired_set', retired_name, status=410,
                sets_url=version_reverse(request, 'encyclopedia_sets'))
        return _encyclopedia_missing_response(
            request, 'set', slug or set_id,
            elsewhere=_versions_carrying(
                'set', game_version, language, slug=slug, set_id=set_id))

    game_version = getattr(request, 'game_version', 'dofus3')

    # The slug names the language
    url_language = language_from_stale_slug(slug, _normalized_slug,
                                            item_set.localized_names,
                                            preferred=reader_language(request, language))
    guessed_language = url_language is None
    if url_language is None:
        url_language = language
    elif url_language != language:
        translation.activate(url_language)
        language = url_language
        t = _ui_text()

    set_name = (item_set.localized_names.get(language)
                or item_set.localized_names.get('en') or item_set.name)
    moved = redirect_to_own_address(
        request, lambda: get_set_link(set_id, set_name, game_version=game_version),
        language, guessed_language)
    if moved is not None:
        return moved
    canonical_path = get_set_link(set_id, set_name, game_version=game_version)
    canonical_url = 'https://dofusfashionista.gg' + (canonical_path or '/encyclopedia/sets/')
    alternate_urls = build_alternate_urls(
        lambda name: get_set_link(set_id, name, game_version=game_version),
        item_set.localized_names, 'https://dofusfashionista.gg',
        _normalized_slug)
    redirect_to = redirect_target_for_user(request, url_language, alternate_urls)
    if redirect_to:
        return mark_varies_on_cookie(redirect(redirect_to))
    encyclopedia_url = _absolute_versioned_url('/encyclopedia/', game_version)
    breadcrumb_jsonld = _breadcrumb_jsonld([
        ('Dofus Fashionista', _absolute_versioned_url('/')),
        (t.get('title') or 'Encyclopedia', encyclopedia_url),
        (str(_('All sets')), _absolute_versioned_url('/encyclopedia/sets/', game_version)),
        (set_name, canonical_url),
    ])

    _set_items = _get_set_items(structure, item_set, language, game_version)
    _set_bonuses = _get_set_bonuses(structure, item_set, language)

    return set_response(
        request,
        'chardata/encyclopedia_set.html',
        {
            'request': request,
            'char_id': 0,
            't': t,
            'canonical_url': canonical_url,
            'alternate_urls': alternate_urls,
            'breadcrumb_jsonld': breadcrumb_jsonld,
            'set_name': set_name,
            # Read back by the quick start through get_set_by_id
            'set_id': item_set.id,
            'set_items': _set_items,
            'set_bonuses': _set_bonuses,
            'workshop_add_set_url': version_reverse(
                request, 'workshop_add_set', set_id=item_set.id),
            'level_title_detail': _level_title_detail(_set_items),
            'builds_using': _get_builds_using_set(
                [card['ankama_id'] for card in _set_items], game_version),
            'builds_using_label': t['builds_using_set_label'],
            'seo_description': _set_seo_description(
                set_name, _set_items, _set_bonuses),
            'other_versions': _other_versions_with_set(game_version, set_id, language),
        },
    )


MOST_USED_PER_SLOT = 10


def _popularity_computed_on():
    """Day the counts were last rebuilt, or None."""
    try:
        from chardata.models import SiteSetting
        ligne = SiteSetting.objects.filter(
            key='item_popularity_computed_at').first()
        return ligne.value if ligne and ligne.value else None
    except Exception:
        return None


def encyclopedia_most_used(request):
    """Most worn items per slot; the share is of builds at or above the item level."""
    game_version = getattr(request, 'game_version', 'dofus3')
    structure = get_structure(game_version)
    language = get_supported_language()
    from chardata.models import ItemPopularity

    try:
        lignes = list(ItemPopularity.objects.filter(game_version=game_version))
    except Exception:
        lignes = []

    par_slot = {}
    couverture = 0
    for ligne in lignes:
        couverture = max(couverture, ligne.eligible or 0)
        part = ligne.share
        if part is None:
            continue
        item = structure.get_item_by_ankama_id(ligne.ankama_id)
        if item is None:
            continue
        type_name = structure.get_type_name_by_id(item.type)
        if not type_name:
            continue
        nom = structure.get_item_name_in_language(item, language) or item.name
        lien = _item_page_link(game_version, item.ankama_type, item.ankama_id,
                               nom, language)
        if not lien:
            continue
        par_slot.setdefault(type_name, []).append({
            'name': nom,
            'level': item.level,
            'url': lien,
            'image_url': static(get_image_url(type_name, item.name, game_version)),
            'part': round(part, 1),
            'share': _written_share(part),
            'builds': ligne.builds,
        })

    # Headline: highest share across all slots
    tete = None
    slots = []
    for type_name in type_names_for(game_version):
        objets = par_slot.get(type_name)
        if not objets:
            continue
        objets.sort(key=lambda o: -o['part'])
        premier = objets[0]
        if tete is None or premier['part'] > tete['part']:
            tete = premier
        slots.append({
            'label': _localized_label(type_name, language),
            'items': objets[:MOST_USED_PER_SLOT],
        })

    t_ui = _ui_text()
    return set_response(
        request,
        'chardata/encyclopedia_most_used.html',
        {
            'request': request,
            'char_id': 0,
            't': t_ui,
            'slots': slots,
            'builds_counted': '{:,}'.format(couverture).replace(',', ' '),
            'computed_on': _popularity_computed_on(),
            'headline': tete,
            'canonical_url': 'https://dofusfashionista.gg%s' % request.path,
            'breadcrumb_jsonld': _breadcrumb_jsonld([
                ('Dofus Fashionista', _absolute_versioned_url('/')),
                (t_ui.get('title') or 'Encyclopedia',
                 _absolute_versioned_url('/encyclopedia/', 'dofus3')),
                (str(_('The Most Used Dofus Items in Calculated Builds')),
                 'https://dofusfashionista.gg%s' % request.path),
            ]),
        },
    )


SET_SORTS = ('name', 'level')


def encyclopedia_sets(request):
    structure = get_structure()
    language = get_supported_language()
    t = _ui_text()

    search_text = (request.GET.get('q') or '').strip()
    needle = _normalized_text(search_text) if search_text else ''
    sort_key = request.GET.get('sort', 'name')
    if sort_key not in SET_SORTS:
        sort_key = 'name'

    sets = []
    for set_id, item_set in structure.sets_dict.items():
        pieces = structure.get_available_set_items(item_set)
        if not pieces:
            continue
        name = (item_set.localized_names.get(language)
                or item_set.localized_names.get('en') or item_set.name)
        if not name:
            continue
        searchable_parts = [name, item_set.name]
        item_names = []
        levels = []
        seen_item_keys = set()
        for item_id in pieces:
            item = structure.get_item_by_id(item_id)
            if item is None:
                continue
            item_key = (item.ankama_type, item.ankama_id or item.id)
            if item_key in seen_item_keys:
                continue
            seen_item_keys.add(item_key)
            if item.level is not None:
                levels.append(item.level)
            item_name = structure.get_item_name_in_language(item, language)
            if item_name:
                item_names.append(item_name)
            searchable_parts.extend(
                structure.get_item_name_in_language(item, search_language)
                for search_language in SUPPORTED_LANGUAGES
            )
            searchable_parts.append(item.or_name)
        if needle and needle not in _normalized_text(
                ' '.join(part or '' for part in searchable_parts)):
            continue
        max_pieces = 0
        if getattr(item_set, 'bonus', None):
            max_pieces = max((num for num, _, _ in item_set.bonus), default=0)
        sets.append({
            'name': name,
            'max_pieces': max_pieces,
            'level_min': min(levels) if levels else None,
            'level_max': max(levels) if levels else None,
            'sample_items': item_names[:4],
            'more_items_count': max(len(item_names) - 4, 0),
            'url': get_set_link(set_id, name,
                                game_version=getattr(request, 'game_version', 'dofus3')),
        })

    def set_sort_key(entry):
        name_key = ((entry['name'] or '').lower(),)
        if sort_key == 'level':
            # Top item level is the tier, sets without levels go last
            return (entry['level_max'] is None, entry['level_max'] or 0,
                    entry['level_min'] or 0) + name_key
        return name_key

    sets.sort(key=set_sort_key)

    has_levels = any(entry['level_max'] is not None for entry in sets)
    sort_options = [
        {
            'value': value,
            'label': t['sort_%s' % value],
            'selected': value == sort_key,
        }
        for value in SET_SORTS
        if value != 'level' or has_levels
    ]

    paginator = Paginator(sets, 60)
    page = request.GET.get('page', 1)
    try:
        sets_page = paginator.page(page)
    except PageNotAnInteger:
        sets_page = paginator.page(1)
    except EmptyPage:
        sets_page = paginator.page(paginator.num_pages)

    query_without_page = request.GET.copy()
    if 'page' in query_without_page:
        del query_without_page['page']
    page_query_prefix = query_without_page.urlencode()
    if page_query_prefix:
        page_query_prefix = '%s&' % page_query_prefix

    sets_canonical = _paginated_canonical(
        request, '/encyclopedia/sets/',
        getattr(request, 'game_version', 'dofus3'), sets_page)

    return set_response(
        request,
        'chardata/encyclopedia_sets.html',
        {
            'request': request,
            'char_id': 0,
            't': t,
            'canonical_url': sets_canonical,
            'breadcrumb_jsonld': _breadcrumb_jsonld([
                ('Dofus Fashionista', _absolute_versioned_url('/')),
                (t.get('title') or 'Encyclopedia',
                 _absolute_versioned_url(
                     '/encyclopedia/',
                     getattr(request, 'game_version', 'dofus3'))),
                (_('Sets'), sets_canonical),
            ]),
            'sets_page': sets_page,
            'page_links': pagination_items(sets_page),
            'search_text': search_text,
            'sets_count': len(sets),
            'sort_key': sort_key,
            'sort_options': sort_options,
            'page_query_prefix': page_query_prefix,
        },
    )


def encyclopedia_item(request, ankama_type, ankama_id, slug=None):
    structure = get_structure()
    language = get_supported_language()
    t = _ui_text()
    game_version = getattr(request, 'game_version', 'dofus3')

    try:
        target_ankama_id = int(ankama_id)
    except (TypeError, ValueError):
        return redirect(version_reverse(request, 'encyclopedia'))

    matched_item = None
    target_types = _get_ankama_type_aliases(ankama_type)

    # First pass: match on both type (with aliases) and ankama id.
    for item in structure.get_concatenated_items_lists():
        item_type = (item.ankama_type or '').strip().lower()
        if item.ankama_id == target_ankama_id and item_type in target_types:
            matched_item = item
            if not item.removed:
                break

    # Fallback: if type label differs from URL but id exists, still resolve item.
    if matched_item is None:
        for item in structure.get_concatenated_items_lists():
            if item.ankama_id == target_ankama_id:
                matched_item = item
                if not item.removed:
                    break

    # Final fallback: support outdated IDs by matching slug + type aliases.
    ambiguous_slug = False
    if matched_item is None:
        target_slug = _normalized_slug(slug)
        if target_slug:
            slug_matches = []
            for item in structure.get_concatenated_items_lists():
                item_type = (item.ankama_type or '').strip().lower()
                if item_type not in target_types:
                    continue
                localized_name = structure.get_item_name_in_language(item, language)
                item_slugs = {
                    _normalized_slug(localized_name),
                    _normalized_slug(item.or_name),
                    _normalized_slug(item.name),
                }
                if target_slug in item_slugs:
                    slug_matches.append(item)
            live_matches = [item for item in slug_matches if not item.removed]
            if slug_matches:
                matched_item = live_matches[0] if live_matches else slug_matches[-1]
                ambiguous_slug = len({_get_item_group_key(item) for item
                                      in live_matches or slug_matches}) > 1

    if matched_item is None or matched_item.removed:
        requested_name = _resolve_missing_item_name(
            ankama_type, target_ankama_id, slug, language, game_version)
        return _encyclopedia_missing_response(
            request, 'item', requested_name,
            elsewhere=_versions_carrying(
                'item', game_version, language, slug=slug,
                ankama_type=ankama_type, ankama_id=target_ankama_id))

    group_key = _get_item_group_key(matched_item)
    grouped_variants = [
        item for item in structure.get_concatenated_items_lists()
        if _get_item_group_key(item) == group_key
    ]
    if not grouped_variants:
        grouped_variants = [matched_item]

    representative_item = _get_group_representative(grouped_variants)

    # The slug names the language, crawlers send no Accept-Language
    item_names_by_language = {
        lang: structure.get_item_name_in_language(matched_item, lang)
        for lang in SUPPORTED_LANGUAGES
    }
    display_names_by_language = {
        lang: _get_display_name_for_group(structure, grouped_variants, lang)
        for lang in SUPPORTED_LANGUAGES
    }
    variant_names_by_language = [
        {lang: structure.get_item_name_in_language(variant, lang)
         for lang in SUPPORTED_LANGUAGES}
        for variant in grouped_variants
    ]
    url_language = language_from_stale_slug(
        slug, _normalized_slug, display_names_by_language,
        item_names_by_language, *variant_names_by_language,
        preferred=reader_language(request, language))
    guessed_language = url_language is None
    if url_language is None:
        # Unknown slug: keep the negotiated language
        url_language = language
    elif url_language != language:
        translation.activate(url_language)
        language = url_language
        t = _ui_text()

    localized_name = display_names_by_language[language]

    if not ambiguous_slug:
        moved = redirect_to_own_address(
            request,
            lambda: get_item_link(representative_item.ankama_type,
                                  representative_item.ankama_id,
                                  localized_name, game_version=game_version),
            language, guessed_language)
        if moved is not None:
            return moved

    type_name = structure.get_type_name_by_id(representative_item.type)
    localized_type_name = _piece_label(type_name, representative_item.ankama_type, language)
    # sets_dict first, id 1 is in both (touch Jellix Set, dofus3 Gobball Set)
    item_set = None
    if representative_item.set is not None:
        item_set = (structure.sets_dict.get(representative_item.set)
                    or structure.dt_sets_dict.get(representative_item.set))

    stat_lines = []
    for stat_id, stat_value in sorted(
        representative_item.stats,
        key=lambda stat_pair: STAT_ORDER.get(structure.get_stat_by_id(stat_pair[0]).key, 9999),
    ):
        stat = structure.get_stat_by_id(stat_id)
        if stat is None:
            continue
        stat_lines.append({
            'name': _counted_stat(
                stat.name, language, structure.game_version,
                _stat_count(representative_item, stat_id, stat_value)),
            'value': stat_value,
            'amount_text': _stat_amount_text(representative_item, stat_id,
                                             int(round(stat_value))),
            'icon_url': _get_stat_icon_url(stat.key),
        })

    # Retro and Touch pets have no bonus in the data, only fed variants
    variant_id_base = PET_VARIANT_ID_BASE_BY_VERSION.get(
        getattr(request, 'game_version', None))
    pet_feedable_bonuses = (
        _get_pet_feedable_bonuses(structure, grouped_variants, language,
                                  variant_id_base)
        if variant_id_base else [])
    set_bonuses = _get_set_bonuses(structure, item_set, language)

    condition_groups = _format_condition_groups(structure, grouped_variants, language)

    extras = representative_item.localized_extras.get(language)
    if extras is None:
        extras = representative_item.localized_extras.get('en', [])
    # Special spell: name on one line, its rules under it
    extras, folded = fold_spell_blocks(extras)
    with translation.override(language):
        extras = [label for label, _icon
                  in flag_lines(getattr(representative_item, 'flags', []))] + extras
        extras = _item_cap_lines(structure, representative_item, language) + extras
    # Tooltips for extra lines naming a spell
    spell_tooltips = dict(
        getattr(representative_item, 'spell_tooltips', {}).get(language) or {},
        **folded)
    extras = [{'text': line, 'spell_tip': spell_tip_for(line, spell_tooltips)}
              for line in extras]

    extra_info = _get_item_extra_info(
        representative_item, language, t,
        game_version=getattr(request, 'game_version', 'dofus3'),
        variant_items=grouped_variants)
    weapon_lines = _get_weapon_detail_lines(structure, grouped_variants, language)

    from chardata.version_content import canonical_version as canonical_version_of
    canonical_version = canonical_version_of(game_version,
                                             representative_item.ankama_type,
                                             representative_item.ankama_id)

    canonical_path = get_item_link(representative_item.ankama_type,
                                   representative_item.ankama_id, localized_name,
                                   game_version=canonical_version)
    canonical_url = 'https://dofusfashionista.gg' + (canonical_path or '/encyclopedia/')

    # get_item_link reads get_language() for the category segment
    alternate_urls = build_alternate_urls(
        lambda name: get_item_link(representative_item.ankama_type,
                                   representative_item.ankama_id, name,
                                   game_version=game_version),
        {lang: structure.get_item_name_in_language(representative_item, lang)
         for lang in SUPPORTED_LANGUAGES},
        'https://dofusfashionista.gg', _normalized_slug)

    # Only signed-in users with a chosen language get redirected, never crawlers
    redirect_to = redirect_target_for_user(request, url_language, alternate_urls)
    if redirect_to:
        return mark_varies_on_cookie(redirect(redirect_to))

    encyclopedia_url = _absolute_versioned_url('/encyclopedia/', game_version)
    breadcrumb_jsonld = _breadcrumb_jsonld([
        ('Dofus Fashionista', _absolute_versioned_url('/')),
        (t.get('title') or 'Encyclopedia', encyclopedia_url),
        (localized_name, canonical_url),
    ])

    _item_contexte = {
        # Internal id, passed to the quick start by "build around this item"
        'id': representative_item.id,
        'name': localized_name,
        'or_name': representative_item.or_name,
        'level': representative_item.level,
        'type_name': localized_type_name,
        'ankama_id': representative_item.ankama_id,
        'ankama_type': representative_item.ankama_type,
        'image_url': static(get_image_url(
            type_name, representative_item.name, game_version)),
        # The link carries the bare id, which means the equipment when a mount shares it
        'can_build_around': (a_new_build_can_wear(representative_item)
                             and getattr(structure.get_item_by_ankama_id(representative_item.ankama_id),
                                         'ankama_type', None) == representative_item.ankama_type),
    }
    _popularite = _get_popularity(representative_item.ankama_id, game_version)

    return set_response(
        request,
        'chardata/encyclopedia_item.html',
        {
            'request': request,
            'char_id': 0,
            't': t,
            'drop_conditions_label': _monster_ui_text()['drop_conditions_label'],
            'canonical_url': canonical_url,
            'alternate_urls': alternate_urls,
            # A page canonical elsewhere belongs to no hreflang group
            'hreflang_urls': alternate_urls if canonical_version == game_version else {},
            'breadcrumb_jsonld': breadcrumb_jsonld,
            'item': _item_contexte,
            'item_set_name': item_set.localized_names.get(language) if item_set else None,
            'item_set_id': item_set.id if item_set else None,
            'item_set_url': get_set_link(
                item_set.id,
                item_set.localized_names.get(language)
                or item_set.localized_names.get('en') or item_set.name,
                game_version=game_version) if item_set else None,
            'set_bonuses': set_bonuses,
            'stats': stat_lines,
            'pet_feedable_bonuses': pet_feedable_bonuses,
            'condition_groups': condition_groups,
            'extras': extras,
            'weapon_lines': weapon_lines,
            'description': extra_info['description'],
            'pods': extra_info['pods'],
            'recipe': extra_info['recipe'],
            'has_recipe': bool(extra_info['recipe']),
            'workshop_add_url': version_reverse(request, 'workshop_add'),
            'used_in': extra_info['used_in'],
            'drops': extra_info['drops'],
            'craft_job': extra_info['craft_job'],
            'other_versions': _other_versions_with_item(
                game_version, representative_item.ankama_type,
                representative_item.ankama_id, localized_name, language),
            'similar_items': _get_similar_items(
                structure, language, game_version, representative_item),
            'similar_items_label': t['similar_items_label'],
            'builds_using': _get_builds_using(representative_item.ankama_id,
                                              game_version),
            'builds_using_label': t['builds_using_label'],
            'item_popularity': _popularite,
            'item_title_detail': _item_title_detail(_item_contexte),
            'seo_description': _item_seo_description(
                _item_contexte, item_set.localized_names.get(language)
                if item_set else None, stat_lines, _popularite),
        },
    )


MONSTER_UI = {
    'en': {
        'monsters_label': 'Monsters',
        'monster_kind_label': 'Monster',
        'stats_section_label': 'Stats per grade',
        'weakest_hint': 'Green marks the weakest element (most damage).',
        'summoner_hp_hint': "A percentage in the HP column is a share of the summoner's base HP.",
        'summoner_share_hint': "In fight, this summon also receives this share of its summoner's characteristics:",
        'weakness_label': 'Weakness',
        'weakness_filter_all': 'Any weakness',
        'weakness_filter_link_title': 'Show monsters with this weakness',
        'weakness_guide_prompt': 'Not sure which element to hit?',
        'weakness_guide_link': 'Read the monster weaknesses guide',
        'drop_conditions_label': 'under conditions',
        'drop_conditions_player_level': 'player level',
        'grade_label': 'Grade',
        'level_label': 'Level',
        'hp_label': 'HP',
        'try_build_label': 'Try my build against this grade',
        'my_build_label': 'My build',
        'ap_label': 'AP',
        'mp_label': 'MP',
        'earth_label': 'Earth',
        'fire_label': 'Fire',
        'water_label': 'Water',
        'air_label': 'Air',
        'neutral_label': 'Neutral',
        'ap_dodge_label': 'AP Parry',
        'mp_dodge_label': 'MP Parry',
        'wisdom_label': 'Wisdom',
        'power_label': 'Power',
        'earth_flat_label': 'Earth Resistance',
        'fire_flat_label': 'Fire Resistance',
        'water_flat_label': 'Water Resistance',
        'air_flat_label': 'Air Resistance',
        'neutral_flat_label': 'Neutral Resistance',
        'critical_resistance_label': 'Critical Resistance',
        'push_resistance_label': 'Pushback Resistance',
        'monster_search_placeholder': 'Monster or drop name',
        'drop_preview_label': 'Drops',
        'dropped_resources_label': 'Dropped resources',
        'dropped_items_label': 'Dropped items',
        'no_monsters': 'No monsters match your search.',
        'drop_filter_label': 'Drop type',
        'drop_filter_all': 'All drops',
        'drop_filter_resources': 'With resources',
        'drop_filter_items': 'With items',
        'drop_filter_both': 'Resources and items',
        'sort_label': 'Sort by',
        'sort_name': 'Name',
        'sort_level': 'Level',
        'subareas_label': 'Found in',
        'spells_label': 'Spells',
        'range_label': 'range',
        'sort_total_drops': 'Most drops',
        'sort_resource_drops': 'Most resources',
        'sort_item_drops': 'Most items',
        'other_versions_label': 'Other versions',
    },
    'fr': {
        'monsters_label': 'Monstres',
        'monster_kind_label': 'Monstre',
        'stats_section_label': 'Caractéristiques par grade',
        'weakest_hint': "Le vert indique l'élément le plus faible (dégâts maximum).",
        'summoner_hp_hint': "Un pourcentage dans la colonne PV est une part des PV de base de l'invocateur.",
        'summoner_share_hint': 'En combat, cette invocation reçoit aussi cette part des caractéristiques de son invocateur :',
        'weakness_label': 'Faiblesse',
        'weakness_filter_all': 'Toutes les faiblesses',
        'weakness_filter_link_title': 'Voir les monstres avec cette faiblesse',
        'weakness_guide_prompt': "Pas sûr de l'élément à taper ?",
        'weakness_guide_link': 'Lis le guide des faiblesses des monstres',
        'drop_conditions_label': 'sous conditions',
        'drop_conditions_player_level': 'niveau du joueur',
        'grade_label': 'Grade',
        'level_label': 'Niveau',
        'hp_label': 'PV',
        'try_build_label': 'Essayer mon build contre ce grade',
        'my_build_label': 'Mon build',
        'ap_label': 'PA',
        'mp_label': 'PM',
        'earth_label': 'Terre',
        'fire_label': 'Feu',
        'water_label': 'Eau',
        'air_label': 'Air',
        'neutral_label': 'Neutre',
        'ap_dodge_label': 'Esquive PA',
        'mp_dodge_label': 'Esquive PM',
        'wisdom_label': 'Sagesse',
        'power_label': 'Puissance',
        'earth_flat_label': 'Résistance Terre',
        'fire_flat_label': 'Résistance Feu',
        'water_flat_label': 'Résistance Eau',
        'air_flat_label': 'Résistance Air',
        'neutral_flat_label': 'Résistance Neutre',
        'critical_resistance_label': 'Résistance Critiques',
        'push_resistance_label': 'Résistance Poussée',
        'monster_search_placeholder': 'Nom du monstre ou du drop',
        'drop_preview_label': 'Drops',
        'dropped_resources_label': 'Ressources droppées',
        'dropped_items_label': 'Objets droppés',
        'no_monsters': 'Aucun monstre ne correspond à ta recherche.',
        'drop_filter_label': 'Type de drop',
        'drop_filter_all': 'Tous les drops',
        'drop_filter_resources': 'Avec ressources',
        'drop_filter_items': 'Avec objets',
        'drop_filter_both': 'Ressources et objets',
        'sort_label': 'Trier par',
        'sort_name': 'Nom',
        'sort_level': 'Niveau',
        'subareas_label': 'Où le trouver',
        'spells_label': 'Sorts',
        'range_label': 'portée',
        'sort_total_drops': 'Plus de drops',
        'sort_resource_drops': 'Plus de ressources',
        'sort_item_drops': 'Plus d\'objets',
        'other_versions_label': 'Autres versions',
    },
    'es': {
        'monsters_label': 'Monstruos',
        'monster_kind_label': 'Monstruo',
        'stats_section_label': 'Características por grado',
        'weakest_hint': 'El verde marca el elemento más débil (más daño).',
        'summoner_hp_hint': 'Un porcentaje en la columna PdV es una parte de los PdV base del invocador.',
        'summoner_share_hint': 'En combate, esta invocación también recibe esta parte de las características de su invocador:',
        'weakness_label': 'Debilidad',
        'weakness_filter_all': 'Cualquier debilidad',
        'weakness_filter_link_title': 'Ver los monstruos con esta debilidad',
        'weakness_guide_prompt': '¿No sabes en qué elemento pegar?',
        'weakness_guide_link': 'Lee la guía de debilidades de los monstruos',
        'drop_conditions_label': 'con condiciones',
        'drop_conditions_player_level': 'nivel del jugador',
        'grade_label': 'Grado',
        'level_label': 'Nivel',
        'hp_label': 'PdV',
        'try_build_label': 'Probar mi build contra este grado',
        'my_build_label': 'Mi build',
        'ap_label': 'PA',
        'mp_label': 'PM',
        'earth_label': 'Tierra',
        'fire_label': 'Fuego',
        'water_label': 'Agua',
        'air_label': 'Aire',
        'neutral_label': 'Neutral',
        'ap_dodge_label': 'Esquiva PA',
        'mp_dodge_label': 'Esquiva PM',
        'wisdom_label': 'Sabiduría',
        'power_label': 'Potencia (daños generales)',
        'earth_flat_label': 'Resistencia a la tierra',
        'fire_flat_label': 'Resistencia al fuego',
        'water_flat_label': 'Resistencia al agua',
        'air_flat_label': 'Resistencia al aire',
        'neutral_flat_label': 'Resistencia al neutro',
        'critical_resistance_label': 'Resistencia a críticos',
        'push_resistance_label': 'Resistencia al empuje',
        'monster_search_placeholder': 'Nombre del monstruo o drop',
        'drop_preview_label': 'Botín',
        'dropped_resources_label': 'Recursos soltados',
        'dropped_items_label': 'Objetos soltados',
        'no_monsters': 'Ningún monstruo coincide con tu búsqueda.',
        'drop_filter_label': 'Tipo de botín',
        'drop_filter_all': 'Todos los drops',
        'drop_filter_resources': 'Con recursos',
        'drop_filter_items': 'Con objetos',
        'drop_filter_both': 'Recursos y objetos',
        'sort_label': 'Ordenar por',
        'sort_name': 'Nombre',
        'sort_level': 'Nivel',
        'subareas_label': 'Dónde encontrarlo',
        'spells_label': 'Hechizos',
        'range_label': 'alcance',
        'sort_total_drops': 'Más drops',
        'sort_resource_drops': 'Más recursos',
        'sort_item_drops': 'Más objetos',
        'other_versions_label': 'Otras versiones',
    },
    'pt': {
        'monsters_label': 'Monstros',
        'monster_kind_label': 'Monstro',
        'stats_section_label': 'Características por grau',
        'weakest_hint': 'O verde marca o elemento mais fraco (mais dano).',
        'summoner_hp_hint': 'Uma porcentagem na coluna PV é uma parte dos PV base do invocador.',
        'summoner_share_hint': 'Em combate, esta invocação também recebe esta parte das características do seu invocador:',
        'weakness_label': 'Fraqueza',
        'weakness_filter_all': 'Qualquer fraqueza',
        'weakness_filter_link_title': 'Ver os monstros com esta fraqueza',
        'weakness_guide_prompt': 'Não sabe em qual elemento bater?',
        'weakness_guide_link': 'Leia o guia de fraquezas dos monstros',
        'drop_conditions_label': 'com condições',
        'drop_conditions_player_level': 'nível do jogador',
        'grade_label': 'Grau',
        'level_label': 'Nível',
        'hp_label': 'PV',
        'try_build_label': 'Testar meu build contra este grau',
        'my_build_label': 'Meu build',
        'ap_label': 'PA',
        'mp_label': 'PM',
        'earth_label': 'Terra',
        'fire_label': 'Fogo',
        'water_label': 'Água',
        'air_label': 'Ar',
        'neutral_label': 'Neutro',
        'ap_dodge_label': 'Esquiva PA',
        'mp_dodge_label': 'Esquiva PM',
        'wisdom_label': 'Sabedoria',
        'power_label': 'Potência',
        'earth_flat_label': 'Resistência a terra',
        'fire_flat_label': 'Resistência a fogo',
        'water_flat_label': 'Resistência a água',
        'air_flat_label': 'Resistência a ar',
        'neutral_flat_label': 'Resistência a neutro',
        'critical_resistance_label': 'Resistência crítica',
        'push_resistance_label': 'Resistência a empurrão',
        'monster_search_placeholder': 'Nome do monstro ou drop',
        'drop_preview_label': 'Drops',
        'dropped_resources_label': 'Recursos dropados',
        'dropped_items_label': 'Itens dropados',
        'no_monsters': 'Nenhum monstro corresponde à sua pesquisa.',
        'drop_filter_label': 'Tipo de drop',
        'drop_filter_all': 'Todos os drops',
        'drop_filter_resources': 'Com recursos',
        'drop_filter_items': 'Com itens',
        'drop_filter_both': 'Recursos e itens',
        'sort_label': 'Ordenar por',
        'sort_name': 'Nome',
        'sort_level': 'Nível',
        'subareas_label': 'Onde encontrá-lo',
        'spells_label': 'Feitiços',
        'range_label': 'alcance',
        'sort_total_drops': 'Mais drops',
        'sort_resource_drops': 'Mais recursos',
        'sort_item_drops': 'Mais itens',
        'other_versions_label': 'Outras versões',
    },
    'de': {
        'monsters_label': 'Monster',
        'monster_kind_label': 'Monster',
        'stats_section_label': 'Werte pro Grad',
        'weakest_hint': 'Grün markiert das schwächste Element (höchster Schaden).',
        'summoner_hp_hint': 'Ein Prozentwert in der LP-Spalte ist ein Anteil der Basis-LP des Beschwörers.',
        'summoner_share_hint': 'Im Kampf erhält diese Beschwörung zusätzlich diesen Anteil der Eigenschaftswerte ihres Beschwörers:',
        'weakness_label': 'Schwäche',
        'weakness_filter_all': 'Beliebige Schwäche',
        'weakness_filter_link_title': 'Monster mit dieser Schwäche anzeigen',
        'weakness_guide_prompt': 'Nicht sicher, welches Element du treffen sollst?',
        'weakness_guide_link': 'Lies den Guide zu den Monster-Schwächen',
        'drop_conditions_label': 'mit Bedingungen',
        'drop_conditions_player_level': 'Spielerstufe',
        'grade_label': 'Grad',
        'level_label': 'Stufe',
        'hp_label': 'LP',
        'try_build_label': 'Mein Build gegen diesen Grad testen',
        'my_build_label': 'Mein Build',
        'ap_label': 'AP',
        'mp_label': 'BP',
        'earth_label': 'Erde',
        'fire_label': 'Feuer',
        'water_label': 'Wasser',
        'air_label': 'Luft',
        'neutral_label': 'Neutral',
        'ap_dodge_label': 'Res. gg. AP-Entzug',
        'mp_dodge_label': 'Res. gg. BP-Entzug',
        'wisdom_label': 'Weisheit',
        'power_label': 'Schlagkraft',
        'earth_flat_label': 'Resistenz gegen Erdschaden',
        'fire_flat_label': 'Resistenz gegen Feuerschaden',
        'water_flat_label': 'Resistenz gegen Wasserschaden',
        'air_flat_label': 'Resistenz gegen Luftschaden',
        'neutral_flat_label': 'Resistenz gegen Neutralschaden',
        'critical_resistance_label': 'Resistenz gegen kritische Treffer',
        'push_resistance_label': 'Schubsresistenz',
        'monster_search_placeholder': 'Monster- oder Dropname',
        'drop_preview_label': 'Drops',
        'dropped_resources_label': 'Gedroppte Ressourcen',
        'dropped_items_label': 'Gedroppte Gegenstände',
        'no_monsters': 'Keine Monster entsprechen deiner Suche.',
        'drop_filter_label': 'Drop-Typ',
        'drop_filter_all': 'Alle Drops',
        'drop_filter_resources': 'Mit Ressourcen',
        'drop_filter_items': 'Mit Items',
        'drop_filter_both': 'Ressourcen und Items',
        'sort_label': 'Sortieren nach',
        'sort_name': 'Name',
        'sort_level': 'Stufe',
        'subareas_label': 'Fundorte',
        'spells_label': 'Zauber',
        'range_label': 'Reichweite',
        'sort_total_drops': 'Meiste Drops',
        'sort_resource_drops': 'Meiste Ressourcen',
        'sort_item_drops': 'Meiste Items',
        'other_versions_label': 'Andere Versionen',
    },
}


MONSTER_DROP_FILTERS = ('all', 'resources', 'items', 'both')
MONSTER_SORTS = ('name', 'level', 'total_drops', 'resource_drops', 'item_drops')
_monster_index_cache = {}
_monster_core_cache = {}


def _my_newest_build_path(request, game_version):
    """Spells page of the viewer's most recently modified build of this version, or an empty string."""
    from chardata.models import Char
    from chardata.targets import TARGET_VERSIONS
    user = getattr(request, 'user', None)
    if game_version not in TARGET_VERSIONS or user is None or not user.is_authenticated:
        return ''
    char = (Char.objects.filter(owner=user, game_version=game_version, deleted=False)
            .order_by('-modified_time', '-pk').first())
    return version_reverse(request, 'spells', char.pk) if char is not None else ''


def _monster_ui_text():
    language = get_supported_language()
    return MONSTER_UI.get(language, MONSTER_UI['en'])


def _db_table_exists(cursor, table_name):
    cursor.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table_name,))
    return cursor.fetchone() is not None


_OPTIONAL_GRADE_COLUMNS = (
    ('summoner_hp', 'summoner_life_percent'), ('wisdom', 'wisdom'),
    ('power', 'percent_damage_bonus'),
    ('ap_dodge', 'ap_dodge'), ('mp_dodge', 'mp_dodge'),
    ('earth_flat', 'earth_flat_resistance'), ('fire_flat', 'fire_flat_resistance'),
    ('water_flat', 'water_flat_resistance'), ('air_flat', 'air_flat_resistance'),
    ('neutral_flat', 'neutral_flat_resistance'),
    ('critical_resistance', 'critical_damage_reduction'),
    ('push_resistance', 'push_damage_reduction'), ('summoner_shares', 'summoner_shares'),
)
_GRADE_RESISTANCE_COLUMNS = ('power', 'earth_flat', 'fire_flat', 'water_flat', 'air_flat',
                             'neutral_flat', 'critical_resistance', 'push_resistance')
_SUMMONER_SHARE_LABELS = (
    ('action_points', 'ap_label'), ('movement_points', 'mp_label'), ('wisdom', 'wisdom_label'),
    ('percent_damage_bonus', 'power_label'),
    ('ap_dodge', 'ap_dodge_label'), ('mp_dodge', 'mp_dodge_label'),
    ('earth_resistance', 'earth_label'), ('fire_resistance', 'fire_label'),
    ('water_resistance', 'water_label'), ('air_resistance', 'air_label'),
    ('neutral_resistance', 'neutral_label'),
    ('earth_flat_resistance', 'earth_flat_label'), ('fire_flat_resistance', 'fire_flat_label'),
    ('water_flat_resistance', 'water_flat_label'), ('air_flat_resistance', 'air_flat_label'),
    ('neutral_flat_resistance', 'neutral_flat_label'),
    ('critical_damage_reduction', 'critical_resistance_label'),
    ('push_damage_reduction', 'push_resistance_label'),
)


def _optional_grade_columns(cursor):
    """[(grade key, column or NULL)]: only dofus3 and beta store these."""
    present = {row[1] for row in cursor.execute('PRAGMA table_info(monster_grades)')}
    return [(key, column if column in present else 'NULL')
            for key, column in _OPTIONAL_GRADE_COLUMNS]


def _summoner_share_labels(cursor, language):
    """{client field: the game's name for it}, from the version's own effect texts."""
    if not _db_table_exists(cursor, 'monster_share_labels'):
        return {}
    labels = dict(cursor.execute(
        "SELECT share, label FROM monster_share_labels WHERE language = 'en'").fetchall())
    labels.update(cursor.execute(
        'SELECT share, label FROM monster_share_labels WHERE language = ?', (language,)).fetchall())
    return labels


def _summoner_share_lines(grades, mt, share_labels=None):
    """[{'text', 'grades'}] of shown stats a summon also takes; no grades when all agree."""
    share_labels = share_labels or {}
    lines = []
    for grade in grades:
        pairs = [pair.split(':') for pair in (grade.get('summoner_shares') or '').split(',') if pair]
        shares = dict(pairs)
        named = [(mt[label], shares[column]) for column, label in _SUMMONER_SHARE_LABELS
                 if column in shares]
        named += [(share_labels[key], value) for key, value in pairs if key in share_labels]
        text = ', '.join('%s %s%%' % pair for pair in named)
        if not text:
            continue
        line = next((line for line in lines if line['text'] == text), None)
        if line is None:
            line = {'text': text, 'grades': []}
            lines.append(line)
        line['grades'].append(grade['grade'])
    if len(lines) == 1 and len(lines[0]['grades']) == len(grades):
        lines[0]['grades'] = []
    return lines


def _monster_level_spans(cursor, monster_ids):
    """{monster_ankama_id: (min_level, max_level)}, empty without monster_grades."""
    spans = {}
    monster_ids = [mid for mid in set(monster_ids) if mid is not None]
    if not monster_ids or not _db_table_exists(cursor, 'monster_grades'):
        return spans
    placeholders = ', '.join('?' for _ in monster_ids)
    cursor.execute(
        "SELECT monster_ankama_id, MIN(level), MAX(level) FROM monster_grades "
        "WHERE level IS NOT NULL AND monster_ankama_id IN (%s) "
        "GROUP BY monster_ankama_id" % placeholders,
        tuple(monster_ids))
    for monster_id, level_min, level_max in cursor.fetchall():
        spans[monster_id] = (level_min, level_max)
    return spans


def _drop_level_text(level_span, level_label):
    """"Level 8" or "Level 8-14" from a (min, max) span, or None if unknown."""
    if not level_span:
        return None
    level_min, level_max = level_span
    if level_min is None:
        return None
    if level_max is None or level_max == level_min:
        return '%s %s' % (level_label, level_min)
    return '%s %s-%s' % (level_label, level_min, level_max)


def _drop_conditions_text(conditions, ui):
    """"player level > 19, < 61" for PL-only criteria, else None."""
    if not conditions or not re.fullmatch(r'PL[<>]\d+(&PL[<>]\d+)*', conditions):
        return None
    parts = ['%s %s' % (m.group(1), m.group(2))
             for m in re.finditer(r'PL([<>])(\d+)', conditions)]
    return '%s %s' % (ui['drop_conditions_player_level'], ', '.join(parts))


def _get_monster_names_by_language(cursor, monster_id):
    """{language: name} of a monster."""
    cursor.execute(
        "SELECT language, name FROM monster_names WHERE monster_ankama_id = ?",
        (monster_id,))
    return {row[0]: row[1] for row in cursor.fetchall() if row[1]}


def _get_resource_names_by_language(cursor, ankama_id, subtype):
    """{language: name} of a crafting ingredient."""
    cursor.execute(
        "SELECT language, name FROM item_recipe_ingredient_names "
        "WHERE ingredient_ankama_id = ? AND ingredient_subtype = ?",
        (ankama_id, subtype))
    return {row[0]: row[1] for row in cursor.fetchall() if row[1]}


def _get_monster_display_name(cursor, monster_id, language):
    cursor.execute(
        "SELECT name FROM monster_names WHERE monster_ankama_id = ? AND language = ? LIMIT 1",
        (monster_id, language))
    row = cursor.fetchone()
    if row is None and language != 'en':
        cursor.execute(
            "SELECT name FROM monster_names WHERE monster_ankama_id = ? AND language = 'en' LIMIT 1",
            (monster_id,))
        row = cursor.fetchone()
    return row[0] if row is not None else '#%s' % monster_id


def _append_monster_drop(drop_groups, monster_id, name, rate, kind, ankama_id,
                         subtype=None, ankama_type=None):
    if not name:
        return
    key = (name, kind, ankama_id, subtype, ankama_type)
    current = drop_groups[monster_id].get(key)
    if current is None or (rate or 0) > (current['rate'] or 0):
        drop_groups[monster_id][key] = {
            'name': name,
            'rate': rate,
            'kind': kind,
            'ankama_id': ankama_id,
            'subtype': subtype,
            'ankama_type': ankama_type,
        }


def _format_monster_drop_previews(drop_groups, game_version, language, limit=4):
    previews = {}
    for monster_id, grouped_drops in drop_groups.items():
        drops = []
        sorted_drops = sorted(
            grouped_drops.values(),
            key=lambda drop: (-(drop['rate'] or 0), (drop['name'] or '').lower()))
        for drop in sorted_drops[:limit]:
            kind = drop['kind']
            name = drop['name']
            ankama_id = drop['ankama_id']
            if kind == 'resource':
                url = get_resource_link(drop['subtype'], ankama_id, name, game_version)
            else:
                url = _item_page_link(game_version, drop['ankama_type'],
                                      ankama_id, name, language)
            drops.append({
                'name': name,
                'rate': drop['rate'],
                'url': url or '',
            })
        previews[monster_id] = drops
    return previews


def _get_monster_drop_previews(cursor, monster_ids, language, game_version, limit=4):
    monster_ids = list(dict.fromkeys(monster_ids))
    if not monster_ids:
        return {}

    placeholders = ','.join('?' for _ in monster_ids)
    drop_groups = defaultdict(dict)

    if _db_table_exists(cursor, 'resource_drops'):
        if _db_table_exists(cursor, 'item_recipe_ingredient_names'):
            resource_name_sql = """
                COALESCE(
                    (SELECT n.name FROM item_recipe_ingredient_names n
                     WHERE n.ingredient_ankama_id = rd.resource_ankama_id
                       AND n.ingredient_subtype = 'resources'
                       AND n.language = ? LIMIT 1),
                    (SELECT n.name FROM item_recipe_ingredient_names n
                     WHERE n.ingredient_ankama_id = rd.resource_ankama_id
                       AND n.ingredient_subtype = 'resources'
                       AND n.language = 'en' LIMIT 1),
                    '#' || rd.resource_ankama_id)
            """
            resource_params = [language] + monster_ids
        else:
            resource_name_sql = "'#' || rd.resource_ankama_id"
            resource_params = monster_ids
        cursor.execute(
            """
            SELECT rd.monster_ankama_id, %s AS name, rd.rate,
                   rd.resource_ankama_id
            FROM resource_drops rd
            WHERE rd.monster_ankama_id IN (%s)
            """ % (resource_name_sql, placeholders),
            resource_params)
        for monster_id, name, rate, resource_id in cursor.fetchall():
            _append_monster_drop(
                drop_groups, monster_id, name, rate, 'resource',
                resource_id, subtype='resources')

    if _db_table_exists(cursor, 'item_drops') and _db_table_exists(cursor, 'items'):
        if _db_table_exists(cursor, 'item_names'):
            item_name_sql = """
                COALESCE(
                    (SELECT item_names.name FROM item_names
                     WHERE item_names.item = i.id
                       AND item_names.language = ? LIMIT 1),
                    (SELECT item_names.name FROM item_names
                     WHERE item_names.item = i.id
                       AND item_names.language = 'en' LIMIT 1),
                    i.name)
            """
            item_params = [language] + monster_ids
        else:
            item_name_sql = "i.name"
            item_params = monster_ids
        cursor.execute(
            """
            SELECT d.monster_ankama_id, %s AS name, d.rate,
                   i.ankama_id, i.ankama_type
            FROM item_drops d
            JOIN items i ON i.id = d.item
            WHERE d.monster_ankama_id IN (%s) AND COALESCE(i.removed, 0) = 0
            """ % (item_name_sql, placeholders),
            item_params)
        for monster_id, name, rate, ankama_id, ankama_type in cursor.fetchall():
            _append_monster_drop(
                drop_groups, monster_id, name, rate, 'item',
                ankama_id, ankama_type=ankama_type)

    return _format_monster_drop_previews(drop_groups, game_version, language,
                                         limit=limit)


def _build_monster_core(game_version):
    """Language-neutral monster index: drop counts, names, search blob."""
    monsters = []
    conn = None
    try:
        conn = sqlite3.connect(get_items_db_path(game_version))
        cursor = conn.cursor()
        if not _db_table_exists(cursor, 'monster_names'):
            return monsters

        norm_cache = {}

        def norm(value):
            normalized = norm_cache.get(value)
            if normalized is None:
                normalized = _normalized_text(value)
                norm_cache[value] = normalized
            return normalized

        monster_names = defaultdict(dict)
        monster_aliases = defaultdict(set)
        cursor.execute('SELECT monster_ankama_id, language, name FROM monster_names')
        for monster_id, name_language, name in cursor.fetchall():
            monster_names[monster_id][name_language] = name
            if name:
                monster_aliases[monster_id].add(norm(name))

        resource_counts = Counter()
        resource_aliases = defaultdict(set)
        if _db_table_exists(cursor, 'resource_drops'):
            resource_names = defaultdict(set)
            if _db_table_exists(cursor, 'item_recipe_ingredient_names'):
                cursor.execute(
                    """
                    SELECT ingredient_ankama_id, name
                    FROM item_recipe_ingredient_names
                    WHERE ingredient_subtype = 'resources'
                    """)
                for resource_id, name in cursor.fetchall():
                    if name:
                        resource_names[resource_id].add(norm(name))
            cursor.execute('SELECT resource_ankama_id, monster_ankama_id FROM resource_drops')
            for resource_id, monster_id in cursor.fetchall():
                resource_counts[monster_id] += 1
                resource_aliases[monster_id].update(resource_names.get(resource_id, ()))

        item_counts = Counter()
        item_aliases = defaultdict(set)
        if _db_table_exists(cursor, 'item_drops'):
            item_names = defaultdict(set)
            hidden = set()
            if _db_table_exists(cursor, 'items'):
                cursor.execute('SELECT id, name, removed FROM items')
                for item_id, name, removed in cursor.fetchall():
                    if removed:
                        hidden.add(item_id)
                    if name:
                        item_names[item_id].add(norm(name))
            if _db_table_exists(cursor, 'item_names'):
                cursor.execute('SELECT item, name FROM item_names')
                for item_id, name in cursor.fetchall():
                    if name:
                        item_names[item_id].add(norm(name))
            cursor.execute('SELECT item, monster_ankama_id FROM item_drops')
            for item_id, monster_id in cursor.fetchall():
                if item_id in hidden:
                    continue
                item_counts[monster_id] += 1
                item_aliases[monster_id].update(item_names.get(item_id, ()))

        level_spans = {}
        if _db_table_exists(cursor, 'monster_grades'):
            cursor.execute(
                """
                SELECT monster_ankama_id, MIN(level), MAX(level)
                FROM monster_grades WHERE level IS NOT NULL
                GROUP BY monster_ankama_id
                """)
            for monster_id, level_min, level_max in cursor.fetchall():
                level_spans[monster_id] = (level_min, level_max)

        weakest_by_monster = {}
        if _db_table_exists(cursor, 'monster_grades'):
            grades_by_monster = defaultdict(list)
            cursor.execute(
                """
                SELECT monster_ankama_id, earth_resistance, fire_resistance,
                       water_resistance, air_resistance, neutral_resistance
                FROM monster_grades
                """)
            for row in cursor.fetchall():
                grades_by_monster[row[0]].append({
                    'earth': row[1], 'fire': row[2], 'water': row[3],
                    'air': row[4], 'neutral': row[5],
                })
            for monster_id, grades in grades_by_monster.items():
                for grade in grades:
                    grade['weakest'] = _weakest_elements(grade)
                weakest_by_monster[monster_id] = _consistent_weakest(grades)

        dropped_monster_ids = sorted(set(resource_counts) | set(item_counts))
        for monster_id in dropped_monster_ids:
            if not has_display_name(monster_names.get(monster_id)):
                continue
            pieces = set()
            pieces.update(monster_aliases.get(monster_id, ()))
            pieces.update(resource_aliases.get(monster_id, ()))
            pieces.update(item_aliases.get(monster_id, ()))
            pieces.add(str(monster_id))
            resource_count = resource_counts[monster_id]
            item_count = item_counts[monster_id]
            level_min, level_max = level_spans.get(monster_id, (None, None))
            monsters.append({
                'id': monster_id,
                'names': dict(monster_names.get(monster_id, {})),
                'name_aliases': sorted(monster_aliases.get(monster_id, ())),
                'resource_count': resource_count,
                'item_count': item_count,
                'total_drops': resource_count + item_count,
                'level_min': level_min,
                'level_max': level_max,
                'weakest_element': weakest_by_monster.get(monster_id),
                'search_blob': ' '.join(sorted(piece for piece in pieces if piece)),
            })
    except Exception:
        monsters = []
    finally:
        if conn is not None:
            conn.close()
    return monsters


def _get_monster_core(game_version):
    core = _monster_core_cache.get(game_version)
    if core is None:
        core = _build_monster_core(game_version)
        _monster_core_cache[game_version] = core
    return core


_monster_core_by_id_cache = {}


def _get_monster_core_by_id(game_version):
    cached = _monster_core_by_id_cache.get(game_version)
    if cached is None:
        cached = {entry['id']: entry for entry in _get_monster_core(game_version)}
        _monster_core_by_id_cache[game_version] = cached
    return cached


def _get_monster_index(game_version, language):
    cache_key = (game_version, language)
    cached = _monster_index_cache.get(cache_key)
    if cached is not None:
        return cached

    core = _get_monster_core(game_version)

    monsters = []
    for entry in core:
        names = entry['names']
        name = names.get(language) or names.get('en') or '#%s' % entry['id']
        monsters.append({
            'id': entry['id'],
            'name': name,
            'resource_count': entry['resource_count'],
            'item_count': entry['item_count'],
            'total_drops': entry['total_drops'],
            'level_min': entry['level_min'],
            'level_max': entry['level_max'],
            'weakest_element': entry.get('weakest_element'),
            'url': get_monster_link(entry['id'], name, game_version),
            'name_aliases': entry['name_aliases'],
            'search_blob': entry['search_blob'],
        })

    _monster_index_cache[cache_key] = monsters
    return monsters


def warm_caches():
    """Build the encyclopedia caches, run in a thread at wsgi startup."""
    for game_version, _label in listed_game_versions():
        structure = get_structure(game_version)
        _get_light_core(structure)
        _item_groups(structure)
        for language in SUPPORTED_LANGUAGES:
            _get_light_index(structure, language)
            _get_monster_index(game_version, language)
        _get_monster_core_by_id(game_version)
        _monster_image_ids(game_version)
        _ingredient_icon_ids(game_version)
        _version_item_keys(game_version)
        _version_resource_keys(game_version)
        _get_resource_search_index(game_version)


def _get_monster_version_links(monster_id, current_game_version, language):
    """Cross-version monster links; ids are not shared, so english names must match."""
    links = []
    here = _get_monster_core_by_id(current_game_version).get(monster_id) or {}
    here_en = (here.get('names') or {}).get('en')
    for game_version, version_label in listed_game_versions():
        if game_version == current_game_version:
            continue
        entry = _get_monster_core_by_id(game_version).get(monster_id)
        if entry is None:
            continue
        names = entry['names']
        if not is_same_item_name(here_en, names.get('en')):
            continue
        monster_name = names.get(language) or names.get('en')
        if not monster_name:
            continue
        links.append({
            'game_version': game_version,
            'label': version_label,
            'name': monster_name,
            'resource_count': entry['resource_count'],
            'item_count': entry['item_count'],
            'url': get_monster_link(monster_id, monster_name, game_version),
        })
    return links


def encyclopedia_monsters(request):
    language = get_supported_language()
    t = _ui_text()
    mt = _monster_ui_text()
    game_version = getattr(request, 'game_version', 'dofus3')
    search_text = (request.GET.get('q') or '').strip()
    needle = _normalized_text(search_text) if search_text else ''
    drop_kind = request.GET.get('drop_kind', 'all')
    if drop_kind not in MONSTER_DROP_FILTERS:
        drop_kind = 'all'
    sort_key = request.GET.get('sort', 'name')
    if sort_key not in MONSTER_SORTS:
        sort_key = 'name'
    weakness = request.GET.get('weak', 'all')
    if weakness != 'all' and weakness not in _GRADE_ELEMENTS:
        weakness = 'all'

    monsters = []
    for entry in _get_monster_index(game_version, language):
        if drop_kind == 'resources' and entry['resource_count'] <= 0:
            continue
        if drop_kind == 'items' and entry['item_count'] <= 0:
            continue
        if drop_kind == 'both' and (entry['resource_count'] <= 0 or entry['item_count'] <= 0):
            continue
        if weakness != 'all' and entry.get('weakest_element') != weakness:
            continue
        if needle and needle not in entry['search_blob']:
            continue
        monsters.append(entry.copy())

    def monster_sort_key(entry):
        name_key = ((entry['name'] or '').lower(), entry['id'])
        if sort_key == 'total_drops':
            return (-entry['total_drops'],) + name_key
        if sort_key == 'resource_drops':
            return (-entry['resource_count'],) + name_key
        if sort_key == 'item_drops':
            return (-entry['item_count'],) + name_key
        if sort_key == 'level':
            return (entry['level_min'] is None, entry['level_min'] or 0) + name_key
        return name_key

    monsters.sort(key=monster_sort_key)
    paginator = Paginator(monsters, 60)
    page = request.GET.get('page', 1)
    try:
        page_obj = paginator.page(page)
    except PageNotAnInteger:
        page_obj = paginator.page(1)
    except EmptyPage:
        page_obj = paginator.page(paginator.num_pages)
    for entry in page_obj.object_list:
        entry['image_url'] = _monster_image_url(game_version, entry['id'])
        element = entry.get('weakest_element')
        entry['weakest_element_name'] = mt['%s_label' % element] if element else None

    preview_ids = [monster['id'] for monster in page_obj.object_list]
    if preview_ids:
        preview_conn = None
        try:
            preview_conn = sqlite3.connect(get_items_db_path(game_version))
            preview_cursor = preview_conn.cursor()
            previews = _get_monster_drop_previews(
                preview_cursor, preview_ids, language, game_version)
            for monster in page_obj.object_list:
                monster['sample_drops'] = previews.get(monster['id'], [])
        except Exception:
            for monster in page_obj.object_list:
                monster['sample_drops'] = []
        finally:
            if preview_conn is not None:
                preview_conn.close()

    query_without_page = request.GET.copy()
    if 'page' in query_without_page:
        del query_without_page['page']
    page_query_prefix = query_without_page.urlencode()
    if page_query_prefix:
        page_query_prefix = '%s&' % page_query_prefix

    drop_filter_options = [
        {
            'value': value,
            'label': mt['drop_filter_%s' % value],
            'selected': value == drop_kind,
        }
        for value in MONSTER_DROP_FILTERS
    ]
    has_levels = any(entry['level_min'] is not None
                     for entry in _get_monster_index(game_version, language))
    sort_options = [
        {
            'value': value,
            'label': mt['sort_%s' % value],
            'selected': value == sort_key,
        }
        for value in MONSTER_SORTS
        if value != 'level' or has_levels
    ]
    present_weaknesses = {entry['weakest_element']
                          for entry in _get_monster_index(game_version, language)
                          if entry.get('weakest_element')}
    weakness_options = []
    if present_weaknesses:
        weakness_options.append({
            'value': 'all',
            'label': mt['weakness_filter_all'],
            'selected': weakness == 'all',
        })
        weakness_options.extend(
            {
                'value': element,
                'label': mt['%s_label' % element],
                'selected': weakness == element,
            }
            for element in _GRADE_ELEMENTS
            if element in present_weaknesses
        )

    monsters_canonical = _paginated_canonical(
        request, '/encyclopedia/monsters/', game_version, page_obj)

    return set_response(
        request,
        'chardata/encyclopedia_monsters.html',
        {
            'request': request,
            'char_id': 0,
            't': t,
            'mt': mt,
            'canonical_url': monsters_canonical,
            'breadcrumb_jsonld': _breadcrumb_jsonld([
                ('Dofus Fashionista', _absolute_versioned_url('/')),
                (t.get('title') or 'Encyclopedia',
                 _absolute_versioned_url('/encyclopedia/', game_version)),
                (mt['monsters_label'], monsters_canonical),
            ]),
            'monsters_page': page_obj,
            'page_links': pagination_items(page_obj),
            'monsters_count': len(monsters),
            'search_text': search_text,
            'drop_kind': drop_kind,
            'sort_key': sort_key,
            'weakness_filter': weakness,
            'drop_filter_options': drop_filter_options,
            'sort_options': sort_options,
            'weakness_options': weakness_options,
            'page_query_prefix': page_query_prefix,
        },
    )


def _monster_not_found_response(request, monster_id=None, slug=None, current_name=None):
    language = get_supported_language()
    mt = _monster_ui_text()
    game_version = getattr(request, 'game_version', 'dofus3')
    if monster_id is None:
        requested_name = _humanize_missing_slug(slug, mt['monster_kind_label'])
    else:
        requested_name = _resolve_missing_monster_name(
            monster_id, slug, language, game_version, current_name=current_name)
    return _encyclopedia_missing_response(
        request, 'monster', requested_name,
        elsewhere=_versions_carrying(
            'monster', game_version, language, slug=slug,
            monster_id=monster_id))


def _resource_not_found_response(request, subtype, ankama_id, slug=None, current_name=None):
    language = get_supported_language()
    game_version = getattr(request, 'game_version', 'dofus3')
    requested_name = _resolve_missing_resource_name(
        subtype, ankama_id, slug, language, game_version, current_name=current_name)
    return _encyclopedia_missing_response(
        request, 'resource', requested_name,
        elsewhere=_versions_carrying(
            'resource', game_version, language, slug=slug,
            subtype=subtype, ankama_id=ankama_id))


def _grade_level_span(grades):
    """'22-30' or '22' from the grades."""
    levels = [g['level'] for g in grades if g.get('level') is not None]
    if not levels:
        return None
    low, high = min(levels), max(levels)
    return '%d-%d' % (low, high) if high != low else '%d' % low


_GRADE_ELEMENTS = ('earth', 'fire', 'water', 'air', 'neutral')


def _weakest_elements(grade):
    """Lowest-resistance elements of a grade, empty if missing or all equal."""
    present = {key: grade.get(key) for key in _GRADE_ELEMENTS
               if grade.get(key) is not None}
    if len(present) < 2:
        return set()
    low = min(present.values())
    if low == max(present.values()):
        return set()
    return {key for key, value in present.items() if value == low}


def _consistent_weakest(grades):
    """Element every grade is weakest to, or None."""
    weak_sets = [grade.get('weakest') or set() for grade in grades]
    if not weak_sets or any(len(weak) != 1 for weak in weak_sets):
        return None
    elements = set().union(*weak_sets)
    return next(iter(elements)) if len(elements) == 1 else None


def _spell_description_lines(spell_grades, monster_grades, describe, fallback):
    """[{'text', 'grades'}] at the monster grades casting each; no grades if one covers all."""
    lines = []
    for grade in monster_grades:
        spell_grade = spell_grades[grade - 1] if 0 < grade <= len(spell_grades) else None
        text = describe(spell_grade) if spell_grade else None
        if not text:
            continue
        line = next((line for line in lines if line['text'] == text), None)
        if line is None:
            line = {'text': text, 'grades': []}
            lines.append(line)
        line['grades'].append(grade)
    if not lines and fallback:
        lines = [{'text': fallback, 'grades': []}]
    if len(lines) == 1 and len(lines[0]['grades']) == len(monster_grades):
        lines[0]['grades'] = []
    return lines


def _monster_spells(cursor, monster_ankama_id, language, monster_grades=None,
                    grade_texts=False):
    """Monster spells in order, with cost and range at the first grade casting each, and texts."""
    rows = cursor.execute(
        """
        SELECT ms.spell_ankama_id, ms.grade_mapping,
               COALESCE(mine.name, fallback.name),
               mine.description, fallback.description
        FROM monster_spells ms
        LEFT JOIN monster_spell_names mine
          ON mine.spell_ankama_id = ms.spell_ankama_id AND mine.language = ?
        LEFT JOIN monster_spell_names fallback
          ON fallback.spell_ankama_id = ms.spell_ankama_id AND fallback.language = 'en'
        WHERE ms.monster_ankama_id = ?
        ORDER BY ms.position
        """, (language, monster_ankama_id)).fetchall()
    wanted = {}
    for spell_id, mapping, name, _mine, _fallback in rows:
        if not name:
            continue
        grades = [int(grade) for grade in (mapping or '').split(',') if grade.isdigit()]
        wanted[spell_id] = next((grade for grade in grades if grade), 0) if grades else 1

    details = {}
    levels = {}
    by_grade = {}
    if wanted:
        placeholders = ','.join('?' * len(wanted))
        if grade_texts:
            query = """
                SELECT l.spell_ankama_id, l.grade, l.ap_cost, l.range_min, l.range_max,
                       mine.description, fallback.description
                FROM monster_spell_levels l
                LEFT JOIN monster_spell_grade_descriptions mine
                  ON mine.spell_ankama_id = l.spell_ankama_id AND mine.grade = l.grade
                 AND mine.language = ?
                LEFT JOIN monster_spell_grade_descriptions fallback
                  ON fallback.spell_ankama_id = l.spell_ankama_id AND fallback.grade = l.grade
                 AND fallback.language = 'en'
                WHERE l.spell_ankama_id IN (%s)
                """ % placeholders
            params = [language] + list(wanted)
        else:
            query = """
                SELECT spell_ankama_id, grade, ap_cost, range_min, range_max, NULL, NULL
                FROM monster_spell_levels
                WHERE spell_ankama_id IN (%s)
                """ % placeholders
            params = list(wanted)
        for row in cursor.execute(query, params):
            levels[row[0], row[1]] = row[2:5]
            if wanted.get(row[0]) == row[1]:
                details[row[0]] = row[2:5]
            for index, text in enumerate(row[5:]):
                if text:
                    by_grade.setdefault((row[0], index), {})[row[1]] = text

    spells = []
    for spell_id, mapping, name, mine, fallback in rows:
        if not name:
            continue
        ap_cost, range_min, range_max = details.get(spell_id, (None, None, None))
        spell_grades = [int(grade) for grade in (mapping or '').split(',') if grade.isdigit()]
        graded = (spell_id, 0) in by_grade or (spell_id, 1) in by_grade
        if (spell_id, 0) in by_grade:
            describe = by_grade[(spell_id, 0)].get
        elif mine:
            describe = lambda _grade, text=mine: text
        elif (spell_id, 1) in by_grade:
            describe = by_grade[(spell_id, 1)].get
        else:
            describe = lambda _grade, text=fallback: text
        cast_at = [levels.get((spell_id, spell_grades[grade - 1])
                              if 0 < grade <= len(spell_grades) else None,
                              (ap_cost, range_min, range_max)) for grade in monster_grades or ()]
        spells.append({
            'id': spell_id,
            'name': name,
            'descriptions': _spell_description_lines(
                spell_grades, monster_grades or range(1, len(spell_grades) + 1),
                describe, None if graded else mine or fallback),
            'ap_cost': ap_cost,
            'range_min': range_min,
            'range_max': range_max,
            'has_range': range_max is not None,
            'spell_grades': spell_grades,
            'ap_costs': per_grade(['%d' % (level[0] or 0) for level in cast_at]),
            'ranges': per_grade(['%s-%s' % level[1:] for level in cast_at]),
        })
    return spells


def encyclopedia_monster(request, monster_id, slug=None):
    language = get_supported_language()
    t = _ui_text()
    mt = _monster_ui_text()
    game_version = getattr(request, 'game_version', 'dofus3')
    target_monster_id = safe_int(monster_id, None)
    if target_monster_id is None:
        return _monster_not_found_response(request, slug=slug)

    monster_name = None
    monster_names_by_language = {}
    url_language = language
    guessed_language = True
    resource_drops = []
    item_drops = []
    grades = []
    share_labels = {}
    conn = None
    try:
        conn = sqlite3.connect(get_items_db_path(game_version))
        cursor = conn.cursor()
        if not _db_table_exists(cursor, 'monster_names'):
            return _monster_not_found_response(request, target_monster_id, slug)
        monster_name = _get_monster_display_name(cursor, target_monster_id, language)
        # No real name in any language
        if (monster_name == '#%s' % target_monster_id
                or not has_display_name({language: monster_name})):
            return _monster_not_found_response(request, target_monster_id, slug)

        # The slug names the language
        monster_names_by_language = _get_monster_names_by_language(
            cursor, target_monster_id)
        url_language = language_from_stale_slug(slug, _normalized_slug,
                                                monster_names_by_language,
                                                preferred=reader_language(request, language))
        guessed_language = url_language is None
        if url_language is None:
            url_language = language
        elif url_language != language:
            translation.activate(url_language)
            language = url_language
            t = _ui_text()
            mt = _monster_ui_text()
            monster_name = _get_monster_display_name(
                cursor, target_monster_id, language)

        # Per-grade stats
        if _db_table_exists(cursor, 'monster_grades'):
            optional = _optional_grade_columns(cursor)
            share_labels = _summoner_share_labels(cursor, language)
            for row in cursor.execute(
                    """
                    SELECT grade, level, life_points, action_points,
                           movement_points, earth_resistance, fire_resistance,
                           water_resistance, air_resistance, neutral_resistance, %s
                    FROM monster_grades
                    WHERE monster_ankama_id = ?
                    ORDER BY grade
                    """ % ', '.join(column for _key, column in optional),
                    (target_monster_id,)):
                grade = {
                    'grade': row[0], 'level': row[1], 'hp': row[2],
                    'ap': row[3], 'mp': row[4], 'earth': row[5],
                    'fire': row[6], 'water': row[7], 'air': row[8],
                    'neutral': row[9],
                }
                grade.update(zip((key for key, _column in optional), row[10:]))
                wisdom = grade.pop('wisdom')
                for key in ('ap_dodge', 'mp_dodge'):
                    if wisdom is None or grade[key] is None:
                        grade[key] = None
                    else:
                        grade[key] += wisdom // wisdom_per_ap_mp_dodge_point(game_version)
                grade['weakest'] = _weakest_elements(grade)
                grades.append(grade)
        # Subareas, French as fallback
        subareas = []
        if _db_table_exists(cursor, 'monster_subareas'):
            rows = cursor.execute(
                """
                SELECT name FROM monster_subareas
                WHERE monster_ankama_id = ? AND language = ?
                ORDER BY position
                """, (target_monster_id, language)).fetchall()
            if not rows and language != 'fr':
                rows = cursor.execute(
                    """
                    SELECT name FROM monster_subareas
                    WHERE monster_ankama_id = ? AND language = 'fr'
                    ORDER BY position
                    """, (target_monster_id,)).fetchall()
            subareas = [row[0] for row in rows]

        spells = []
        if _db_table_exists(cursor, 'monster_spells'):
            spells = _monster_spells(
                cursor, target_monster_id, language,
                [grade['grade'] for grade in grades],
                _db_table_exists(cursor, 'monster_spell_grade_descriptions'))
        has_own_damage = False
        if grades and _db_table_exists(cursor, 'monster_spell_damage'):
            has_own_damage = add_damage_lines(
                cursor, target_monster_id, spells, [grade['grade'] for grade in grades])
            for spell in spells:
                for hit in spell['hits']:
                    hit['label'] = mt.get('%s_label' % hit['element']) or _('Best element')
                    if hit['steals']:
                        hit['label'] = _('%(element)s (steal)') % {'element': hit['label']}
                    if hit['drawn']:
                        hit['label'] = _('%(element)s (at random)') % {'element': hit['label']}

        if monster_name.startswith('#'):
            return _monster_not_found_response(request, target_monster_id, slug)

        if _db_table_exists(cursor, 'resource_drops'):
            cursor.execute(
                """
                SELECT d.resource_ankama_id, d.rate,
                       (SELECT name FROM item_recipe_ingredient_names
                        WHERE ingredient_ankama_id = d.resource_ankama_id
                          AND ingredient_subtype = 'resources'
                          AND language = ? LIMIT 1),
                       (SELECT name FROM item_recipe_ingredient_names
                        WHERE ingredient_ankama_id = d.resource_ankama_id
                          AND ingredient_subtype = 'resources'
                          AND language = 'en' LIMIT 1),
                       d.conditions
                FROM resource_drops d
                WHERE d.monster_ankama_id = ?
                ORDER BY d.rate DESC
                """,
                (language, target_monster_id))
            for resource_id, rate, name_loc, name_en, conditions in cursor.fetchall():
                resource_name = name_loc or name_en or ('#%s' % resource_id)
                resource_drops.append({
                    'id': resource_id,
                    'name': resource_name,
                    'rate': rate,
                    'url': get_resource_link('resources', resource_id, resource_name, game_version),
                    'has_conditions': bool(conditions),
                    'conditions_text': _drop_conditions_text(conditions, mt),
                })

        if _db_table_exists(cursor, 'item_drops'):
            cursor.execute(
                """
                SELECT d.item, d.rate, i.ankama_id, i.ankama_type, i.name, i.level, it.name,
                       COALESCE(
                           (SELECT item_names.name FROM item_names
                             WHERE item_names.item = i.id AND item_names.language = ? LIMIT 1),
                           (SELECT item_names.name FROM item_names
                            WHERE item_names.item = i.id AND item_names.language = 'en' LIMIT 1),
                           i.name
                       ) AS localized_name,
                       d.conditions
                FROM item_drops d
                JOIN items i ON i.id = d.item
                LEFT JOIN item_types it ON it.id = i.type
                WHERE d.monster_ankama_id = ? AND COALESCE(i.removed, 0) = 0
                ORDER BY d.rate DESC, localized_name ASC
                """,
                (language, target_monster_id))
            for (_item_id, rate, item_ankama_id, item_ankama_type, item_name, item_level,
                 item_type_name, localized_item_name, conditions) in cursor.fetchall():
                item_drops.append({
                    'name': localized_item_name,
                    'level': item_level,
                    'type_name': _piece_label(item_type_name, item_ankama_type, language),
                    'rate': rate,
                    'url': _item_page_link(game_version, item_ankama_type,
                                           item_ankama_id, localized_item_name,
                                           language),
                    'image_url': static(get_image_url(
                        item_type_name, item_name, game_version)),
                    'has_conditions': bool(conditions),
                    'conditions_text': _drop_conditions_text(conditions, mt),
                })
    except Exception:
        return _monster_not_found_response(request, target_monster_id, slug, monster_name)
    finally:
        if conn is not None:
            conn.close()

    if not resource_drops and not item_drops:
        return _monster_not_found_response(request, target_monster_id, slug, monster_name)

    moved = redirect_to_own_address(
        request, lambda: get_monster_link(target_monster_id, monster_name,
                                          game_version),
        language, guessed_language)
    if moved is not None:
        return moved

    monster_version_links = _get_monster_version_links(
        target_monster_id, game_version, language)
    canonical_path = get_monster_link(target_monster_id, monster_name, game_version)
    canonical_url = 'https://dofusfashionista.gg' + (canonical_path or '/encyclopedia/monsters/')
    alternate_urls = build_alternate_urls(
        lambda name: get_monster_link(target_monster_id, name, game_version),
        monster_names_by_language, 'https://dofusfashionista.gg',
        _normalized_slug)
    redirect_to = redirect_target_for_user(request, url_language, alternate_urls)
    if redirect_to:
        return mark_varies_on_cookie(redirect(redirect_to))
    encyclopedia_url = _absolute_versioned_url('/encyclopedia/', game_version)
    monsters_url = _absolute_versioned_url('/encyclopedia/monsters/', game_version)
    breadcrumb_jsonld = _breadcrumb_jsonld([
        ('Dofus Fashionista', _absolute_versioned_url('/')),
        (t.get('title') or 'Encyclopedia', encyclopedia_url),
        (mt.get('monsters_label') or 'Monsters', monsters_url),
        (monster_name, canonical_url),
    ])

    weakest_key = _consistent_weakest(grades)
    weakness_element_name = mt.get('%s_label' % weakest_key) if weakest_key else None
    resistance_columns = [key for key in _GRADE_RESISTANCE_COLUMNS
                          if any(g.get(key) for g in grades)]

    return set_response(
        request,
        'chardata/encyclopedia_monster.html',
        {
            'request': request,
            'char_id': 0,
            't': t,
            'mt': mt,
            'canonical_url': canonical_url,
            'alternate_urls': alternate_urls,
            'breadcrumb_jsonld': breadcrumb_jsonld,
            'monster': {
                'id': target_monster_id,
                'name': monster_name,
                'image_url': _monster_image_url(game_version, target_monster_id),
            },
            'resource_drops': resource_drops,
            'item_drops': item_drops,
            'grades': grades,
            'has_weakness': any(g['weakest'] for g in grades),
            'has_summoner_hp': any(g.get('summoner_hp') for g in grades),
            'summoner_share_lines': _summoner_share_lines(grades, mt, share_labels),
            'has_dodge': any(g.get('ap_dodge') is not None or g.get('mp_dodge') is not None
                             for g in grades),
            'resistance_labels': [mt['%s_label' % key] for key in resistance_columns],
            'resistance_rows': [{'grade': g['grade'], 'values': [g[key] for key in resistance_columns]}
                                for g in grades] if resistance_columns else [],
            'weakness_element_name': weakness_element_name,
            'seo_description': _monster_seo_description(
                monster_name, grades, weakness_element_name, item_drops + resource_drops, spells),
            'level_span': _grade_level_span(grades),
            'level_title_detail': _level_title_detail(grades),
            'subareas': subareas,
            'spells': spells,
            'has_spell_damage': any(spell.get('hits') for spell in spells),
            'has_own_damage': has_own_damage,
            'spells_follow_grade': any(
                spell['ap_costs'] or spell['ranges']
                or any(hit['bases'] or hit['owns'] for hit in spell.get('hits') or ())
                for spell in spells),
            'monster_version_links': monster_version_links,
            'my_build_spells_path': _my_newest_build_path(request, game_version),
        })


def encyclopedia_resource(request, subtype, ankama_id, slug=None):
    """Resource page: items it crafts and monsters that drop it."""
    language = get_supported_language()
    t = _ui_text()
    game_version = getattr(request, 'game_version', 'dofus3')

    try:
        target_ankama_id = int(ankama_id)
    except (TypeError, ValueError):
        return redirect(version_reverse(request, 'encyclopedia'))

    resource_name = None
    resource_names_by_language = {}
    url_language = language
    guessed_language = True
    used_in = []
    drops = []
    conn = None
    try:
        conn = sqlite3.connect(get_items_db_path(game_version))
        cursor = conn.cursor()
        cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'item_recipe_ingredient_names'")
        if cursor.fetchone() is not None:
            cursor.execute(
                "SELECT name FROM item_recipe_ingredient_names "
                "WHERE ingredient_ankama_id = ? AND ingredient_subtype = ? AND language = ?",
                (target_ankama_id, subtype, language))
            row = cursor.fetchone()
            if row is None and language != 'en':
                cursor.execute(
                    "SELECT name FROM item_recipe_ingredient_names "
                    "WHERE ingredient_ankama_id = ? AND ingredient_subtype = ? AND language = 'en'",
                    (target_ankama_id, subtype))
                row = cursor.fetchone()
            if row is not None:
                resource_name = row[0]

            # The slug names the language
            resource_names_by_language = _get_resource_names_by_language(
                cursor, target_ankama_id, subtype)
            slug_language = language_from_stale_slug(
                slug, _normalized_slug, resource_names_by_language,
                preferred=reader_language(request, language))
            guessed_language = slug_language is None
            if slug_language is not None and slug_language != language:
                translation.activate(slug_language)
                language = slug_language
                url_language = slug_language
                t = _ui_text()
                resource_name = (resource_names_by_language.get(language)
                                 or resource_name)

        cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'item_recipes'")
        if resource_name is not None and cursor.fetchone() is not None:
            cursor.execute(
                """
                SELECT DISTINCT i.ankama_id, i.ankama_type, i.name, i.level, it.name,
                       COALESCE(
                           (SELECT item_names.name
                            FROM item_names
                            WHERE item_names.item = i.id
                              AND item_names.language = ?
                            LIMIT 1),
                           (SELECT item_names.name
                            FROM item_names
                            WHERE item_names.item = i.id
                              AND item_names.language = 'en'
                            LIMIT 1),
                           i.name
                       ) AS localized_name
                FROM item_recipes r
                JOIN items i ON i.id = r.item
                LEFT JOIN item_types it ON it.id = i.type
                WHERE r.ingredient_ankama_id = ? AND r.ingredient_subtype = ?
                  AND COALESCE(i.removed, 0) = 0
                ORDER BY i.level DESC, localized_name ASC
                """,
                (language, target_ankama_id, subtype))
            for (item_ankama_id, item_ankama_type, item_name, item_level,
                 item_type_name, localized_item_name) in cursor.fetchall():
                used_in.append({
                    'name': localized_item_name,
                    'level': item_level,
                    'type_name': _piece_label(item_type_name, item_ankama_type, language),
                    'url': get_item_link(item_ankama_type, item_ankama_id, localized_item_name,
                                         game_version=game_version),
                    'image_url': static(get_image_url(
                        item_type_name, item_name, game_version)),
                })

        # Resources are also dropped by monsters.
        cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'resource_drops'")
        if resource_name is not None and cursor.fetchone() is not None:
            cursor.execute(
                """
                SELECT d.monster_ankama_id, d.rate,
                       (SELECT name FROM monster_names
                        WHERE monster_ankama_id = d.monster_ankama_id AND language = ?),
                       (SELECT name FROM monster_names
                        WHERE monster_ankama_id = d.monster_ankama_id AND language = 'en'),
                       d.conditions
                FROM resource_drops d
                WHERE d.resource_ankama_id = ?
                ORDER BY d.rate DESC
                """,
                (language, target_ankama_id))
            drop_rows = cursor.fetchall()
            level_spans = _monster_level_spans(
                cursor, [row[0] for row in drop_rows])
            drops_ui = _monster_ui_text()
            level_label = drops_ui['level_label']
            for monster_id, rate, name_loc, name_en, conditions in drop_rows:
                monster_name = name_loc or name_en or ('#%s' % monster_id)
                span = level_spans.get(monster_id)
                drops.append({
                    'name': monster_name,
                    'rate': rate,
                    'url': get_monster_link(monster_id, monster_name, game_version),
                    'level': _drop_level_text(span, level_label),
                    'level_min': span[0] if span else None,
                    'has_conditions': bool(conditions),
                    'conditions_text': _drop_conditions_text(conditions, drops_ui),
                })
            drops.sort(key=lambda d: (-d['rate'],
                                      d['level_min'] if d['level_min'] is not None else 10 ** 9))
    except Exception:
        pass
    finally:
        if conn is not None:
            conn.close()

    if not resource_name or not used_in:
        return _resource_not_found_response(
            request, subtype, target_ankama_id, slug, current_name=resource_name)

    moved = redirect_to_own_address(
        request, lambda: get_resource_link(subtype, target_ankama_id,
                                           resource_name, game_version),
        language, guessed_language)
    if moved is not None:
        return moved

    canonical_path = get_resource_link(subtype, target_ankama_id, resource_name, game_version)
    canonical_url = 'https://dofusfashionista.gg' + (canonical_path or '/encyclopedia/')
    alternate_urls = build_alternate_urls(
        lambda name: get_resource_link(subtype, target_ankama_id, name,
                                       game_version),
        resource_names_by_language, 'https://dofusfashionista.gg',
        _normalized_slug)
    redirect_to = redirect_target_for_user(request, url_language, alternate_urls)
    if redirect_to:
        return mark_varies_on_cookie(redirect(redirect_to))
    encyclopedia_url = _absolute_versioned_url('/encyclopedia/', game_version)
    breadcrumb_jsonld = _breadcrumb_jsonld([
        ('Dofus Fashionista', _absolute_versioned_url('/')),
        (t.get('title') or 'Encyclopedia', encyclopedia_url),
        (resource_name, canonical_url),
    ])
    kind_label = (
        t['resource_kind_label'] if subtype == 'resources'
        else t.get('ingredient_kind_label', t['resource_kind_label']))

    resource_image = _ingredient_icon_url(game_version, target_ankama_id)

    return set_response(
        request,
        'chardata/encyclopedia_resource.html',
        {
            'request': request,
            'char_id': 0,
            't': t,
            'drop_conditions_label': _monster_ui_text()['drop_conditions_label'],
            'canonical_url': canonical_url,
            'alternate_urls': alternate_urls,
            'breadcrumb_jsonld': breadcrumb_jsonld,
            'resource': {
                'name': resource_name,
                'kind_label': kind_label,
                'subtype': subtype,
                'ankama_id': target_ankama_id,
            },
            'resource_image': resource_image,
            'used_in': used_in,
            'seo_description': _resource_seo_description(
                resource_name, kind_label, used_in),
            'drops': drops,
            'other_versions': _other_versions_with_resource(
                game_version, subtype, target_ankama_id, resource_name,
                language),
        })
