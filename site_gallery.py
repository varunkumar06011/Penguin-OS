"""Site Updates photo gallery and the one-way sync to the V Grand Infra website.

Registered from app.py. Supervisors add dated photos for a project; managers
decide which ones are public; approved photos are pushed to the website API.

Nothing here touches the work-item tables (progress_*), cell_data or any
financial data. Photos live in the existing private `progress-photos` bucket
under gallery/, so the website never reads our storage: it receives its own
compressed copy over an authenticated API call.

Environment (server-side only):
    SITE_GALLERY_URL    base URL of the website, e.g. https://www.example.com
    SITE_GALLERY_TOKEN  shared secret; must equal CONSTRUCTION_SYNC_TOKEN on the website
"""
import hashlib
import io
import os
import threading
import time
import uuid
from datetime import datetime, timedelta

from flask import jsonify, request, session

from progress import BUCKET, MANAGER_ROLES, ROLES, BadRequest

MAX_NOTE = 500
MAX_UPLOAD_BYTES = 15 * 1024 * 1024
PAGE = 30
MAX_AUTO_ATTEMPTS = 8            # the background retry gives up here; a manager can still press Retry
STALE_SYNC_SECONDS = 600         # a 'syncing' row older than this was interrupted
RETRY_EVERY_SECONDS = 300
HTTP_TIMEOUT = 25
GENERAL = 'Overall Site Progress'
FULL_SIZE, THUMB_SIZE = 1600, 480


def sync_settings():
    url = (os.environ.get('SITE_GALLERY_URL') or '').strip().rstrip('/')
    token = (os.environ.get('SITE_GALLERY_TOKEN') or '').strip()
    return (url, token) if url and token else (None, None)


def http_send(method, url, token, **kwargs):
    """The only place that talks to the website. Tests replace this function."""
    import requests
    return requests.request(method, url, headers={'Authorization': f'Bearer {token}'}, timeout=HTTP_TIMEOUT, **kwargs)


def register(app, core, run_in_background=True):
    """`core` is app.py's globals(); read lazily so the live client is used."""
    table = 'site_gallery_photos'
    state = {'background': run_in_background}

    def db():
        client = core['supabase']
        if not client:
            raise BadRequest('Database is not connected', 503)
        return client

    def me():
        return session['user']

    def is_manager():
        return me().get('role') in MANAGER_ROLES

    def now():
        return core['now_ist']()

    # ---------------- projects ----------------

    def venture_rows():
        org_id = me().get('org_id')
        res = db().table('ventures').select('*').or_(f'org_id.eq.{org_id},org_id.is.null').execute()
        allowed = core['_allowed_ventures'](me())
        return [r for r in (res.data or []) if r['id'] in allowed and r['id'] not in ('__all__', 'WAREHOUSE')]

    def venture_data(row):
        data = row.get('data') or {}
        return data if isinstance(data, dict) else {}

    def venture_name(row):
        return venture_data(row).get('name') or row.get('name') or row['id']

    def get_venture(venture_id):
        for row in venture_rows():
            if row['id'] == venture_id:
                return row
        raise BadRequest('You do not have access to this project', 403)

    def category_names(row):
        data = venture_data(row)
        raw = data.get('work_categories') or core['DEFAULT_WORK_CATEGORIES']
        clean = {k: (v if isinstance(v, list) else []) for k, v in raw.items()}
        return [GENERAL] + list(core['_ensure_work_categories'](clean))

    # ---------------- images ----------------

    def encode(raw):
        """Bounded JPEG for the website plus a small thumbnail. Rejects non-images; drops EXIF and GPS."""
        if core['Image'] is None:
            raise BadRequest('Image support is not installed on the server', 500)
        from PIL import Image, ImageOps
        try:
            img = Image.open(io.BytesIO(raw))
            if img.format not in ('JPEG', 'PNG', 'WEBP', 'MPO'):
                raise ValueError(img.format)
            img = ImageOps.exif_transpose(img).convert('RGB')
        except Exception:
            raise BadRequest('That file is not a JPG, PNG or WEBP photo')

        def jpeg(size, quality):
            copy = img.copy()
            copy.thumbnail((size, size))
            out = io.BytesIO()
            copy.save(out, format='JPEG', quality=quality, optimize=True, progressive=True)
            return out.getvalue()

        return jpeg(FULL_SIZE, 75), jpeg(THUMB_SIZE, 70)

    def ensure_bucket():
        storage = db().storage
        names = {b.get('name') if isinstance(b, dict) else getattr(b, 'name', None) for b in storage.list_buckets()}
        if BUCKET not in names:
            storage.create_bucket(BUCKET, BUCKET, {'public': False})

    def signed(paths):
        urls, store = {}, db().storage.from_(BUCKET)
        for path in paths:
            try:
                res = store.create_signed_url(path, 3600)
                urls[path] = res.get('signedURL') or res.get('signedUrl')
            except Exception as e:
                core['logger'].warning(f'Signed URL failed for {path}: {e}')
        return urls

    # ---------------- sync to the website ----------------

    def short(error):
        return str(error).replace('\n', ' ')[:300]

    def finish(photo_id, **fields):
        db().table(table).update(fields).eq('id', photo_id).execute()

    def claim(photo_id):
        """Take the photo for syncing. Returns its row, or None when another worker already has it."""
        res = db().table(table).update({'sync_status': 'syncing', 'sync_started_at': now().isoformat()}) \
            .eq('id', photo_id).in_('sync_status', ['pending', 'failed']).execute()
        return res.data[0] if res.data else None

    def sync_one(photo_id):
        """Send (or withdraw) one photo. Safe to repeat: the website keys everything on the photo id."""
        url, token = sync_settings()
        row = claim(photo_id)
        if not row:
            return
        if not url:
            return finish(photo_id, sync_status='pending', sync_error='Website sync is not configured on the server yet')
        attempts = (row.get('sync_attempts') or 0) + 1
        try:
            if row['is_public']:
                store = db().storage.from_(BUCKET)
                res = http_send('POST', url + '/api/construction-sync', token,
                                data={'external_id': row['id'], 'venture_key': row['venture_id'],
                                      'project_name': row['project_name'], 'category': row['category'],
                                      'caption': row['note'] or '', 'taken_at': row['taken_at']},
                                files={'image': ('photo.jpg', store.download(row['storage_path']), 'image/jpeg'),
                                       'thumb': ('thumb.jpg', store.download(row['thumb_path']), 'image/jpeg')})
            else:
                res = http_send('DELETE', url + '/api/construction-sync', token, params={'external_id': row['id']})
            if res.status_code // 100 != 2:
                raise RuntimeError(f'Website answered {res.status_code}: {short(res.text)}')
        except Exception as e:
            core['logger'].warning(f'Gallery sync failed for {photo_id}: {short(e)}')
            return finish(photo_id, sync_status='failed', sync_attempts=attempts, sync_error=short(e))
        latest = db().table(table).select('*').eq('id', photo_id).execute().data
        if latest and bool(latest[0]['is_public']) != bool(row['is_public']):
            # A manager changed visibility while this copy was in flight: send the new state next.
            finish(photo_id, sync_status='pending', sync_error=None)
            return sync_one(photo_id)
        finish(photo_id, sync_status='synced' if row['is_public'] else 'private', sync_attempts=0,
               sync_error=None, synced_at=now().isoformat())

    def sync_many(ids):
        for photo_id in ids:
            try:
                sync_one(photo_id)
            except Exception:
                core['logger'].exception(f'Gallery sync crashed for {photo_id}')

    def start_sync(ids):
        ids = list(ids)
        if not ids:
            return
        if state['background']:
            threading.Thread(target=sync_many, args=(ids,), daemon=True).start()
        else:
            sync_many(ids)

    def due_ids(limit_attempts=True):
        """Failed or waiting rows, plus syncs that were interrupted (server restart)."""
        cutoff = (now() - timedelta(seconds=STALE_SYNC_SECONDS)).isoformat()
        for row in db().table(table).select('*').eq('sync_status', 'syncing').lt('sync_started_at', cutoff).execute().data or []:
            finish(row['id'], sync_status='failed', sync_error='Sync was interrupted')
        rows = []
        for status in ('pending', 'failed'):
            rows += db().table(table).select('*').eq('sync_status', status).limit(200).execute().data or []
        if limit_attempts:
            rows = [r for r in rows if (r.get('sync_attempts') or 0) < MAX_AUTO_ATTEMPTS]
        return [r['id'] for r in rows]

    def retry_loop():
        while True:
            time.sleep(RETRY_EVERY_SECONDS)
            try:
                if sync_settings()[0]:
                    sync_many(due_ids())
            except Exception:
                core['logger'].exception('Gallery retry loop error')

    if run_in_background and sync_settings()[0] and os.environ.get('SITE_GALLERY_AUTORETRY', '1') != '0':
        threading.Thread(target=retry_loop, daemon=True, name='gallery-retry').start()

    # ---------------- route plumbing ----------------

    def api(rule, methods=('GET',), manager_only=False):
        def decorator(f):
            def view(**kwargs):
                if 'user' not in session or not isinstance(session['user'], dict):
                    return jsonify({'error': 'Please sign in again'}), 401
                if not core['_is_user_active'](session['user'].get('id')):
                    session.pop('user', None)
                    return jsonify({'error': 'Please sign in again'}), 401
                if me().get('role') not in ROLES or (manager_only and not is_manager()):
                    return jsonify({'error': 'Forbidden'}), 403
                try:
                    return f(**kwargs)
                except BadRequest as e:
                    return jsonify({'error': str(e)}), e.status
                except Exception as e:
                    core['logger'].exception(f'Gallery API error on {request.path}')
                    if 'row-level security' in str(e):
                        return jsonify({'error': 'Not saved: the database refused the server. Set SUPABASE_SERVICE_KEY '
                                                 'to the Supabase service_role key, then redeploy.'}), 500
                    if table in str(e) and ('does not exist' in str(e) or 'schema cache' in str(e)):
                        return jsonify({'error': 'Photo gallery is not set up yet. Run migration 035.'}), 503
                    return jsonify({'error': 'Something went wrong. Please try again.'}), 500
            app.add_url_rule(rule, endpoint=f'gallery_{f.__name__}', view_func=view, methods=list(methods))
            return view
        return decorator

    def body():
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else {}

    def owned(photo_id):
        found = db().table(table).select('*').eq('id', str(photo_id)).execute().data
        if not found:
            raise BadRequest('Photo not found', 404)
        get_venture(found[0]['venture_id'])
        return found[0]

    def mine_or_manager(row):
        return row if is_manager() or row['uploaded_by_id'] == str(me()['id']) else None

    def card(row, urls):
        """What the Site Updates screen may see. The website gets a smaller set (see sync_one)."""
        out = {k: row.get(k) for k in ('id', 'venture_id', 'project_name', 'category', 'note', 'taken_at', 'day_name',
                                       'photo_date', 'photo_time', 'uploaded_by', 'uploaded_by_name', 'is_public',
                                       'sync_status', 'sync_attempts', 'sync_error', 'synced_at')}
        out['thumb'] = urls.get(row['thumb_path'])
        out['url'] = urls.get(row['storage_path'])
        return out

    # ---------------- routes ----------------

    @api('/api/progress/gallery/bootstrap')
    def gallery_bootstrap():
        ventures = [{'id': r['id'], 'name': venture_name(r), 'categories': category_names(r)} for r in venture_rows()]
        summary = {}
        if is_manager() and ventures:
            ids = [v['id'] for v in ventures]
            rows = db().table(table).select('*').in_('venture_id', ids).execute().data or []
            summary = {'review': sum(1 for r in rows if not r['is_public']),
                       'failed': sum(1 for r in rows if r['sync_status'] == 'failed'),
                       'waiting': sum(1 for r in rows if r['sync_status'] in ('pending', 'syncing'))}
        return jsonify({'ventures': ventures, 'is_manager': is_manager(), 'configured': bool(sync_settings()[0]),
                        'summary': summary, 'general': GENERAL})

    @api('/api/progress/gallery/photos', methods=('POST',))
    def gallery_add():
        form = request.form
        row = get_venture(str(form.get('venture_id') or ''))
        category = str(form.get('category') or '')
        if category not in category_names(row):
            raise BadRequest('Choose a construction category')
        upload = request.files.get('photo')
        if not upload:
            raise BadRequest('No photo received')
        note = ' '.join(str(form.get('note') or '').split())[:MAX_NOTE]
        ref = str(form.get('client_ref') or uuid.uuid4())[:64]
        user_id = str(me()['id'])

        done = db().table(table).select('*').eq('uploaded_by_id', user_id).eq('client_ref', ref).execute().data
        if done:   # the same request sent again after a bad connection
            return jsonify({'id': done[0]['id'], 'duplicate': True})
        raw = upload.read(MAX_UPLOAD_BYTES + 1)
        if len(raw) > MAX_UPLOAD_BYTES:
            raise BadRequest('That photo is too large (15 MB limit)', 413)
        full, thumb = encode(raw)
        digest = hashlib.sha256(full).hexdigest()
        same = db().table(table).select('*').eq('venture_id', row['id']).eq('content_hash', digest).execute().data
        if same:   # the same picture already exists for this project
            return jsonify({'id': same[0]['id'], 'duplicate': True})

        taken = now()
        photo_id = str(uuid.uuid4())
        base = f"gallery/{uuid.uuid5(uuid.NAMESPACE_URL, row['id'])}/{taken:%Y-%m-%d}/{photo_id}"
        ensure_bucket()
        store = db().storage.from_(BUCKET)
        store.upload(base + '.jpg', full, {'content-type': 'image/jpeg'})
        store.upload(base + '_t.jpg', thumb, {'content-type': 'image/jpeg'})
        auto_public = is_manager() and str(form.get('publish') or '') in ('1', 'true', 'on')
        record = {
            'id': photo_id, 'venture_id': row['id'], 'project_name': venture_name(row), 'category': category,
            'note': note, 'storage_path': base + '.jpg', 'thumb_path': base + '_t.jpg', 'content_hash': digest,
            'taken_at': taken.isoformat(), 'day_name': taken.strftime('%A'), 'photo_date': taken.date().isoformat(),
            'photo_time': taken.strftime('%I:%M %p'), 'uploaded_by': me().get('email'), 'uploaded_by_id': user_id,
            'uploaded_by_name': me().get('full_name') or me().get('email'), 'client_ref': ref,
            'is_public': auto_public, 'public_by': me().get('email') if auto_public else None,
            'public_at': taken.isoformat() if auto_public else None,
            'sync_status': 'pending' if auto_public else 'private', 'sync_attempts': 0, 'created_at': taken.isoformat()}
        db().table(table).insert(record).execute()
        if auto_public:
            start_sync([photo_id])
        return jsonify({'id': photo_id, 'duplicate': False, 'taken_at': record['taken_at'], 'day_name': record['day_name'],
                        'photo_date': record['photo_date'], 'photo_time': record['photo_time']})

    @api('/api/progress/gallery/photos')
    def gallery_list():
        args = request.args
        ids = [r['id'] for r in venture_rows()]
        if args.get('venture_id'):
            get_venture(args['venture_id'])
            ids = [args['venture_id']]
        if not ids:
            return jsonify({'items': [], 'has_more': False})
        try:
            offset = max(int(args.get('offset', 0)), 0)
            start = datetime.strptime(args['from'], '%Y-%m-%d').date().isoformat() if args.get('from') else None
            end = datetime.strptime(args['to'], '%Y-%m-%d').date().isoformat() if args.get('to') else None
        except ValueError:
            raise BadRequest('Invalid date')
        q = db().table(table).select('*').in_('venture_id', ids)
        if not is_manager():
            q = q.eq('uploaded_by_id', str(me()['id']))
        if args.get('status') == 'review':
            q = q.eq('is_public', False)
        elif args.get('status') == 'public':
            q = q.eq('is_public', True)
        elif args.get('status') == 'failed':
            q = q.eq('sync_status', 'failed')
        if start:
            q = q.gte('photo_date', start)
        if end:
            q = q.lt('photo_date', (datetime.strptime(end, '%Y-%m-%d') + timedelta(days=1)).date().isoformat())
        rows = q.order('taken_at', desc=True).range(offset, offset + PAGE).execute().data or []
        has_more, rows = len(rows) > PAGE, rows[:PAGE]
        urls = signed([p for r in rows for p in (r['thumb_path'], r['storage_path'])])
        return jsonify({'items': [card(r, urls) for r in rows], 'has_more': has_more})

    def set_visibility(rows, public):
        changed = []
        stamp = now().isoformat()
        for row in rows:
            if bool(row['is_public']) == public and row['sync_status'] in ('synced', 'private', 'syncing'):
                continue
            db().table(table).update({
                'is_public': public, 'public_by': me().get('email'), 'public_at': stamp,
                'sync_status': 'pending', 'sync_attempts': 0, 'sync_error': None}).eq('id', row['id']).execute()
            changed.append(row['id'])
        start_sync(changed)
        return changed

    @api('/api/progress/gallery/photos/<photo_id>/visibility', methods=('POST',), manager_only=True)
    def gallery_visibility(photo_id):
        row = owned(photo_id)
        if row['sync_status'] == 'syncing':
            raise BadRequest('This photo is being sent right now. Try again in a moment.', 409)
        changed = set_visibility([row], bool(body().get('public')))
        return jsonify({'changed': len(changed)})

    @api('/api/progress/gallery/photos/bulk', methods=('POST',), manager_only=True)
    def gallery_bulk():
        data = body()
        ids = [str(i) for i in (data.get('ids') or [])][:200]
        rows = [owned(i) for i in ids]
        return jsonify({'changed': len(set_visibility(rows, bool(data.get('public'))))})

    @api('/api/progress/gallery/photos/<photo_id>/note', methods=('POST',), manager_only=True)
    def gallery_note(photo_id):
        row = owned(photo_id)
        note = ' '.join(str(body().get('note') or '').split())[:MAX_NOTE]
        fields = {'note': note}
        if row['is_public'] and row['sync_status'] != 'syncing':   # the website copy must follow the change
            fields.update(sync_status='pending', sync_attempts=0, sync_error=None)
        db().table(table).update(fields).eq('id', row['id']).execute()
        if 'sync_status' in fields:
            start_sync([row['id']])
        return jsonify({'success': True})

    @api('/api/progress/gallery/photos/<photo_id>/retry', methods=('POST',), manager_only=True)
    def gallery_retry_one(photo_id):
        row = owned(photo_id)
        if row['sync_status'] not in ('failed', 'pending'):
            raise BadRequest('Nothing to retry for this photo')
        start_sync([row['id']])
        return jsonify({'success': True})

    @api('/api/progress/gallery/retry', methods=('POST',), manager_only=True)
    def gallery_retry_all():
        allowed = {r['id'] for r in venture_rows()}
        ids = [r['id'] for r in (db().table(table).select('*').in_('sync_status', ['pending', 'failed']).execute().data or [])
               if r['venture_id'] in allowed]
        start_sync(ids)
        return jsonify({'retrying': len(ids)})

    return {'sync_one': sync_one, 'sync_many': sync_many, 'due_ids': due_ids, 'state': state}
