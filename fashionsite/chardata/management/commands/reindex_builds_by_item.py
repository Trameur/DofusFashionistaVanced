"""Rebuild ItemInSharedBuild and ItemPopularity from every calculated build."""
import collections
import json
from tempfile import TemporaryFile

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from chardata.models import Char, ItemInSharedBuild, ItemPopularity
from chardata.solution import get_solution


class Command(BaseCommand):
    help = 'Rebuild the item usage data the encyclopedia reads.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--limit', type=int, default=0,
            help='report only the first N builds without writing; 0 rebuilds all')
        parser.add_argument(
            '--shared-only', action='store_true',
            help='rebuild only the public builds, leave the counts alone')

    def handle(self, *args, **options):
        from fashionistapulp.structure import (get_current_game_version, get_structure,
                                               set_current_game_version)

        builds = (Char.objects.filter(deleted=False)
                  .exclude(minimal_solution=b'')
                  .only('id', 'minimal_solution', 'game_version', 'level',
                        'link_shared'))
        if options['shared_only']:
            builds = builds.filter(link_shared=True)
        limit = options['limit']
        if limit < 0:
            raise CommandError('--limit must be nonnegative')

        complet = not options['shared_only'] and not limit
        portes = collections.Counter()
        niveaux = collections.Counter()
        lus = illisibles = public = 0
        previous = get_current_game_version()
        structures = {}

        def structure_of(version):
            if version not in structures:
                try:
                    structures[version] = get_structure(version)
                except Exception:
                    structures[version] = None
            return structures[version]

        with TemporaryFile(mode='w+t', encoding='utf-8') as stage:
            for build in self._builds(builds, limit):
                version = build.game_version or 'dofus3'
                try:
                    set_current_game_version(version)
                    solution = get_solution(build)
                    worn = (None if solution is None else
                            self._levels_by_id(structure_of(version), solution.item_list or []))
                except Exception:
                    worn = None
                finally:
                    set_current_game_version(previous)
                if worn is None:
                    illisibles += 1
                    continue
                lus += 1
                if complet:
                    niveaux[(version, build.level or 0)] += 1
                for ankama_id, level in worn.items():
                    if complet and (build.level or 0) >= level:
                        portes[(version, ankama_id)] += 1
                    if build.link_shared:
                        public += 1
                        if not limit:
                            stage.write(json.dumps([ankama_id, version, build.pk]) + '\n')

            self.stdout.write('builds read      : %d' % lus)
            self.stdout.write('unreadable       : %d' % illisibles)
            self.stdout.write('named public     : %d rows' % public)
            if limit:
                self.stdout.write(self.style.WARNING('limited pass: no data changed.'))
                return

            comptes = (self._eligible_par_objet(structure_of, portes, niveaux)
                       if complet else [])
            stage.seek(0)
            with transaction.atomic():
                ItemInSharedBuild.objects.all().delete()
                batch = []
                for line in stage:
                    ankama_id, version, char_id = json.loads(line)
                    batch.append(ItemInSharedBuild(
                        ankama_id=ankama_id, game_version=version, char_id=char_id))
                    if len(batch) == 1000:
                        ItemInSharedBuild.objects.bulk_create(batch, ignore_conflicts=True)
                        batch = []
                if batch:
                    ItemInSharedBuild.objects.bulk_create(batch, ignore_conflicts=True)
                if complet:
                    ItemPopularity.objects.all().delete()
                    ItemPopularity.objects.bulk_create(comptes, batch_size=1000,
                                                       ignore_conflicts=True)
                    from chardata.models import SiteSetting
                    SiteSetting.objects.update_or_create(
                        key='item_popularity_computed_at',
                        defaults={'value': timezone.now().date().isoformat()})

        if complet:
            self.stdout.write('counted items    : %d' % len(comptes))
        else:
            self.stdout.write(self.style.WARNING('shared builds only: usage counts unchanged.'))

    def _builds(self, builds, limit):
        builds = builds.order_by('pk')
        last = None
        while True:
            size = min(limit, 500) if limit else 500
            page = builds if last is None else builds.filter(pk__gt=last)
            rows = list(page[:size])
            yield from rows
            if len(rows) < size or limit == size:
                return
            last = rows[-1].pk
            if limit:
                limit -= size

    def _levels_by_id(self, structure, items):
        """{ankama id: level} of these items; a mount that shares its id with an equipment is left out."""
        levels = {}
        for item in items:
            ankama_id = getattr(item, 'ankama_id', None)
            if not ankama_id:
                continue
            owner = structure.get_item_by_ankama_id(ankama_id) if structure is not None else None
            if owner is not None and (getattr(owner, 'ankama_type', None)
                                      != getattr(item, 'ankama_type', None)):
                continue
            levels[ankama_id] = getattr(owner, 'level', 0) or 0
        return levels

    def _eligible_par_objet(self, structure_of, portes, niveaux):
        """Builds at or above each item's level, per version, from a level histogram."""
        au_dessus = {}
        for version in {v for v, _ in niveaux}:
            par_niveau = sorted(
                ((niveau, n) for (v, niveau), n in niveaux.items()
                 if v == version), reverse=True)
            cumul, suffixe = 0, {}
            for niveau, n in par_niveau:
                cumul += n
                suffixe[niveau] = cumul
            au_dessus[version] = (sorted(suffixe), suffixe, cumul)

        import bisect
        comptes = []
        for (version, ankama_id), n in portes.items():
            structure = structure_of(version)
            item = (structure.get_item_by_ankama_id(ankama_id)
                    if structure is not None else None)
            niveau_objet = getattr(item, 'level', 0) or 0
            cles, suffixe, total = au_dessus.get(version, ([], {}, 0))
            # First recorded level at or above the item's own
            i = bisect.bisect_left(cles, niveau_objet)
            eligibles = suffixe[cles[i]] if i < len(cles) else 0
            comptes.append(ItemPopularity(
                ankama_id=ankama_id, game_version=version,
                builds=n, eligible=eligibles))
        return comptes
