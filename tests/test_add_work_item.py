"""Adding a work item from the tracker. Run: python -m unittest tests.test_add_work_item -v"""
import copy
import unittest

from tests.fake_supabase import PASSWORD, load_app

CIVIL = 'CIVIL WORK'


class AddWorkItem(unittest.TestCase):
    def setUp(self):
        self.module, self.db = load_app()
        self.venture('lake')['work_categories'] = {CIVIL: [{'id': 'lake_own', 'label': 'Lake only'}]}
        self.venture('gate')['work_categories'] = {CIVIL: [{'id': 'gate_own', 'label': 'Gate only'}],
                                                   'PAINTING': [{'id': 'gate_paint', 'label': 'Primer'}]}

    def venture(self, vid):
        return next(r['data'] for r in self.db.tables['ventures'] if r['id'] == vid)

    def labels(self, vid, category=CIVIL):
        return [i['label'] for i in self.venture(vid)['work_categories'].get(category, [])]

    def add(self, user, label, category=CIVIL, **extra):
        client = self.module.app.test_client()
        client.post('/login', json={'username': user, 'password': PASSWORD})
        return client.post('/api/progress/work-items',
                           json={'venture_id': 'gate', 'category': category, 'label': label, **extra})

    def test_supervisor_can_add_and_it_is_logged(self):
        res = self.add('supervisor1', 'Kerbing')
        self.assertEqual(res.status_code, 200, res.get_json())
        self.assertEqual(self.labels('gate'), ['Gate only', 'Kerbing'])
        self.assertEqual(self.labels('lake'), ['Lake only'])
        log = next(r for r in self.db.tables['settings'] if r['key'] == 'editlog_gate')
        self.assertEqual(log['value']['entries'][-1]['changed_by'], 'supervisor1')

    def test_all_projects_appends_without_replacing_their_lists(self):
        other_org = copy.deepcopy(self.venture('other'))
        res = self.add('boss', 'Kerbing', apply_all=True)
        self.assertEqual(res.get_json()['added'], 2, res.get_json())
        self.assertEqual(self.labels('gate'), ['Gate only', 'Kerbing'])
        self.assertEqual(self.labels('lake'), ['Lake only', 'Kerbing'])
        self.assertEqual(self.labels('lake', 'PAINTING'), [])
        self.assertEqual(self.venture('other'), other_org)

    def test_all_projects_creates_a_missing_category_and_skips_duplicates(self):
        self.add('boss', 'Varnish', category='PAINTING', apply_all=True)
        res = self.add('boss', 'varnish', category='PAINTING', apply_all=True)
        self.assertEqual(res.get_json()['added'], 0)
        self.assertEqual(self.labels('lake', 'PAINTING'), ['Varnish'])
        self.assertEqual(self.labels('lake'), ['Lake only'])

    def test_only_admins_can_add_to_all_projects(self):
        for user in ('nagarjuna', 'supervisor1'):
            self.assertEqual(self.add(user, 'Kerbing', apply_all=True).status_code, 403)
        self.assertEqual(self.labels('gate'), ['Gate only'])
        self.assertEqual(self.labels('lake'), ['Lake only'])

    def rename(self, user, item_id, label):
        client = self.module.app.test_client()
        client.post('/login', json={'username': user, 'password': PASSWORD})
        return client.post(f'/api/progress/work-items/{item_id}', json={'venture_id': 'gate', 'label': label})

    def test_supervisor_can_rename_and_the_id_stays(self):
        self.venture('gate')['flat_view_items'] = [{'id': 'f1', 'label': 'Gate only'}]
        res = self.rename('supervisor1', 'gate_own', 'Gate edge')
        self.assertEqual(res.status_code, 200, res.get_json())
        self.assertEqual(self.venture('gate')['work_categories'][CIVIL], [{'id': 'gate_own', 'label': 'Gate edge'}])
        self.assertEqual(self.venture('gate')['flat_view_items'], [{'id': 'f1', 'label': 'Gate edge'}])
        self.assertEqual(self.labels('lake'), ['Lake only'])
        entry = next(r for r in self.db.tables['settings'] if r['key'] == 'editlog_gate')['value']['entries'][-1]
        self.assertEqual((entry['action'], entry['old_value'], entry['new_value']), ('rename', 'Gate only', 'Gate edge'))

    def test_rename_refuses_duplicates_blanks_unknown_items_and_workers(self):
        self.add('boss', 'Kerbing')
        self.assertEqual(self.rename('supervisor1', 'gate_own', 'kerbing').status_code, 409)
        self.assertEqual(self.rename('supervisor1', 'gate_own', '  ').status_code, 400)
        self.assertEqual(self.rename('supervisor1', 'lake_own', 'x').status_code, 404)
        self.assertEqual(self.rename('ravi.worker', 'gate_own', 'x').status_code, 403)
        self.assertEqual(self.labels('gate'), ['Gate only', 'Kerbing'])


if __name__ == '__main__':
    unittest.main()
