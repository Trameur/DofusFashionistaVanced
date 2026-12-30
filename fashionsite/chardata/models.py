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

import logging
import re

from django import forms
from django.contrib.auth.models import User
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.forms.widgets import Textarea

from chardata.build_saves import SavesWhatChanged
from chardata.data_versions import current_data_version

_CONTROL_CHARACTERS = re.compile(r'[\x00-\x1f\x7f-\x9f]')


class Char(SavesWhatChanged, models.Model):
    owner = models.ForeignKey(User, null=True, on_delete=models.CASCADE)
    created_time = models.DateTimeField(auto_now_add=True, blank=True, null=True)
    modified_time = models.DateTimeField(auto_now=True, blank=True, null=True)
    name = models.CharField(max_length=50)
    char_name = models.CharField(max_length=50)
    char_class = models.CharField(max_length=20)
    char_build = models.CharField(max_length=50)
    level = models.IntegerField()
    minimum_stats = models.BinaryField()
    minimum_crits = models.BinaryField()
    stats_weight = models.BinaryField()
    minimal_solution = models.BinaryField(default=b'')
    link_shared = models.BooleanField()
    # Publish at the first solution; cleared once the owner touches the switch
    auto_publish = models.BooleanField(default=False)
    view_count = models.IntegerField(default=0)
    options = models.BinaryField()
    inclusions = models.BinaryField()
    exclusions = models.BinaryField()
    aspects = models.BinaryField(default=b'')
    empty_slots = models.BinaryField(default=b'')
    stat_overrides = models.BinaryField(default=b'')
    deleted = models.BooleanField(default=False)
    allow_points_distribution = models.BooleanField(default=True)
    # 0 male, 1 female, for the preview
    gender = models.IntegerField(default=0)
    # Five or six comma separated hex colors for the preview, empty for the default
    colors = models.CharField(max_length=48, blank=True, default='')
    # Slots the preview leaves off, e.g. "hat,cloak"
    hidden_parts = models.CharField(max_length=60, blank=True, default='')
    game_version = models.CharField(
        max_length=20,
        default='dofus3',
        db_index=True,
    )
    # Item data version (SITE_VERSIONS) at creation and at the last solve
    created_version = models.CharField(max_length=20, blank=True, default='')
    solved_version = models.CharField(max_length=20, blank=True, default='')
    solved_time = models.DateTimeField(null=True, blank=True)
    # When the stored set last changed; a plain save leaves it alone
    stuff_time = models.DateTimeField(null=True, blank=True)
    weapon_forge = models.CharField(max_length=255, blank=True, default='', db_default='')

    class Meta:
        indexes = [
            models.Index(fields=['game_version', 'link_shared', 'deleted',
                                 '-created_time'],
                         name='char_shared_browse'),
        ]

    def save(self, *args, **kwargs):
        # A line break in a name breaks the links built from it
        for field_name in ('name', 'char_name'):
            value = getattr(self, field_name, None)
            if value:
                setattr(self, field_name, _CONTROL_CHARACTERS.sub(' ', value))
        # MySQL strict mode rejects over-long values
        for field_name in ('name', 'char_name', 'char_build'):
            value = getattr(self, field_name, None)
            if value:
                limit = self._meta.get_field(field_name).max_length
                if len(value) > limit:
                    setattr(self, field_name, value[:limit])
        if self.pk is None:
            self.created_version = current_data_version(self.game_version)
        super().save(*args, **kwargs)

    def __unicode__(self):
        return self.name


CHAR_BLOBS = tuple(field.name for field in Char._meta.local_fields
                   if isinstance(field, models.BinaryField))


def blobs_a_list_skips(game_version):
    read = ('minimal_solution', 'options') if game_version == 'wakfu' else ()
    return [name for name in CHAR_BLOBS if name not in read]


class CharBaseStats(models.Model):
    char = models.ForeignKey(Char, on_delete=models.CASCADE)
    stat = models.CharField(max_length=30)
    total_value = models.IntegerField(default=0)
    scrolled_value = models.IntegerField(default=0)

class UserAlias(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    alias = models.CharField(max_length=50, null=True, blank=True, db_index=True)
    notify_comments = models.BooleanField(default=True)
    language = models.CharField(max_length=10, null=True, blank=True)
    # Character preview size in percent
    preview_size = models.IntegerField(default=100)
    # Read and written only through chardata.user_preferences
    preferences = models.JSONField(default=dict, blank=True)

class BuildVote(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    build = models.ForeignKey(Char, on_delete=models.CASCADE)
    vote_type = models.CharField(max_length=10, choices=[('like', 'Like'), ('favorite', 'Favorite')])
    created_time = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        unique_together = ('user', 'build', 'vote_type')
        indexes = [
            models.Index(fields=['build', 'vote_type']),
            models.Index(fields=['user', 'vote_type']),
        ]

class BuildView(models.Model):
    """One view per IP per 24h"""
    build = models.ForeignKey(Char, on_delete=models.CASCADE)
    ip_address = models.GenericIPAddressField()
    viewed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['build', 'ip_address', 'viewed_at']),
        ]

class BuildComment(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    build = models.ForeignKey(Char, on_delete=models.CASCADE)
    content = models.TextField(max_length=2000)
    created_time = models.DateTimeField(auto_now_add=True)
    deleted = models.BooleanField(default=False)

    class Meta:
        indexes = [
            models.Index(fields=['build', 'deleted', 'created_time']),
        ]

class BuildTag(models.Model):
    """name is lowercased, display_name is as typed."""
    char = models.ForeignKey(Char, on_delete=models.CASCADE, related_name='tags')
    name = models.CharField(max_length=40, db_index=True)
    display_name = models.CharField(max_length=40)
    created_time = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('char', 'name')
        indexes = [
            models.Index(fields=['name', 'char']),
        ]


class SolutionGeneration(models.Model):
    char = models.ForeignKey(Char, on_delete=models.CASCADE,
                             related_name='solution_generations')
    game_version = models.CharField(max_length=20, default='dofus3', db_index=True)
    minimal_solution = models.BinaryField()
    created_time = models.DateTimeField(auto_now_add=True)
    data_version = models.CharField(max_length=20, blank=True, default='')
    kept = models.BooleanField(default=False, db_default=False)
    name = models.CharField(max_length=60, blank=True, default='', db_default='')

    class Meta:
        ordering = ['-created_time', '-id']
        indexes = [
            models.Index(fields=['char', 'created_time']),
            models.Index(fields=['char', 'game_version', 'created_time']),
        ]


class UserFollow(models.Model):
    follower = models.ForeignKey(User, on_delete=models.CASCADE,
                                 related_name='following_set')
    followed = models.ForeignKey(User, on_delete=models.CASCADE,
                                 related_name='follower_set')
    created_time = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('follower', 'followed')
        indexes = [
            models.Index(fields=['followed', 'created_time']),
            models.Index(fields=['follower', 'created_time']),
        ]


class WorkshopItem(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    item_id = models.IntegerField()  # internal id from structure.items_dict
    game_version = models.CharField(max_length=20, default='dofus3')
    quantity = models.IntegerField(default=1)
    added_time = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'item_id', 'game_version')
        indexes = [
            models.Index(fields=['user', 'game_version', 'added_time']),
        ]


class WorkshopStock(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    game_version = models.CharField(max_length=20, default='dofus3')
    ingredient_ankama_id = models.IntegerField()
    ingredient_subtype = models.CharField(max_length=32)
    owned = models.IntegerField(default=0)
    updated_time = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('user', 'game_version', 'ingredient_ankama_id',
                           'ingredient_subtype')
        indexes = [
            models.Index(fields=['user', 'game_version']),
        ]


class WorkshopUndo(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    game_version = models.CharField(max_length=20, default='dofus3')
    workshop_item_id = models.IntegerField()
    item_id = models.IntegerField()
    stock_deltas = models.JSONField(default=list)
    created_time = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'workshop_item_id')
        indexes = [
            models.Index(fields=['user', 'created_time']),
        ]


class InventoryFolder(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    name = models.CharField(max_length=50)
    game_version = models.CharField(max_length=20, default='dofus3')
    created_time = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'name', 'game_version')
        indexes = [
            models.Index(fields=['user', 'game_version', 'name']),
        ]


class InventoryItem(models.Model):
    """custom_stats is JSON {stat_key: value}, empty for defaults."""
    folder = models.ForeignKey(InventoryFolder, on_delete=models.CASCADE,
                               related_name='items')
    item_id = models.IntegerField()  # internal id from structure.items_dict
    custom_stats = models.TextField(default='', blank=True)
    added_time = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['folder', 'added_time']),
        ]


class CommentReport(models.Model):
    """Three reporters auto-delete a comment."""

    REASON_CHOICES = [
        ('spam', 'Spam'),
        ('harassment', 'Harassment / insult'),
        ('off_topic', 'Off-topic'),
        ('other', 'Other'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE)
    comment = models.ForeignKey(BuildComment, on_delete=models.CASCADE)
    reason = models.CharField(max_length=20, choices=REASON_CHOICES, default='other')
    created_time = models.DateTimeField(auto_now_add=True)
    processed = models.BooleanField(default=False)

    class Meta:
        unique_together = ('user', 'comment')
        indexes = [
            models.Index(fields=['comment', 'processed']),
            models.Index(fields=['processed', 'created_time']),
        ]
    
class ContactForm(forms.Form):
    name = forms.CharField()
    email = forms.EmailField()
    topic = forms.CharField()
    message = forms.CharField(widget=Textarea())

class SolutionCounter(models.Model):
    input_hash = models.BigIntegerField(unique=True)
    get_count = models.IntegerField(default=0)
    game_version = models.CharField(max_length=20, default='dofus3', db_index=True)
    created_time = models.DateTimeField(auto_now_add=True, blank=True, null=True)
    modified_time = models.DateTimeField(auto_now=True, blank=True, null=True)

class SolutionMemory(models.Model):
    input_hash = models.BigIntegerField(unique=True)
    input = models.BinaryField()
    stored = models.BinaryField()

class ItemDbVersion(models.Model):
    dump_hash = models.CharField(max_length=255)
    created_time = models.DateField(auto_now_add=True, blank=True, null=True)

class SolutionMemoryHits(models.Model):
    count_hit = models.BigIntegerField(default=0)
    count_miss = models.BigIntegerField(default=0)
    day = models.DateField(unique=True)


class PageHit(models.Model):
    day = models.DateField(db_index=True)
    path = models.CharField(max_length=200)
    game_version = models.CharField(max_length=20, default='dofus3')
    # None: reader or robot unknown
    human = models.BooleanField(null=True)
    count = models.BigIntegerField(default=0)

    class Meta:
        unique_together = ('day', 'path', 'game_version', 'human')


class ImportSourceHit(models.Model):
    day = models.DateField(db_index=True)
    source = models.CharField(max_length=20)
    host = models.CharField(max_length=190, blank=True)
    game_version = models.CharField(max_length=20, default='dofus3')
    attempts = models.BigIntegerField(default=0)
    imported = models.BigIntegerField(default=0)

    class Meta:
        unique_together = ('day', 'source', 'host', 'game_version')


class ImportAttempt(models.Model):
    """Holds what was pasted on a failure, never who pasted it."""
    created = models.DateTimeField(auto_now_add=True, db_index=True)
    source = models.CharField(max_length=20)
    host = models.CharField(max_length=190, blank=True)
    page_version = models.CharField(max_length=20)
    build_version = models.CharField(max_length=20, blank=True)
    language = models.CharField(max_length=8, blank=True)
    ocr_language = models.CharField(max_length=8, blank=True)
    outcome = models.CharField(max_length=12, default='previewed')
    reason = models.CharField(max_length=30, blank=True)
    http_status = models.PositiveSmallIntegerField(null=True, blank=True)
    link = models.CharField(max_length=2000, blank=True)
    text = models.TextField(blank=True)
    unread = models.JSONField(default=dict, blank=True)
    summary = models.JSONField(default=dict, blank=True)
    # Visitor and paste hashed, blanked after an hour
    paste_hash = models.CharField(max_length=64, blank=True, db_index=True)
    nonce = models.CharField(max_length=16, unique=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    logged_in = models.BooleanField(default=False)


class ImportAttemptImage(models.Model):
    attempt = models.ForeignKey(ImportAttempt, on_delete=models.CASCADE,
                                related_name='images')
    image = models.BinaryField()
    size = models.PositiveIntegerField()
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()
    created = models.DateTimeField(auto_now_add=True, db_index=True)


class ExportHit(models.Model):
    day = models.DateField(db_index=True)
    destination = models.CharField(max_length=20)
    host = models.CharField(max_length=190, blank=True)
    game_version = models.CharField(max_length=20, default='dofus3')
    count = models.BigIntegerField(default=0)

    class Meta:
        unique_together = ('day', 'destination', 'host', 'game_version')


class UsageHit(models.Model):
    """Nothing about the reader is stored; every field comes from a short whitelist."""
    day = models.DateField(db_index=True)
    design = models.CharField(max_length=10)
    theme = models.CharField(max_length=5)
    theme_mode = models.CharField(max_length=6)
    device = models.CharField(max_length=7)
    language = models.CharField(max_length=8, blank=True)
    game_version = models.CharField(max_length=20, default='dofus3')
    human = models.BooleanField(null=True)
    count = models.BigIntegerField(default=0)

    class Meta:
        unique_together = ('day', 'design', 'theme', 'theme_mode', 'device',
                           'language', 'game_version', 'human')


class AdminSnapshot(models.Model):
    key = models.CharField(max_length=120, unique=True)
    made = models.DateTimeField()
    payload = models.TextField()


class SiteSetting(models.Model):
    key = models.CharField(max_length=60, unique=True)
    value = models.TextField(blank=True)


class RateCounter(models.Model):
    key = models.CharField(max_length=190, unique=True)
    window_start = models.DateTimeField()
    count = models.IntegerField(default=0)

    def __str__(self):
        return '%s x%d' % (self.key, self.count)


class LongSearch(models.Model):
    """Run outside the request by the long_search_worker command, one lane per process."""
    QUEUED = 'queued'
    RUNNING = 'running'
    FOUND = 'found'
    NO_SET = 'no_set'
    FAILED = 'failed'
    # The build changed during the search, whose result was dropped
    CHANGED = 'changed'

    char = models.ForeignKey(Char, on_delete=models.CASCADE)
    level = models.CharField(max_length=10)
    scale = models.IntegerField()
    visitor = models.CharField(max_length=190, db_index=True)
    address = models.CharField(max_length=64, blank=True, default='')
    state = models.CharField(max_length=10, default=QUEUED, db_index=True)
    created = models.DateTimeField(db_index=True)
    seen = models.DateTimeField()
    started = models.DateTimeField(null=True, blank=True)
    beat = models.DateTimeField(null=True, blank=True)
    finished = models.DateTimeField(null=True, blank=True)
    failure = models.TextField(blank=True, default='')
    lane = models.IntegerField(null=True, blank=True)
    tries = models.IntegerField(default=0, db_default=0)
    #: 'solve', 'continue', 'closest' or 'change'
    kind = models.CharField(max_length=10, default='solve', db_default='solve')
    args = models.TextField(blank=True, default='', db_default='')
    extended = models.BooleanField(default=False, db_default=False)
    threads = models.IntegerField(null=True, blank=True)

    def __str__(self):
        return '%s %s %s' % (self.char_id, self.level, self.state)


class LongSearchLease(models.Model):
    """The one worker allowed to run a lane's searches while it keeps beating; pk is the lane plus one."""
    holder = models.CharField(max_length=64)
    beat = models.DateTimeField()


class ActiveVisitor(models.Model):
    """A salted hash that changes every day, nothing else."""
    key = models.CharField(max_length=64, unique=True)
    seen = models.DateTimeField(db_index=True)
    human = models.BooleanField()

from django.contrib.auth.signals import user_logged_in
from django.utils import translation as _translation


class VisitSource(models.Model):
    day = models.DateField(db_index=True)
    source = models.CharField(max_length=100)
    # 'organic', 'referral', 'none' for a bare arrival, or utm_medium
    medium = models.CharField(max_length=40)
    campaign = models.CharField(max_length=60, blank=True)
    language = models.CharField(max_length=10, blank=True)
    # Cloudflare's CF-IPCountry, blank without Cloudflare
    country = models.CharField(max_length=2, blank=True)
    human = models.BooleanField(null=True)
    count = models.BigIntegerField(default=0)

    class Meta:
        unique_together = ('day', 'source', 'medium', 'campaign', 'language',
                           'country', 'human')

    def __str__(self):
        return '%s %s/%s %s' % (self.day, self.source, self.medium, self.count)


class SupportClick(models.Model):
    day = models.DateField(db_index=True)
    language = models.CharField(max_length=10, blank=True)
    source = models.CharField(max_length=20, default='support')
    count = models.BigIntegerField(default=0)

    class Meta:
        unique_together = ('day', 'language', 'source')

    def __str__(self):
        return '%s %s %s' % (self.day, self.language, self.count)


class Supporter(models.Model):
    """An entry with no account is a donor not known."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='supporter',
                                null=True, blank=True)
    since = models.DateField()
    until = models.DateField(null=True, blank=True)
    coffees = models.PositiveIntegerField(default=1)
    show_badge = models.BooleanField(default=True)
    show_on_list = models.BooleanField(default=False)

    def __str__(self):
        return 'supporter %s since %s' % (self.user_id, self.since)


class KofiDonation(models.Model):
    """The transaction id makes a repeated delivery count once."""
    WAITING, AUTOMATIC, BY_HAND, ANONYMOUS = 'waiting', 'automatic', 'by_hand', 'anonymous'

    transaction_id = models.CharField(max_length=64, unique=True)
    kofi_name = models.CharField(max_length=100, blank=True)
    day = models.DateField()
    # None until counted by hand: paid in another currency
    coffees = models.PositiveIntegerField(null=True, blank=True)
    state = models.CharField(max_length=10, default=WAITING, db_index=True, choices=[
        (WAITING, 'waiting'), (AUTOMATIC, 'linked automatically'),
        (BY_HAND, 'linked by hand'), (ANONYMOUS, 'kept anonymous')])
    message = models.CharField(max_length=500, blank=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    entry = models.OneToOneField(Supporter, on_delete=models.SET_NULL, null=True, blank=True)
    # The account's end date before this link and later ones, restored by an undo
    ended = models.DateField(null=True, blank=True)

    def __str__(self):
        return 'ko-fi donation %s (%s)' % (self.pk, self.state)


class KofiName(models.Model):
    """The key is chardata.kofi.name_key."""
    key = models.CharField(max_length=64, unique=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    by_hand = models.BooleanField(default=False)


@receiver(post_delete, sender=Supporter)
def _forget_kofi_names(sender, instance, **kwargs):
    if instance.user_id:
        KofiName.objects.filter(user_id=instance.user_id).delete()


class ItemPopularity(models.Model):
    """eligible counts the builds at or above the item level."""
    ankama_id = models.IntegerField()
    game_version = models.CharField(max_length=20, default='dofus3')
    builds = models.IntegerField(default=0)
    eligible = models.IntegerField(default=0)

    class Meta:
        unique_together = ('ankama_id', 'game_version')

    ENOUGH_WEARERS = 30

    @property
    def share(self):
        if not self.eligible or self.builds < self.ENOUGH_WEARERS:
            return None
        part = 100.0 * self.builds / self.eligible
        return None if round(part, 1) < 0.1 else part

    def __str__(self):
        return '%s %s: %s/%s' % (self.game_version, self.ankama_id,
                                 self.builds, self.eligible)


class ItemInSharedBuild(models.Model):
    ankama_id = models.IntegerField()
    game_version = models.CharField(max_length=20, default='dofus3')
    char = models.ForeignKey(Char, on_delete=models.CASCADE)

    class Meta:
        # Also the index for (ankama_id, game_version) lookups
        unique_together = ('ankama_id', 'game_version', 'char')

    def __str__(self):
        return '%s %s -> %s' % (self.game_version, self.ankama_id, self.char_id)


def public_handle(user_id):
    """For an account whose username would show its email address."""
    return 'Player%d' % user_id


@receiver(user_logged_in)
def _give_a_public_name_on_login(sender, request, user, **kwargs):
    from chardata.public_name import default_public_name
    try:
        alias, _created = UserAlias.objects.get_or_create(user=user)
        if not (alias.alias or '').strip():
            name = default_public_name(user)
            if name != user.username:
                alias.alias = name
                alias.save(update_fields=['alias'])
    except Exception:
        logging.getLogger(__name__).warning('no public name set', exc_info=True)


@receiver(user_logged_in)
def _claim_guest_builds_on_login(sender, request, user, **kwargs):
    from chardata.anon_projects import claim_guest_builds
    try:
        with transaction.atomic():
            claim_guest_builds(request, user)
    except Exception:
        logging.getLogger(__name__).warning('guest builds not claimed at login', exc_info=True)


@receiver(user_logged_in)
def _remember_language_on_login(sender, request, user, **kwargs):
    try:
        alias, _created = UserAlias.objects.get_or_create(user=user)
        if not alias.language:
            alias.language = _translation.get_language() or 'en'
            alias.save(update_fields=['language'])
    except Exception:
        pass
