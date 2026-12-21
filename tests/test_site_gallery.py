"""Site Updates photo gallery and website sync. Run: python -m unittest tests.test_site_gallery -v"""
import io
import os
import unittest

from PIL import Image

from tests.fake_supabase import PASSWORD, load_app

BASE = '/api/progress/gallery'


def jpeg(color=(200, 80, 40), size=(2400, 1200)):
    out = io.BytesIO()
    exif = Image.Exif()
    exif[0x010F] = 'SecretCamera'
    Image.new('RGB', size, color).save(out, 'JPEG', exif=exif)
    return out.getvalue()


class FakeWebsite:
    """Stands in for the website's /api/construction-sync endpoint (idempotent on external_id)."""

    def __init__(self):
        self.photos, self.calls, self.fail_with = {}, [], None

    def __call__(self, method, url, token, **kw):
        self.calls.append((method, url, token, kw))

        class Reply:
            status_code, text = 200, 'ok'

        reply = Reply()
        if self.fail_with:
            reply.status_code, reply.text = self.fail_with, 'boom'
        elif token != 'secret-token':
            reply.status_code = 401
        elif method == 'POST':
            self.photos[kw['data']['external_id']] = {**kw['data'], 'image': kw['files']['image'][1], 'thumb': kw['files']['thumb'][1]}
        else:
            self.photos.pop(kw['params']['external_id'], None)
        return reply


class GalleryWorkflow(unittest.TestCase):
    def setUp(self):
        os.environ.update(SITE_GALLERY_URL='https://site.example', SITE_GALLERY_TOKEN='secret-token')
        self.module, self.db = load_app()
        import site_gallery
        self.site_gallery = site_gallery
        self.web = FakeWebsite()
        self._original = site_gallery.http_send
        site_gallery.http_send = self.web
        self.sync = self.module._site_gallery
        self.sync['state']['background'] = False   # run syncs inline so the test can read the result

    def tearDown(self):
        self.site_gallery.http_send = self._original
        os.environ.pop('SITE_GALLERY_URL', None)
        os.environ.pop('SITE_GALLERY_TOKEN', None)

    def login(self, name):
        client = self.module.app.test_client()
        res = client.post('/login', json={'username': name, 'password': PASSWORD})
        self.assertEqual(res.status_code, 200, res.get_json())
        return client

    def upload(self, client, venture='gate', ref=None, data=None, **extra):
        form = {'photo': (io.BytesIO(data or jpeg()), 'a.jpg'), 'venture_id': venture,
                'category': 'CIVIL WORK', 'note': 'Slab shuttering', **extra}
        if ref:
            form['client_ref'] = ref
        return client.post(BASE + '/photos', data=form)

    def rows(self):
        return self.db.tables.get('site_gallery_photos', [])

    def test_upload_records_ist_metadata_and_keeps_every_photo(self):
        worker = self.login('ravi.worker')
        first = self.upload(worker, ref='a', data=jpeg((10, 10, 10))).get_json()
        second = self.upload(worker, ref='b', data=jpeg((250, 250, 250))).get_json()
        self.assertFalse(first['duplicate'])
        self.assertEqual(len(self.rows()), 2)          # a new upload never replaces an earlier one
        row = next(r for r in self.rows() if r['id'] == first['id'])
        self.assertEqual(row['venture_id'], 'gate')
        self.assertEqual(row['project_name'], 'Gateway')
        self.assertEqual(row['category'], 'CIVIL WORK')
        self.assertEqual(row['uploaded_by'], 'ravi.worker')
        self.assertTrue(row['taken_at'].endswith('+05:30'))        # IST
        self.assertIn(row['day_name'], ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'))
        self.assertRegex(row['photo_time'], r'^\d\d:\d\d (AM|PM)$')
        self.assertFalse(row['is_public'])             # nothing is public until a manager says so
        self.assertEqual(row['sync_status'], 'private')
        stored = self.db.storage.files[row['storage_path']]
        self.assertNotIn(b'SecretCamera', stored)       # EXIF removed
        self.assertLessEqual(Image.open(io.BytesIO(stored)).width, 1600)
        self.assertLessEqual(Image.open(io.BytesIO(self.db.storage.files[row['thumb_path']])).width, 480)
        self.assertNotEqual(first['id'], second['id'])
        self.assertEqual(self.web.calls, [])            # private photos are never sent

    def test_retries_and_same_picture_do_not_duplicate(self):
        worker = self.login('ravi.worker')
        picture = jpeg()
        one = self.upload(worker, ref='r1', data=picture).get_json()
        again = self.upload(worker, ref='r1', data=picture).get_json()         # request resent
        same = self.upload(worker, ref='r2', data=picture).get_json()          # same photo picked twice
        self.assertTrue(again['duplicate'] and same['duplicate'])
        self.assertEqual({one['id'], again['id'], same['id']}, {one['id']})
        self.assertEqual(len(self.rows()), 1)

    def test_upload_checks_project_category_and_file(self):
        worker = self.login('ravi.worker')
        self.assertEqual(self.upload(worker, venture='lake').status_code, 403)     # not assigned to this project
        self.assertEqual(self.upload(worker, category='NOPE').status_code, 400)
        self.assertEqual(self.upload(worker, data=b'not an image').status_code, 400)
        self.assertEqual(self.upload(worker, category=self.site_gallery.GENERAL).status_code, 200)
        self.assertEqual(len(self.rows()), 1)
        anonymous = self.module.app.test_client()
        self.assertEqual(anonymous.post(BASE + '/photos', data={}).status_code, 401)

    def test_only_managers_control_public_visibility(self):
        worker, manager = self.login('ravi.worker'), self.login('nagarjuna')
        photo = self.upload(worker, note='Contractor dispute? no, just slab').get_json()['id']
        self.assertEqual(worker.post(f'{BASE}/photos/{photo}/visibility', json={'public': True}).status_code, 403)
        self.assertEqual(worker.post(BASE + '/photos/bulk', json={'ids': [photo], 'public': True}).status_code, 403)
        self.assertFalse(self.rows()[0]['is_public'])
        self.assertEqual(self.web.photos, {})

        res = manager.post(f'{BASE}/photos/{photo}/visibility', json={'public': True})
        self.assertEqual(res.status_code, 200, res.get_json())
        row = self.rows()[0]
        self.assertEqual((row['is_public'], row['sync_status'], row['public_by']), (True, 'synced', 'nagarjuna'))
        sent = self.web.photos[photo]
        # Only what the public page needs goes out: no uploader, no employee information.
        self.assertEqual(set(sent) - {'image', 'thumb'}, {'external_id', 'venture_key', 'project_name', 'category', 'caption', 'taken_at'})
        self.assertNotIn('ravi', str(sent).lower())
        self.assertEqual(self.web.calls[0][2], 'secret-token')
        self.assertNotIn(b'SecretCamera', sent['image'])

        # Hiding it again withdraws it from the website.
        manager.post(f'{BASE}/photos/{photo}/visibility', json={'public': False})
        self.assertEqual(self.web.photos, {})
        self.assertEqual(self.rows()[0]['sync_status'], 'private')

    def test_manager_can_publish_while_uploading(self):
        manager = self.login('nagarjuna')
        photo = self.upload(manager, publish='1').get_json()['id']
        self.assertIn(photo, self.web.photos)
        self.assertEqual(self.rows()[0]['sync_status'], 'synced')

    def test_failed_sync_can_be_retried_without_duplicates(self):
        worker, manager = self.login('ravi.worker'), self.login('nagarjuna')
        photo = self.upload(worker).get_json()['id']
        self.web.fail_with = 503
        manager.post(f'{BASE}/photos/{photo}/visibility', json={'public': True})
        row = self.rows()[0]
        self.assertEqual((row['sync_status'], row['sync_attempts']), ('failed', 1))
        self.assertIn('503', row['sync_error'])
        self.assertEqual(self.web.photos, {})

        self.assertEqual(worker.post(f'{BASE}/photos/{photo}/retry').status_code, 403)
        self.web.fail_with = None
        self.assertEqual(manager.post(f'{BASE}/retry').get_json()['retrying'], 1)
        self.assertEqual(self.rows()[0]['sync_status'], 'synced')
        self.assertEqual(list(self.web.photos), [photo])
        manager.post(f'{BASE}/retry')                                      # nothing left to send
        self.assertEqual(len(self.web.calls), 2)

    def test_background_retry_picks_up_failed_and_interrupted_syncs(self):
        worker, manager = self.login('ravi.worker'), self.login('nagarjuna')
        photo = self.upload(worker).get_json()['id']
        self.web.fail_with = 500
        manager.post(f'{BASE}/photos/{photo}/visibility', json={'public': True})
        self.web.fail_with = None
        self.assertEqual(self.sync['due_ids'](), [photo])
        self.sync['sync_many'](self.sync['due_ids']())
        self.assertEqual(self.rows()[0]['sync_status'], 'synced')
        # A crash mid-sync leaves 'syncing'; it is picked up again after the timeout.
        self.rows()[0].update(sync_status='syncing', sync_started_at='2000-01-01T00:00:00+05:30')
        self.assertEqual(self.sync['due_ids'](), [photo])

    def test_unconfigured_website_keeps_photo_waiting(self):
        os.environ.pop('SITE_GALLERY_URL')
        worker, manager = self.login('ravi.worker'), self.login('nagarjuna')
        photo = self.upload(worker).get_json()['id']
        manager.post(f'{BASE}/photos/{photo}/visibility', json={'public': True})
        self.assertEqual(self.rows()[0]['sync_status'], 'pending')
        self.assertEqual(self.web.calls, [])
        self.assertFalse(manager.get(BASE + '/bootstrap').get_json()['configured'])

    def test_listing_is_scoped_by_role_project_and_date(self):
        ravi, suresh, manager = self.login('ravi.worker'), self.login('suresh.worker'), self.login('nagarjuna')
        mine = self.upload(ravi, data=jpeg((1, 2, 3))).get_json()['id']
        self.upload(suresh, venture='lake', data=jpeg((9, 9, 9)))
        self.assertEqual([i['id'] for i in ravi.get(BASE + '/photos').get_json()['items']], [mine])
        self.assertEqual(len(manager.get(BASE + '/photos').get_json()['items']), 2)
        only_lake = manager.get(BASE + '/photos', query_string={'venture_id': 'lake'}).get_json()['items']
        self.assertEqual([i['project_name'] for i in only_lake], ['Lake View'])
        self.assertEqual(ravi.get(BASE + '/photos', query_string={'venture_id': 'lake'}).status_code, 403)
        self.assertEqual(manager.get(BASE + '/photos', query_string={'from': '2999-01-01'}).get_json()['items'], [])
        item = ravi.get(BASE + '/photos').get_json()['items'][0]
        self.assertTrue(item['thumb'])
        self.assertEqual(manager.get(BASE + '/bootstrap').get_json()['summary']['review'], 2)
        self.assertEqual(ravi.get(BASE + '/bootstrap').get_json()['summary'], {})

    def test_caption_edit_follows_to_website(self):
        worker, manager = self.login('ravi.worker'), self.login('nagarjuna')
        photo = self.upload(worker).get_json()['id']
        manager.post(f'{BASE}/photos/{photo}/visibility', json={'public': True})
        self.assertEqual(manager.post(f'{BASE}/photos/{photo}/note', json={'note': 'Second floor slab'}).status_code, 200)
        self.assertEqual(self.web.photos[photo]['caption'], 'Second floor slab')
        self.assertEqual(len(self.web.photos), 1)
        self.assertEqual(worker.post(f'{BASE}/photos/{photo}/note', json={'note': 'x'}).status_code, 403)


if __name__ == '__main__':
    unittest.main()
