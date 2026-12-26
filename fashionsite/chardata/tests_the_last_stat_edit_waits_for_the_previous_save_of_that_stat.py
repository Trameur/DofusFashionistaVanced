from django.test import TestCase

from chardata import tests_a_newer_edit_is_never_sent_back_to_the_value_it_replaced as saves


class OrderedStatTests(TestCase):

    _run = saves.LastValueTests._run

    def test_only_the_same_item_and_stat_wait_and_the_last_edit_wins(self):
        self.assertEqual([[50, 8, 9, 60], True], self._run("""
            type(50);
            type(55);
            type(60);
            saveOverride({item_id: 1, stat_id: 3, value: 8});
            saveOverride({item_id: 2, stat_id: 2, value: 9});
            answer(0, true);
            answer(3, true);
        """))

    def test_a_clear_after_a_failed_save_can_itself_be_retried(self):
        self.assertEqual([[50, '', ''], True], self._run("""
            type(50); type(60); type('');
            answer(0, false); answer(1, false);
            click(); answer(2, true);
        """))

    def test_leaving_the_page_sends_the_edit_that_still_waits(self):
        self.assertEqual([[50, '60'], True], self._run("""
            type(50); type(60);
            leave(); leave();
            requests = requests.concat(left.map(function(value) { return {value: value, yes: [], no: []}; }));
        """))
