import copy
"""Worker-to-manager workflow. Run: python -m unittest tests.test_progress -v"""
import io
import unittest

from PIL import Image

from tests.fake_supabase import PASSWORD, load_app

LINTEL = {'venture_id': 'gate', 'block': 'A', 'floor': 1, 'flat': '101', 'item_id': 'item_civil_work_lintel_1'}
LINTEL_ID = 'gate_A_floor1_101_item_civil_work_lintel_1'


def jpeg(size=(2400, 1200)):
    out = io.BytesIO()
    exif = Image.Exif()
    exif[0x010F] = 'SecretCamera'
    Image.new('RGB', size, (200, 80, 40)).save(out, 'JPEG', exif=exif)
    return out.getvalue()


class ProgressWorkflow(unittest.TestCase):
    def setUp(self):
        self.module, self.db = load_app()

    def login(self, name):
        client = self.module.app.test_client()
        res = client.post('/login', json={'username': name, 'password': PASSWORD})
        self.assertEqual(res.status_code, 200, res.get_json())
        return client

    def update(self, client, **extra):
        res = client.post('/api/progress/updates', json={**LINTEL, **extra})
        self.assertEqual(res.status_code, 200, res.get_json())
        return res.get_json()

    def photo(self, client, update_id, ref='p1', data=None):
        return client.post(f'/api/progress/updates/{update_id}/photos',
                           data={'photo': (io.BytesIO(data or jpeg()), 'a.jpg'), 'client_ref': ref})

    def detail(self, client, target=LINTEL):
        res = client.get('/api/progress/cell', query_string=target)
        self.assertEqual(res.status_code, 200, res.get_json())
        return res.get_json()

    def alerts(self, client):
        return client.get('/api/progress/notifications').get_json()

    def test_full_workflow(self):
        worker, manager = self.login('ravi.worker'), self.login('nagarjuna')

        # Worker sends a status, note and two photos.
        update = self.update(worker, status='green', note='Lintel done', has_photos=True, client_ref='r1')
        self.assertEqual(update['previous_color'], 'yellow')
        self.assertEqual(self.photo(worker, update['id'], 'p1').status_code, 200)
        self.assertEqual(self.photo(worker, update['id'], 'p2').status_code, 200)

        # The existing dashboard data reflects it and keeps the old history.
        cell = manager.get('/api/cell/' + LINTEL_ID).get_json()
        self.assertEqual(cell['color'], 'green')
        self.assertEqual([e['changed_by'] for e in cell['timeline']], ['supervisor1', 'ravi.worker'])
        self.assertIn('Old note', cell['remarks'])
        self.assertIn('Completed on', cell['remarks'])

        # Manager sees it, comments on a photo; the worker is notified.
        feed = manager.get('/api/progress/feed').get_json()['items']
        self.assertEqual((feed[0]['author'], len(feed[0]['photos'])), ('ravi.worker', 2))
        photo_id = feed[0]['photos'][0]['id']
        res = manager.post('/api/progress/comments', json={**LINTEL, 'photo_id': photo_id, 'body': 'Fix the edge'})
        self.assertEqual(res.status_code, 200, res.get_json())
        alerts = self.alerts(worker)
        self.assertEqual((alerts['unread'], alerts['items'][0]['kind'], alerts['items'][0]['actor']),
                         (1, 'comment', 'nagarjuna'))
        status = worker.get('/api/progress/status?venture_id=gate&block=A').get_json()['cells'][LINTEL_ID]
        self.assertEqual((status['photos'], status['comments'], status['unread']), (2, 1, 1))

        # Opening the item marks it read; worker replies and uploads a corrected photo.
        self.assertEqual(self.detail(worker)['comments'][0]['body'], 'Fix the edge')
        self.assertEqual(self.alerts(worker)['unread'], 0)
        worker.post('/api/progress/comments', json={**LINTEL, 'body': 'Fixed now'})
        fix = self.update(worker, note='corrected', has_photos=True, client_ref='r2')
        self.assertEqual(self.photo(worker, fix['id'], 'p3').status_code, 200)
        self.assertEqual(sorted(n['kind'] for n in self.alerts(manager)['items']), ['comment', 'photo'])

        # Full history is kept.
        detail = self.detail(manager)
        self.assertEqual(len(detail['updates']), 2)
        self.assertEqual([c['body'] for c in detail['comments']], ['Fix the edge', 'Fixed now'])
        self.assertEqual(len(detail['cell']['timeline']), 2)

    def test_retries_do_not_duplicate(self):
        worker = self.login('ravi.worker')
        first = self.update(worker, status='blue', has_photos=True, client_ref='same')
        second = self.update(worker, status='blue', has_photos=True, client_ref='same')
        self.assertEqual(first['id'], second['id'])
        a = self.photo(worker, first['id'], 'x').get_json()
        b = self.photo(worker, first['id'], 'x').get_json()
        self.assertEqual(a['id'], b['id'])
        self.assertEqual(len(self.db.tables['progress_photos']), 1)

    def test_photos_are_validated_resized_and_private(self):
        worker = self.login('ravi.worker')
        uid = self.update(worker, note='x')['id']
        self.assertEqual(self.photo(worker, uid, 'bad', b'<script>alert(1)</script>').status_code, 400)
        self.assertEqual(self.photo(worker, uid, 'ok').status_code, 200)
        stored = Image.open(io.BytesIO(next(iter(self.db.storage.files.values()))))
        self.assertEqual(max(stored.size), 1600)
        self.assertNotIn(0x010F, stored.getexif())
        self.assertFalse(self.db.storage.buckets[0]['public'])
        for n in range(9):
            self.assertEqual(self.photo(worker, uid, f'n{n}', jpeg((20, 20))).status_code, 200)
        self.assertEqual(self.photo(worker, uid, 'eleventh', jpeg((20, 20))).status_code, 400)

    def test_worker_is_limited_to_assigned_projects_and_pages(self):
        other = self.login('suresh.worker')          # assigned to Lake View only
        self.assertEqual([v['id'] for v in other.get('/api/progress/bootstrap').get_json()['ventures']], ['lake'])
        self.assertEqual(other.get('/api/progress/cell', query_string=LINTEL).status_code, 403)
        self.assertEqual(other.post('/api/progress/updates', json={**LINTEL, 'status': 'red'}).status_code, 403)
        self.assertEqual(other.get('/api/progress/feed?venture_id=gate').status_code, 403)
        self.assertEqual(other.get('/api/progress/overview?venture_id=gate').status_code, 403)
        for path in ('/api/cells', '/api/ventures', '/api/users', '/api/materials', '/api/cell/' + LINTEL_ID):
            self.assertEqual(other.get(path).status_code, 403, path)
        self.assertEqual(other.post('/api/cell/' + LINTEL_ID, json={'color': 'red'}).status_code, 403)
        self.assertEqual(other.get('/').headers['Location'], '/site')

        # A worker with no assignment sees nothing at all.
        self.db.tables['user_ventures'].clear()
        self.assertEqual(other.get('/api/progress/bootstrap').get_json()['ventures'], [])

    def test_other_organisation_and_signed_out(self):
        outsider = self.login('outsider')
        self.assertEqual(outsider.get('/api/progress/cell', query_string=LINTEL).status_code, 403)
        anonymous = self.module.app.test_client()
        self.assertEqual(anonymous.get('/api/progress/feed').status_code, 401)
        self.assertEqual(anonymous.get('/site').status_code, 302)

    def test_bad_targets_rejected(self):
        worker = self.login('ravi.worker')
        for change in ({'flat': '999'}, {'floor': 9}, {'block': 'Z'}, {'item_id': 'nope'}):
            res = worker.post('/api/progress/updates', json={**LINTEL, **change, 'status': 'green'})
            self.assertEqual(res.status_code, 400, change)
        self.assertEqual(len(self.db.tables['cell_data']), 1)

    def test_add_work_description_keeps_existing_ids(self):
        worker, supervisor = self.login('ravi.worker'), self.login('supervisor1')

        def civil():
            boot = worker.get('/api/progress/bootstrap').get_json()
            return next(c for c in boot['ventures'][0]['categories'] if c['name'] == 'CIVIL WORK')['items']

        before = civil()
        res = supervisor.post('/api/progress/work-items', json={'venture_id': 'gate', 'category': 'CIVIL WORK', 'label': ' Waterproofing '})
        self.assertEqual(res.status_code, 200, res.get_json())
        after = civil()
        self.assertEqual(after[:len(before)], before)
        self.assertEqual(after[-1]['label'], 'Waterproofing')

    def test_filters_overview_materials(self):
        worker, manager = self.login('ravi.worker'), self.login('kawshal')
        self.update(worker, status='blue')
        for params, count in (({'status': 'blue'}, 1), ({'status': 'green'}, 0), ({'floor': 1, 'flat': '101'}, 1),
                              ({'floor': 2}, 0), ({'category': 'CIVIL WORK'}, 1), ({'from': '2000-01-01'}, 1),
                              ({'to': '2000-01-01'}, 0)):
            items = manager.get('/api/progress/feed', query_string=params).get_json()['items']
            self.assertEqual(len(items), count, params)
        self.assertEqual(manager.get('/api/progress/overview?venture_id=gate').get_json()['totals']['blue'], 1)
        res = worker.post('/api/progress/usage', json={**LINTEL, 'material_id': 'mat1', 'qty_used': 3})
        self.assertEqual(res.status_code, 200, res.get_json())
        self.assertEqual(self.detail(worker)['usage'][0]['material_name'], 'Cement')

    def test_comment_on_untouched_item_reaches_project_workers(self):
        manager, worker, other = self.login('nagarjuna'), self.login('ravi.worker'), self.login('suresh.worker')
        target = {**LINTEL, 'flat': '102'}
        manager.post('/api/progress/comments', json={**target, 'body': 'Please start'})
        self.assertEqual(self.alerts(worker)['unread'], 1)
        self.assertEqual(self.alerts(other)['unread'], 0)

    def test_admin_can_create_and_assign_worker(self):
        boss = self.login('boss')
        res = boss.post('/api/users/create', json={'email': 'new.worker', 'password': 'abcdef1', 'role': 'worker'})
        self.assertEqual(res.status_code, 200, res.get_json())
        uid = res.get_json()['id']
        self.assertEqual(boss.post(f'/api/users/{uid}', json={'role': 'worker', 'full_name': 'N'}).status_code, 200)
        self.assertEqual(boss.post(f'/api/users/{uid}/ventures', json={'venture_ids': ['gate']}).status_code, 200)

    def test_existing_roles_unaffected(self):
        supervisor = self.login('supervisor1')
        for path in ('/api/cells', '/api/ventures', '/'):
            self.assertEqual(supervisor.get(path).status_code, 200, path)
        self.assertEqual(len(supervisor.get('/api/progress/bootstrap').get_json()['ventures']), 2)


ROW = {k: LINTEL[k] for k in ('venture_id', 'block', 'floor', 'item_id')}


class CommentsColumn(unittest.TestCase):
    setUp = ProgressWorkflow.setUp
    login = ProgressWorkflow.login
    alerts = ProgressWorkflow.alerts

    def add(self, client, flat, text):
        return client.post('/api/progress/comments', json={**ROW, 'flat': flat, 'body': text})

    def thread(self, client):
        res = client.get('/api/progress/thread', query_string=ROW)
        self.assertEqual(res.status_code, 200, res.get_json())
        return res.get_json()

    def column(self, client):
        res = client.get('/api/progress/row-comments?venture_id=gate&block=A&floor=1')
        return res.get_json()['items'].get(ROW['item_id'], {'comments': [], 'unread': []})

    def test_flat_and_all_flat_comments(self):
        manager, worker = self.login('nagarjuna'), self.login('ravi.worker')
        first = self.add(manager, '101', 'Check 101').get_json()
        self.assertEqual((first['author_name'], first['flat']), ('Nagarjuna', '101'))
        self.assertEqual(self.add(manager, '*', 'Cure all flats').status_code, 200)
        column = self.column(worker)
        self.assertEqual([c['flat'] for c in column['comments']], ['101', '*'])
        self.assertEqual(len(column['unread']), 2)
        self.assertFalse(any(c['can_edit'] for c in column['comments']))
        # Every flat's panel shows the all-flats comment, only 101 shows its own.
        for flat, bodies in (('101', ['Check 101', 'Cure all flats']), ('102', ['Cure all flats'])):
            res = worker.get('/api/progress/cell', query_string={**LINTEL, 'flat': flat}).get_json()
            self.assertEqual([c['body'] for c in res['comments']], bodies)
        self.thread(worker)
        self.assertEqual(self.alerts(worker)['unread'], 0)

    def test_only_the_author_manager_can_edit_or_delete(self):
        manager, other, worker = self.login('nagarjuna'), self.login('kawshal'), self.login('ravi.worker')
        cid = self.add(manager, '*', 'Original').get_json()['id']
        url = f'/api/progress/comments/{cid}'
        for client in (other, worker, self.login('supervisor1'), self.login('outsider')):
            self.assertEqual(client.put(url, json={'body': 'x'}).status_code, 403)
            self.assertEqual(client.delete(url).status_code, 403)
        self.assertEqual(manager.put(url, json={'body': '  '}).status_code, 400)
        self.assertEqual(manager.put(url, json={'body': 'Edited'}).status_code, 200)
        seen = self.column(worker)['comments'][0]
        self.assertEqual((seen['body'], bool(seen['edited_at'])), ('Edited', True))
        self.assertEqual(self.alerts(worker)['items'][0]['snippet'], 'Edited')
        self.assertEqual(manager.delete(url).status_code, 200)
        self.assertEqual(self.column(worker)['comments'], [])
        self.assertEqual(self.alerts(worker)['unread'], 0)
        self.assertEqual(manager.put(url, json={'body': 'x'}).status_code, 404)
        self.assertEqual(len(self.db.tables['progress_comments']), 1)  # kept for audit

    def test_existing_remarks_are_preserved(self):
        manager = self.login('kawshal')
        before = copy.deepcopy(self.db.tables['cell_data'])
        self.add(manager, '101', 'New comment')
        self.assertEqual(self.thread(manager)['remarks'], [{'flat': '101', 'text': 'Old note', 'photos': []}])
        self.assertEqual(self.db.tables['cell_data'], before)

    def test_project_access_still_enforced(self):
        other = self.login('suresh.worker')
        self.assertEqual(other.get('/api/progress/thread', query_string=ROW).status_code, 403)
        self.assertEqual(other.get('/api/progress/row-comments?venture_id=gate&block=A&floor=1').status_code, 403)
        self.assertEqual(self.add(other, '*', 'x').status_code, 403)


class BeforeMigrations(unittest.TestCase):
    setUp = ProgressWorkflow.setUp
    login = ProgressWorkflow.login

    def test_old_screens_stay_until_tables_exist(self):
        real = self.db.table

        def missing(name):
            if name.startswith('progress_'):
                raise RuntimeError('relation does not exist')
            return real(name)

        self.db.table = missing
        self.addCleanup(setattr, self.db, 'table', real)
        manager = self.login('nagarjuna')
        self.assertEqual(manager.get('/api/progress/ready').get_json(), {'ready': False})
        self.assertEqual(manager.get('/site').status_code, 503)
        self.assertEqual(manager.get('/').status_code, 200)


class Commenting(unittest.TestCase):
    setUp = ProgressWorkflow.setUp
    login = ProgressWorkflow.login
    alerts = ProgressWorkflow.alerts
    add = CommentsColumn.add
    thread = CommentsColumn.thread
    column = CommentsColumn.column

    def reply(self, client, comment_id, text):
        return client.post(f'/api/progress/comments/{comment_id}/replies', json={'body': text})

    def test_every_project_user_can_add_edit_and_delete_their_own(self):
        for name in ('ravi.worker', 'supervisor1', 'nagarjuna', 'boss'):
            client = self.login(name)
            res = self.add(client, '*', f'from {name}')
            self.assertEqual(res.status_code, 200, res.get_json())
            self.assertTrue(res.get_json()['can_edit'])
            url = f"/api/progress/comments/{res.get_json()['id']}"
            self.assertEqual(client.put(url, json={'body': f'edited by {name}'}).status_code, 200)
        worker = self.login('ravi.worker')
        column = self.column(worker)['comments']
        self.assertEqual(len(column), 4)   # added side by side, nothing overwritten
        self.assertEqual([c['can_edit'] for c in column], [True, False, False, False])
        self.assertEqual(worker.delete(f"/api/progress/comments/{column[1]['id']}").status_code, 403)
        self.assertEqual(worker.delete(f"/api/progress/comments/{column[0]['id']}").status_code, 200)
        self.assertEqual(len(self.column(worker)['comments']), 3)

    def test_replies_thread_and_notify_both_ways(self):
        manager, worker = self.login('nagarjuna'), self.login('ravi.worker')
        top = self.add(worker, '102', 'Cement is short').get_json()
        self.assertEqual(self.alerts(manager)['items'][0]['kind'], 'comment')
        first = self.reply(manager, top['id'], 'Sending 10 bags').get_json()
        self.assertEqual((first['parent_id'], first['flat']), (top['id'], '102'))
        self.assertEqual(self.alerts(worker)['items'][0]['kind'], 'reply')
        second = self.reply(worker, first['id'], 'Received').get_json()
        self.assertEqual(second['parent_id'], top['id'])
        self.assertEqual(len(self.column(manager)['comments']), 3)
        self.assertEqual(self.reply(manager, top['id'], ' ').status_code, 400)

    def test_deleted_comment_with_replies_leaves_a_placeholder(self):
        manager, worker = self.login('kawshal'), self.login('ravi.worker')
        top = self.add(manager, '*', 'Secret text').get_json()
        self.reply(worker, top['id'], 'Noted')
        self.assertEqual(manager.delete(f"/api/progress/comments/{top['id']}").status_code, 200)
        shown = self.thread(worker)['comments']
        self.assertEqual(sorted(c['deleted'] for c in shown), [False, True])
        self.assertNotIn('Secret text', str(shown))
        self.assertEqual(self.reply(worker, top['id'], 'late').status_code, 404)

    def test_replies_respect_project_access(self):
        top = self.add(self.login('nagarjuna'), '101', 'Only Gateway').get_json()
        for name in ('suresh.worker', 'outsider'):
            self.assertEqual(self.reply(self.login(name), top['id'], 'x').status_code, 403)


if __name__ == '__main__':
    unittest.main()
