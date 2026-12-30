# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The text part of a comment mail carries the names and the words as typed, and a build by its real name."""
from django.core import mail

from chardata.build_name import display_name
from chardata.shared_build_comments_for_tests import SharedBuildCase


class ACommentMailReadsAsItWasWritten(SharedBuildCase):

    def test_the_text_part_holds_quotes_and_ampersands_and_the_html_part_escapes_them(self):
        self.build.name = 'Terre & "Feu"'
        self.build.save()
        self.comment("C'est l'idée <b>& voilà</b>")
        message, = mail.outbox
        self.assertIn('Terre & "Feu"', message.body)
        self.assertIn("C'est l'idée <b>& voilà</b>", message.body)
        html = message.alternatives[0][0]
        self.assertNotIn('<b>& voil', html)
        self.assertIn('&lt;b&gt;&amp; voilà&lt;/b&gt;', html)

    def test_a_build_without_a_typed_name_is_called_as_on_its_page(self):
        self.build.name, self.build.char_name = 'NoName', ''
        self.build.save()
        self.comment('a fine build')
        self.assertNotIn('NoName', mail.outbox[0].body)
        self.assertIn(str(display_name(self.build)), mail.outbox[0].body)
