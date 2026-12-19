"""Flat-by-flat checklist. Run: python -m unittest tests.test_flat_checklist -v"""
import copy
import unittest

from tests.fake_supabase import PASSWORD, load_app

FLOOR = {'venture_id': 'gate', 'block': 'A', 'floor': 1}
LINTEL = 'item_civil_work_lintel_1'
LINTEL_ID = 'gate_A_floor1_101_item_civil_work_lintel_1'   # seeded: in progress, with an old remark


class FlatChecklist(unittest.TestCase):
    def setUp(self):
        self.module, self.db = load_app()

    def login(self, name):
        client = self.module.app.test_client()
        res = client.post('/login', json={'username': name, 'password': PASSWORD})
        self.assertEqual(res.status_code, 200, res.get_json())
        return client

    def floor(self, client, **extra):
        res = client.get('/api/flat-checklist', query_string={**FLOOR, **extra})
        self.assertEqual(res.status_code, 200, res.get_json())
        return res.get_json()

    def flat(self, client, number='101'):
        return {i['id']: i for f in self.floor(client)['flats'] if f['flat'] == number for i in f['items']}

    def tick(self, client, item_id, done=True, flat='101'):
        return client.post('/api/flat-checklist/tick', json={**FLOOR, 'flat': flat, 'item_id': item_id, 'done': done})

    def add(self, client, label, flat='101', category='OTHER WORK'):
        return client.post('/api/flat-checklist/items',
                           json={**FLOOR, 'flat': flat, 'label': label, 'category': category})

    def cell(self, cell_id=LINTEL_ID):
        return next(r['data'] for r in self.db.tables['cell_data'] if r['id'] == cell_id)

    def venture(self):
        return next(r['data'] for r in self.db.tables['ventures'] if r['id'] == 'gate')

    def test_standard_list_covers_every_flat_without_duplicates(self):
        boss = self.login('supervisor1')
        result = self.floor(boss)
        self.assertEqual([f['flat'] for f in result['flats']], ['101', '102', '103', '104', '105', '106'])
        labels = [(i['category'], i['label']) for i in result['flats'][0]['items']]
        self.assertEqual(len(labels), len(set(labels)))
        names = result['categories']
        self.assertNotIn('CORRIDORS', names)
        self.assertNotIn('PLUMBING', names)   # already covered by the combined category
        self.assertEqual(names.count('DOORS AND WINDOWS'), 1)
        self.floor(boss)
        self.assertEqual(list(self.venture()['work_categories']).count('DOORS AND WINDOWS'), 1)

    def test_tick_updates_the_tracker_record_and_keeps_history(self):
        self.cell()['remarkImages'] = [{'dataUrl': 'x'}]
        supervisor = self.login('supervisor1')
        res = self.tick(supervisor, LINTEL)
        self.assertEqual(res.status_code, 200, res.get_json())
        cell = supervisor.get('/api/cell/' + LINTEL_ID).get_json()   # what the Work View reads
        self.assertEqual(cell['color'], 'green')
        self.assertIn('Old note', cell['remarks'])
        self.assertEqual(len(cell['remarkImages']), 1)
        self.assertEqual([e['color'] for e in cell['timeline']], ['yellow', 'green'])
        item = self.flat(supervisor)[LINTEL]
        self.assertEqual(item['completed_by'], 'supervisor1')
        self.assertTrue(item['completed_at'])
        # ticking again changes nothing
        first = copy.deepcopy(self.cell())
        self.tick(self.login('nagarjuna'), LINTEL)
        self.assertEqual(self.cell(), first)
        # unticking restores the earlier status
        self.tick(supervisor, LINTEL, done=False)
        self.assertEqual((self.cell()['color'], len(self.cell()['timeline'])), ('yellow', 3))
        self.assertEqual(len(self.db.tables['progress_updates']), 2)

    def test_flats_are_independent(self):
        supervisor = self.login('supervisor1')
        self.tick(supervisor, LINTEL, flat='102')
        self.assertEqual(self.flat(supervisor, '102')[LINTEL]['status'], 'green')
        self.assertEqual(self.flat(supervisor, '101')[LINTEL]['status'], 'yellow')
        self.assertEqual(self.flat(supervisor, '103')[LINTEL]['status'], 'red')

    def test_custom_item_belongs_to_one_flat(self):
        supervisor = self.login('supervisor1')
        before = len(self.flat(supervisor))
        res = self.add(supervisor, '  Balcony   grill ')
        self.assertEqual(res.status_code, 200, res.get_json())
        item_id = res.get_json()['item']['id']
        self.assertEqual(len(self.flat(supervisor)), before + 1)
        self.assertEqual(len(self.flat(supervisor, '102')), before)
        self.assertEqual(self.add(supervisor, 'balcony grill').status_code, 409)
        self.assertEqual(self.tick(supervisor, item_id, flat='102').status_code, 404)
        self.assertEqual(self.tick(supervisor, item_id).status_code, 200)
        self.assertEqual(self.flat(supervisor)[item_id]['completed_by'], 'supervisor1')
        # never leaks into the grid or reports, which filter cells by project
        grid = supervisor.get('/api/cells?venture_id=gate').get_json()
        self.assertNotIn(item_id, grid)

    def test_other_work_can_be_named(self):
        supervisor = self.login('supervisor1')

        def named(label, name):
            res = supervisor.post('/api/flat-checklist/items', json={
                **FLOOR, 'flat': '101', 'label': label, 'category': 'OTHER WORK', 'other_name': name})
            return res.get_json()['item']['category']

        self.assertEqual(named('Wardrobe', ' Carpentry '), 'Carpentry')
        self.assertEqual(named('Loft', 'carpentry'), 'Carpentry')
        self.assertEqual(named('Sill', 'civil work'), 'CIVIL WORK')
        self.assertEqual(named('Misc', ''), 'OTHER WORK')

    def test_access_and_validation(self):
        self.assertEqual(self.module.app.test_client().get('/api/flat-checklist').status_code, 401)
        worker = self.login('ravi.worker')
        self.assertEqual(self.tick(worker, LINTEL).status_code, 403)
        outsider = self.login('outsider')
        self.assertEqual(outsider.get('/api/flat-checklist', query_string=FLOOR).status_code, 403)
        supervisor = self.login('supervisor1')
        self.assertEqual(self.tick(supervisor, LINTEL, flat='999').status_code, 400)
        self.assertEqual(self.tick(supervisor, 'nope').status_code, 404)
        self.assertEqual(self.tick(supervisor, 'corridor_0').status_code, 404)
        self.assertEqual(self.add(supervisor, '   ').status_code, 400)


if __name__ == '__main__':
    unittest.main()
