"""Posting a comment. Run: python -m unittest tests.test_comment_posting -v"""
import unittest
from unittest import mock

from tests.fake_supabase import PASSWORD, Query, load_app

THREAD = {'venture_id': 'gate', 'block': 'A', 'floor': 1, 'item_id': 'item_civil_work_lintel_1'}


class CommentPosting(unittest.TestCase):
    def setUp(self):
        self.module, self.db = load_app()
        self.client = self.module.app.test_client()
        self.client.post('/login', json={'username': 'supervisor1', 'password': PASSWORD})

    def post(self):
        return self.client.post('/api/progress/comments', json={**THREAD, 'flat': '*', 'body': 'Check the edge'})

    def shown(self):
        return self.client.get('/api/progress/thread', query_string=THREAD).get_json()['comments']

    def refusing(self, table):
        real = Query.execute

        def execute(query):
            if query.action == 'insert' and query.rows is self.db.tables.setdefault(table, []):
                raise Exception(f'new row violates row-level security policy for table "{table}"')
            return real(query)
        return mock.patch.object(Query, 'execute', execute)

    def test_comment_is_saved_with_author_and_time(self):
        self.assertEqual(self.post().status_code, 200)
        comment = self.shown()[0]
        self.assertEqual((comment['body'], comment['author_name']), ('Check the edge', 'Prasad'))
        self.assertTrue(comment['created_at'])

    def test_wrong_database_key_is_explained(self):
        with self.refusing('progress_comments'):
            res = self.post()
        self.assertEqual(res.status_code, 500)
        self.assertIn('SUPABASE_SERVICE_KEY', res.get_json()['error'])

    def test_failed_alert_does_not_fail_a_saved_comment(self):
        with self.refusing('progress_notifications'):
            self.assertEqual(self.post().status_code, 200)
        self.assertEqual(len(self.shown()), 1)


if __name__ == '__main__':
    unittest.main()
