import pickle

from django.db import connection
from django.test import TestCase

from chardata import tests_a_search_stopped_on_time_can_go_on as searches
from chardata.models import SolutionMemory
from chardata.solution_memory import DatabaseSolutionMemory, memory_hash


class ConcurrentAnswersTests(TestCase):
    result = searches.TheMemoryKeepsTheBetterSetTests.result

    def setUp(self):
        self.memory = DatabaseSolutionMemory()
        self.asked = searches._Keyed()
        self.assertIsNone(self.memory.get(self.asked))
        self.inserted = False

    def other_lane(self, execute, sql, params, many, context):
        result = execute(sql, params, many, context)
        if not self.inserted and sql.startswith('SELECT') and SolutionMemory._meta.db_table in sql:
            self.inserted = True
            SolutionMemory.objects.create(input_hash=memory_hash(self.asked.cache_key()),
                                          input=pickle.dumps(self.asked),
                                          stored=pickle.dumps(self.result(False, 10)))
        return result

    def test_put_leaves_the_row_inserted_after_the_miss(self):
        with connection.execute_wrapper(self.other_lane):
            self.memory.put(self.asked, self.result(False, 8))
        self.assertTrue(self.inserted)
        self.assertEqual(1, SolutionMemory.objects.count())
        self.assertEqual(10, self.memory.get(self.asked)[2].search['objective'])

    def test_a_continued_search_compares_its_proof_with_the_other_insert(self):
        with connection.execute_wrapper(self.other_lane):
            self.memory.keep_better(self.asked, self.result(True), True)
        self.assertTrue(self.inserted)
        self.assertEqual(1, SolutionMemory.objects.count())
        self.assertTrue(self.memory.get(self.asked)[2].proven)
