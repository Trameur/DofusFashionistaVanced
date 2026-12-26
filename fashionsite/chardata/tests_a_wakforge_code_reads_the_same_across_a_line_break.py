from django.test import TestCase

from chardata import wakfu_forge_code as forge
from chardata import wakfu_text_build
from chardata.tests_a_wakforge_code_carries_a_wakfu_build_both_ways import INVENTED


class AWrappedWakForgeCodeTests(TestCase):

    def test_a_complete_first_line_of_code_characters_does_not_hide_the_rest(self):
        code = forge.write(INVENTED)
        wrapped = code[:30] + '\n' + code[30:]
        self.assertEqual(wakfu_text_build.read(code), wakfu_text_build.read(wrapped))
        with self.assertRaises(forge.CodeError):
            wakfu_text_build.read(code[:30])
