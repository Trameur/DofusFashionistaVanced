# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Two requests on one build at the same moment: each writes only what it changed, and an edit waits for the one before it."""
import functools

from django.db import transaction


class SavesWhatChanged:
    """For a model with a modified_time: save() writes the columns changed since the row was read and that time, never a stale copy of the others."""

    # The columns as the database gave or last took them, None for a row never read
    _stored = None

    @classmethod
    def from_db(cls, *args, **kwargs):
        row = super().from_db(*args, **kwargs)
        row._stored = row._columns()
        return row

    def refresh_from_db(self, using=None, fields=None, **kwargs):
        super().refresh_from_db(using=using, fields=fields, **kwargs)
        self._note_stored(fields)

    def save(self, *args, **kwargs):
        read_here = (self._stored is not None and not self._state.adding
                     and self._stored.get('id') == self.pk)
        if read_here and not args and not kwargs:
            kwargs['update_fields'] = {'modified_time', *self._changed_columns()}
        super().save(*args, **kwargs)
        self._note_stored(kwargs.get('update_fields'))

    def _columns(self):
        return {field.attname: self.__dict__[field.attname] for field in self._meta.concrete_fields
                if field.attname in self.__dict__}

    def _changed_columns(self):
        return [name for name, value in self._columns().items()
                if name not in self._stored or self._stored[name] != value]

    def _note_stored(self, names):
        now = self._columns()
        if names is not None:
            if self._stored is None:
                return
            names = {self._meta.get_field(name).attname for name in names}
            now = {**self._stored, **{name: now[name] for name in names if name in now}}
        self._stored = now


def locks_the_build(view):
    """For a view that edits what the build of char_id already holds: a second edit waits, then reads what the first one saved."""
    @functools.wraps(view)
    def locked(request, char_id, *args, **kwargs):
        from chardata.models import Char
        with transaction.atomic():
            # Before the view reads the build: MySQL would go on giving it the row as it was
            list(Char.objects.select_for_update().filter(pk=char_id).values_list('pk'))
            return view(request, char_id, *args, **kwargs)
    return locked
