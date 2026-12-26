import re
from pathlib import Path

from django.template import Context, Template
from django.test import TestCase
from django.utils.translation import override


class BuildCommentAndTagFieldsHaveAccessibleNamesTests(TestCase):

    def test_build_fields_use_the_existing_names(self):
        templates = Path(__file__).parent / 'templates' / 'chardata'
        fields = (
            ('solution.html', r'<textarea id="comment_content"[^>]*>', 'Comments'),
            ('solution.html', r'<input [^>]*id="char_tag_input"[^>]*>', '+ Add tag'),
            ('wakfu/build_comments.html', r'<textarea name="content"[^>]*>', 'Comments'),
            ('wakfu/build_tags.html', r'<input [^>]*name="tag"[^>]*>', '+ Add tag'),
        )
        with override('en'):
            for path, pattern, label in fields:
                with self.subTest(path=path, label=label):
                    source = (templates / path).read_text(encoding='utf-8')
                    field = re.search(pattern, source).group()
                    html = Template('{% load i18n %}' + field).render(Context())
                    self.assertIn(f'aria-label="{label}"', html)
