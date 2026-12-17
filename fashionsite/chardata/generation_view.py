# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from chardata.models import SolutionGeneration
from chardata.solution_history import (MAX_KEPT_GENERATIONS, rename_generation,
                                       set_generation_kept)
from chardata.util import get_char_or_raise


def _char_and_generation(request, char_id, generation_id):
    char = get_char_or_raise(request, char_id)
    return char, get_object_or_404(SolutionGeneration,
                                   pk=generation_id,
                                   char=char,
                                   game_version=char.game_version)


@require_POST
def keep_generation(request, char_id, generation_id):
    char, generation = _char_and_generation(request, char_id, generation_id)
    kept = request.POST.get('kept') == 'true'
    if not set_generation_kept(char, generation, kept):
        return JsonResponse(
            {'error': _('You already keep %(count)s solutions. Remove the star from one of them first.')
                      % {'count': MAX_KEPT_GENERATIONS}},
            status=409)
    return JsonResponse({'kept': kept})


@require_POST
def name_generation(request, char_id, generation_id):
    char, generation = _char_and_generation(request, char_id, generation_id)
    return JsonResponse(
        {'name': rename_generation(char, generation, request.POST.get('name', ''))})
