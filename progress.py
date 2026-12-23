"""Site progress updates: worker photo updates, manager review and comments.

Registered from app.py. The existing `cell_data` rows stay the source of truth
for a work item's status and history; photos, notes, comments and
notifications live in the progress_* tables (migration 032).

Clients never send a cell id. They send venture/block/floor/flat/item and the
id is derived here, after the venture has been checked against the user.
"""
import io
import uuid
from datetime import datetime, timedelta

from flask import jsonify, render_template, request, session, redirect, url_for

STATUS_LABELS = {'red': 'Yet to start', 'yellow': 'In progress', 'blue': 'Patch work', 'green': 'Completed'}
AUTO_REMARKS = {'blue': 'Patch work started on {}', 'green': 'Completed on {}', 'yellow': 'Work started on {}'}
AUTO_REMARK_PREFIXES = ('Patch work started on ', 'Completed on ', 'Work started on ')
CATEGORY_FLATS = {'CORRIDORS': ['P-004'], 'ELEVATION WORK': ['P-004']}
MANAGER_ROLES = ('admin', 'manager')
ROLES = ('admin', 'manager', 'supervisor', 'worker')
BUCKET = 'progress-photos'
MAX_PHOTOS_PER_UPDATE = 10
MAX_TEXT = 1000
PAGE = 30


class BadRequest(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def register(app, core):
    """`core` is app.py's globals(); read lazily so the live client is used."""

    def db():
        client = core['supabase']
        if not client:
            raise BadRequest('Database is not connected', 503)
        return client

    def me():
        return session['user']

    def is_manager():
        return me().get('role') in MANAGER_ROLES

    def fetch_all(build):
        rows, offset = [], 0
        while True:
            chunk = build().range(offset, offset + 999).execute().data or []
            rows.extend(chunk)
            if len(chunk) < 1000:
                return rows
            offset += 1000

    def in_chunks(table, column, values, extra=None):
        rows, values = [], list(values)
        for i in range(0, len(values), 100):
            def build(part=values[i:i + 100]):
                q = db().table(table).select('*').in_(column, part)
                return extra(q) if extra else q
            rows.extend(fetch_all(build))
        return rows

    # ---------------- ventures and work items ----------------

    def venture_rows():
        org_id = me().get('org_id')
        res = db().table('ventures').select('*').or_(f'org_id.eq.{org_id},org_id.is.null').execute()
        allowed = core['_allowed_ventures'](me())
        return [r for r in (res.data or [])
                if r['id'] in allowed and r['id'] not in ('__all__', 'WAREHOUSE')]

    def venture_data(row):
        data = row.get('data') or {}
        return data if isinstance(data, dict) else {}

    def get_venture(venture_id):
        for row in venture_rows():
            if row['id'] == venture_id:
                return row
        raise BadRequest('You do not have access to this project', 403)

    def categories_of(data):
        raw = data.get('work_categories') or core['DEFAULT_WORK_CATEGORIES']
        clean = {k: (v if isinstance(v, list) else []) for k, v in raw.items()}
        return core['_ensure_work_categories'](clean)

    def blocks_of(data):
        out = []
        for b in data.get('blocks') or []:
            out.append({'id': str(b.get('id')), 'name': b.get('name') or str(b.get('id')),
                        'floors': int(b.get('floors') or 5),
                        'flats_per_floor': int(b.get('flats_per_floor') or core['FLATS_PER_FLOOR'])})
        return out

    def flats_of(block, floor, category):
        return CATEGORY_FLATS.get(category) or [str(floor * 100 + i) for i in range(1, block['flats_per_floor'] + 1)]

    def resolve_target(src, allow_all=False):
        """Validate venture/block/floor/flat/item and return a target dict."""
        venture_id = str(src.get('venture_id') or '')
        data = venture_data(get_venture(venture_id))
        block_id = str(src.get('block') or '')
        block = next((b for b in blocks_of(data) if b['id'] == block_id), None)
        if not block:
            raise BadRequest('Unknown block')
        try:
            floor = int(src.get('floor'))
        except (TypeError, ValueError):
            raise BadRequest('Unknown floor')
        if not 1 <= floor <= block['floors']:
            raise BadRequest('Unknown floor')
        item_id, flat = str(src.get('item_id') or ''), str(src.get('flat') or '')
        for category, items in categories_of(data).items():
            item = next((i for i in items if i.get('id') == item_id), None)
            if item:
                if flat not in flats_of(block, floor, category) and not (allow_all and flat == '*'):
                    raise BadRequest('Unknown flat')
                return {'venture_id': venture_id, 'block': block_id, 'floor': floor, 'flat': flat,
                        'item_id': item_id, 'category': category, 'work_label': item.get('label', ''),
                        'cell_id': f'{venture_id}_{block_id}_floor{floor}_{flat}_{item_id}'}
        raise BadRequest('Unknown work description')

    def row_cells(target):
        """{cell_id: flat} for every flat of this work item on this floor, plus '*' (all flats)."""
        data = venture_data(get_venture(target['venture_id']))
        block = next(b for b in blocks_of(data) if b['id'] == target['block'])
        return {f"{target['venture_id']}_{target['block']}_floor{target['floor']}_{flat}_{target['item_id']}": flat
                for flat in flats_of(block, target['floor'], target['category']) + ['*']}

    def star_id(row):
        return f"{row['venture_id']}_{row['block']}_floor{row['floor']}_*_{row['item_id']}"

    def display_name():
        res = db().table('users').select('full_name').eq('id', me()['id']).execute().data
        return (res and res[0].get('full_name')) or me().get('email')

    def live_comments(column, values):
        return in_chunks('progress_comments', column, values, lambda q: q.is_('deleted_at', 'null'))

    def public_comment(c, flat=None):
        return {'id': c['id'], 'body': c['body'], 'author': c['author'], 'author_name': c.get('author_name') or c['author'],
                'author_role': c['author_role'], 'created_at': c['created_at'], 'edited_at': c.get('edited_at'),
                'photo_id': c.get('photo_id'), 'flat': flat or c['cell_id'].split('_floor', 1)[-1].split('_')[1],
                'parent_id': c.get('parent_id'), 'deleted': False, 'can_edit': c['author_id'] == str(me()['id'])}

    def mark_read(cell_ids):
        for cell_id in cell_ids:
            db().table('progress_notifications').update({'read_at': core['now_ist']().isoformat()}) \
                .eq('user_id', str(me()['id'])).eq('cell_id', cell_id).is_('read_at', 'null').execute()

    def read_cell(cell_id):
        res = db().table('cell_data').select('data').eq('id', cell_id).execute()
        return (res.data[0].get('data') or {}) if res.data else {}

    def set_status(target, color):
        """Same merge rules as updateCellColor() in static/js/cells.js."""
        cell = dict(read_cell(target['cell_id']))
        previous = cell.get('color')
        timeline = list(cell.get('timeline') or [])
        if (previous or 'red') == color:
            return previous, False
        now = core['now_ist']()
        today = f"{now.day} {now.strftime('%b %Y')}"
        remarks = '\n'.join(line for line in (cell.get('remarks') or '').split('\n')
                            if not line.startswith(AUTO_REMARK_PREFIXES)).strip()
        if color in AUTO_REMARKS:
            remarks = '\n'.join(filter(None, [remarks, AUTO_REMARKS[color].format(today)]))
        timeline.append({'color': color, 'status_label': STATUS_LABELS[color], 'date': today,
                         'changed_by': me().get('email')})
        cell.update({'color': color, 'remarks': remarks, 'timeline': timeline,
                     'updated_at': now.isoformat(), 'updated_by': me().get('email'),
                     'venture_id': target['venture_id'], 'block': target['block'],
                     'floor': str(target['floor'])})
        db().table('cell_data').upsert({'id': target['cell_id'], 'data': cell}, on_conflict='id').execute()
        return previous, True

    # ---------------- photos ----------------

    def signed_urls(paths):
        if not paths:
            return {}
        store = db().storage.from_(BUCKET)
        urls = {}
        for path in paths:
            try:
                res = store.create_signed_url(path, 3600)
                urls[path] = res.get('signedURL') or res.get('signedUrl')
            except Exception as e:
                core['logger'].warning(f'Signed URL failed for {path}: {e}')
        return urls

    def process_image(raw):
        """Re-encode to a bounded JPEG. Rejects non-images and drops EXIF/GPS."""
        if core['Image'] is None:
            raise BadRequest('Image support is not installed on the server', 500)
        from PIL import Image, ImageOps
        try:
            img = Image.open(io.BytesIO(raw))
            if img.format not in ('JPEG', 'PNG', 'WEBP', 'MPO'):
                raise ValueError(img.format)
            img = ImageOps.exif_transpose(img).convert('RGB')
            img.thumbnail((1600, 1600))
            out = io.BytesIO()
            img.save(out, format='JPEG', quality=75, optimize=True)
            return out.getvalue()
        except Exception:
            raise BadRequest('That file is not a JPG, PNG or WEBP photo')

    def ensure_bucket():
        storage = db().storage
        names = {b.get('name') if isinstance(b, dict) else getattr(b, 'name', None) for b in storage.list_buckets()}
        if BUCKET not in names:
            storage.create_bucket(BUCKET, BUCKET, {'public': False})

    # ---------------- notifications ----------------

    def org_users():
        res = db().table('users').select('id,email,role,org_id,active').eq('org_id', me().get('org_id')).execute()
        return [u for u in (res.data or []) if u.get('active', True)]

    def has_access(user, venture_id):
        if user['role'] != 'worker':
            return True
        res = db().table('user_ventures').select('venture_id').eq('user_id', user['id']).execute()
        return venture_id in {r['venture_id'] for r in (res.data or [])}

    def send_notes(ids, target, kind, snippet, users, actor, comment_id=None):
        ids = {i for i in ids if i != str(me()['id']) and i in users and has_access(users[i], target['venture_id'])}
        if not ids:
            return
        now = core['now_ist']().isoformat()
        db().table('progress_notifications').insert([{
            'id': str(uuid.uuid4()), 'user_id': uid, 'kind': kind, 'venture_id': target['venture_id'],
            'cell_id': target['cell_id'], 'block': target['block'], 'floor': target['floor'], 'flat': target['flat'],
            'item_id': target['item_id'], 'work_label': target['work_label'], 'actor': actor,
            'snippet': snippet[:140], 'comment_id': comment_id, 'created_at': now} for uid in ids]).execute()

    def related_cells(target):
        if target['flat'] == '*':
            return list(row_cells(target))
        return [target['cell_id'], star_id(target)]

    def notify(target, kind, snippet):
        """A worker updated the status or added photos: tell the managers who commented."""
        users = {str(u['id']): u for u in org_users()}
        ids = {c['author_id'] for c in live_comments('cell_id', related_cells(target))
               if c['author_role'] in MANAGER_ROLES}
        send_notes(ids, target, kind, snippet, users, me().get('email'))

    def notify_comment(target, comment, parent=None):
        """The comment is already saved: a failed alert must not report it as failed."""
        try:
            alert_participants(target, comment, parent)
        except Exception:
            core['logger'].exception('Comment saved, but its alerts were not sent')

    def alert_participants(target, comment, parent=None):
        """A new comment or reply: tell everyone taking part in this work item and the people responsible."""
        users = {str(u['id']): u for u in org_users()}
        related = related_cells(target)
        ids = {r['author_id'] for r in in_chunks('progress_updates', 'cell_id', related)
               + live_comments('cell_id', related)}
        editors = {(r.get('data') or {}).get('updated_by') for r in in_chunks('cell_data', 'id', related)}
        ids |= {uid for uid, u in users.items() if u['email'] in editors}
        if parent:
            ids.add(parent['author_id'])
        if not is_manager():
            ids |= {uid for uid, u in users.items() if u['role'] in MANAGER_ROLES}
        if target['flat'] == '*' or not any(users[i]['role'] == 'worker' for i in ids if i in users):
            # An all-flats comment, or no worker has touched this item yet: tell the project's workers.
            ids |= {uid for uid, u in users.items() if u['role'] == 'worker' and has_access(u, target['venture_id'])}
        send_notes(ids, target, 'reply' if parent else 'comment', comment['body'], users,
                   me().get('email'), comment['id'])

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
                    core['logger'].exception(f'Progress API error on {request.path}')
                    if 'row-level security' in str(e):   # the server is not using the service_role key
                        return jsonify({'error': 'Not saved: the database refused the server. Set SUPABASE_SERVICE_KEY '
                                                 'to the Supabase service_role key, then redeploy.'}), 500
                    return jsonify({'error': 'Something went wrong. Please try again.'}), 500
            app.add_url_rule(rule, endpoint=f'progress_{f.__name__}', view_func=view, methods=list(methods))
            return view
        return decorator

    def body():
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else {}

    ready_state = {'ok': False}

    def tables_ready():
        """True once migrations 032, 033 and 034 are in the database. Until then the old screens stay as they were."""
        if not ready_state['ok']:
            try:
                for table, columns in (('progress_updates', 'id'), ('progress_photos', 'id'),
                                       ('progress_comments', 'deleted_at,author_name,parent_id'),
                                       ('progress_notifications', 'comment_id')):
                    db().table(table).select(columns).limit(1).execute()
                ready_state['ok'] = True
            except Exception:
                return False
        return True

    @app.route('/api/progress/ready')
    def progress_ready():
        if 'user' not in session:
            return jsonify({'error': 'Please sign in again'}), 401
        return jsonify({'ready': tables_ready()})

    @app.route('/site')
    def progress_page():
        if 'user' not in session:
            return redirect(url_for('login_page'))
        if not tables_ready():
            return 'Site Updates is not set up yet. <a href="/logout">Sign out</a>', 503
        return render_template('site.html')

    @api('/api/progress/bootstrap')
    def bootstrap():
        ventures = []
        for row in venture_rows():
            data = venture_data(row)
            ventures.append({
                'id': row['id'], 'name': data.get('name') or row.get('name') or row['id'],
                'blocks': blocks_of(data),
                'categories': [{'name': name, 'flats': CATEGORY_FLATS.get(name),
                                'items': [{'id': i['id'], 'label': i.get('label', '')} for i in items]}
                               for name, items in categories_of(data).items()]})
        return jsonify({'user': {'email': me().get('email'), 'role': me().get('role')},
                        'is_manager': is_manager(), 'ventures': ventures})

    @api('/api/progress/status')
    def status():
        """Colour, photo/comment counts and last update for every item in a block."""
        venture_id, block = request.args.get('venture_id', ''), request.args.get('block', '')
        get_venture(venture_id)
        cells = {}

        def entry(cell_id):
            return cells.setdefault(cell_id, {'color': None, 'photos': 0, 'comments': 0, 'manager_comments': 0,
                                              'unread': 0, 'updated_at': None, 'updated_by': None})

        prefix = f'{venture_id}_{block}_floor'
        for row in fetch_all(lambda: db().table('cell_data').select('*')
                             .filter('data->>venture_id', 'eq', venture_id).filter('data->>block', 'eq', block)):
            data = row.get('data') or {}
            e = entry(row['id'])
            e.update(color=data.get('color'), updated_at=data.get('updated_at'), updated_by=data.get('updated_by'))
            e['photos'] += len(data.get('remarkImages') or [])
        for name in ('progress_updates', 'progress_photos', 'progress_comments'):
            for row in fetch_all(lambda: db().table(name).select('*').eq('venture_id', venture_id)):
                if not row['cell_id'].startswith(prefix) or '_*_' in row['cell_id'] or row.get('deleted_at'):
                    continue
                e = entry(row['cell_id'])
                if name == 'progress_photos':
                    e['photos'] += 1
                if name == 'progress_comments':
                    e['comments'] += 1
                    e['manager_comments'] += row['author_role'] in MANAGER_ROLES
                if name != 'progress_comments' and str(row['created_at'])[:19] > str(e['updated_at'] or '')[:19]:
                    e.update(updated_at=row['created_at'], updated_by=row['author'])
        for row in fetch_all(lambda: db().table('progress_notifications').select('*')
                             .eq('user_id', str(me()['id'])).eq('venture_id', venture_id).is_('read_at', 'null')):
            if row['cell_id'].startswith(prefix) and '_*_' not in row['cell_id']:
                entry(row['cell_id'])['unread'] += 1
        return jsonify({'cells': cells})

    @api('/api/progress/cell')
    def cell_detail():
        target = resolve_target(request.args)
        cell_id = target['cell_id']
        cell = read_cell(cell_id)

        def rows(table):
            return fetch_all(lambda: db().table(table).select('*').eq('cell_id', cell_id).order('created_at', desc=True))

        updates, photos = rows('progress_updates'), rows('progress_photos')
        comments = sorted(live_comments('cell_id', [cell_id, star_id(target)]), key=lambda c: c['created_at'])
        urls = signed_urls([p['storage_path'] for p in photos])
        for u in updates:
            u['photos'] = [{'id': p['id'], 'url': urls.get(p['storage_path']), 'created_at': p['created_at']}
                           for p in reversed(photos) if p['update_id'] == u['id']]
            u.pop('client_ref', None)
        usage = db().table('cell_material_usage').select('*').eq('cell_id', cell_id).execute().data or []
        if usage:
            names = {m['id']: m for m in in_chunks('materials', 'id', {u['material_id'] for u in usage})}
            for u in usage:
                material = names.get(u['material_id']) or {}
                u['material_name'], u['unit'] = material.get('name', u['material_id']), material.get('unit', '')
        mark_read([cell_id, star_id(target)])
        return jsonify({
            'target': target,
            'cell': {'color': cell.get('color') or 'red', 'remarks': cell.get('remarks') or '',
                     'timeline': cell.get('timeline') or [], 'remarkImages': cell.get('remarkImages') or [],
                     'updated_at': cell.get('updated_at'), 'updated_by': cell.get('updated_by')},
            'updates': updates, 'comments': [public_comment(c) for c in comments], 'usage': usage})

    @api('/api/progress/updates', methods=('POST',))
    def create_update():
        data = body()
        target = resolve_target(data)
        color = data.get('status') or None
        if color and color not in STATUS_LABELS:
            raise BadRequest('Unknown status')
        note = str(data.get('note') or '').strip()[:MAX_TEXT]
        ref = str(data.get('client_ref') or uuid.uuid4())[:64]
        existing = db().table('progress_updates').select('*').eq('author_id', str(me()['id'])) \
            .eq('client_ref', ref).execute().data
        if existing:   # retried request on a slow network
            return jsonify({'id': existing[0]['id'], 'previous_color': None})
        previous, changed = (None, False)
        if color:
            previous, changed = set_status(target, color)
        if not changed and not note and not data.get('has_photos'):
            return jsonify({'id': None, 'previous_color': previous, 'unchanged': True})
        update_id = str(uuid.uuid4())
        db().table('progress_updates').insert({
            **target, 'id': update_id, 'status': color or read_cell(target['cell_id']).get('color') or 'red',
            'status_changed': changed, 'note': note, 'author_id': str(me()['id']), 'author': me().get('email'),
            'author_role': me().get('role'), 'client_ref': ref,
            'created_at': core['now_ist']().isoformat()}).execute()
        if not is_manager() and not data.get('has_photos'):
            notify(target, 'reply', note or STATUS_LABELS.get(color, ''))
        return jsonify({'id': update_id, 'previous_color': previous})

    @api('/api/progress/updates/<update_id>/photos', methods=('POST',))
    def add_photo(update_id):
        res = db().table('progress_updates').select('*').eq('id', update_id).execute().data
        if not res:
            raise BadRequest('Update not found', 404)
        update = res[0]
        get_venture(update['venture_id'])
        if update['author_id'] != str(me()['id']):
            raise BadRequest('You can only add photos to your own update', 403)
        upload = request.files.get('photo')
        if not upload:
            raise BadRequest('No photo received')
        ref = str(request.form.get('client_ref') or uuid.uuid4())[:64]
        photos = db().table('progress_photos').select('*').eq('update_id', update_id).execute().data or []
        done = next((p for p in photos if p.get('client_ref') == ref), None)
        if done:
            return jsonify({'id': done['id']})
        if len(photos) >= MAX_PHOTOS_PER_UPDATE:
            raise BadRequest(f'Up to {MAX_PHOTOS_PER_UPDATE} photos per update')
        jpeg = process_image(upload.read())
        ensure_bucket()
        photo_id = str(uuid.uuid4())
        path = f"{uuid.uuid5(uuid.NAMESPACE_URL, update['venture_id'])}/{update_id}/{photo_id}.jpg"
        db().storage.from_(BUCKET).upload(path, jpeg, {'content-type': 'image/jpeg'})
        db().table('progress_photos').insert({
            'id': photo_id, 'update_id': update_id, 'venture_id': update['venture_id'],
            'cell_id': update['cell_id'], 'storage_path': path, 'author_id': str(me()['id']),
            'author': me().get('email'), 'client_ref': ref, 'created_at': core['now_ist']().isoformat()}).execute()
        if not photos and not is_manager():   # one notification per update, not per photo
            notify(update, 'photo', update.get('note') or '')
        return jsonify({'id': photo_id})

    @api('/api/progress/comments', methods=('POST',))
    def add_comment():
        data = body()
        target = resolve_target(data, allow_all=True)
        text = str(data.get('body') or '').strip()[:MAX_TEXT]
        if not text:
            raise BadRequest('Comment is empty')
        links = {'update_id': None, 'photo_id': None}
        for key, table in (('photo_id', 'progress_photos'), ('update_id', 'progress_updates')):
            if target['flat'] == '*' and data.get(key):
                raise BadRequest('A comment on a photo applies to that flat only')
            if data.get(key):
                found = db().table(table).select('*').eq('id', str(data[key])).eq('cell_id', target['cell_id']).execute().data
                if not found:
                    raise BadRequest('That photo or update does not belong to this work item')
                links[key] = found[0]['id']
                if key == 'photo_id':
                    links['update_id'] = found[0]['update_id']
        comment = {'id': str(uuid.uuid4()), 'venture_id': target['venture_id'], 'cell_id': target['cell_id'],
                   **links, 'body': text, 'author_id': str(me()['id']), 'author': me().get('email'),
                   'author_role': me().get('role'), 'author_name': display_name(),
                   'created_at': core['now_ist']().isoformat()}
        db().table('progress_comments').insert(comment).execute()
        notify_comment(target, comment)
        return jsonify(public_comment(comment, target['flat']))

    def find_comment(comment_id):
        """A live comment on a project this user can see."""
        found = db().table('progress_comments').select('*').eq('id', comment_id).is_('deleted_at', 'null').execute().data
        if not found:
            raise BadRequest('Comment not found', 404)
        get_venture(found[0]['venture_id'])
        return found[0]

    def own_comment(comment_id):
        """Everyone may change only what they wrote."""
        comment = find_comment(comment_id)
        if comment['author_id'] != str(me()['id']):
            raise BadRequest('You can only change your own comments', 403)
        return comment

    @api('/api/progress/comments/<comment_id>/replies', methods=('POST',))
    def reply_comment(comment_id):
        parent = find_comment(comment_id)
        text = str(body().get('body') or '').strip()[:MAX_TEXT]
        if not text:
            raise BadRequest('Comment is empty')
        venture_id = parent['venture_id']
        block, rest = parent['cell_id'][len(venture_id) + 1:].split('_floor', 1)
        floor, flat, item_id = rest.split('_', 2)
        target = resolve_target({'venture_id': venture_id, 'block': block, 'floor': floor, 'flat': flat,
                                 'item_id': item_id}, allow_all=True)
        # One level of threading: a reply to a reply joins the same conversation.
        comment = {'id': str(uuid.uuid4()), 'venture_id': venture_id, 'cell_id': parent['cell_id'],
                   'update_id': None, 'photo_id': None, 'parent_id': parent.get('parent_id') or parent['id'],
                   'body': text, 'author_id': str(me()['id']), 'author': me().get('email'),
                   'author_role': me().get('role'), 'author_name': display_name(),
                   'created_at': core['now_ist']().isoformat()}
        db().table('progress_comments').insert(comment).execute()
        notify_comment(target, comment, parent)
        return jsonify(public_comment(comment, flat))

    @api('/api/progress/comments/<comment_id>', methods=('PUT',))
    def edit_comment(comment_id):
        own_comment(comment_id)
        text = str(body().get('body') or '').strip()[:MAX_TEXT]
        if not text:
            raise BadRequest('Comment is empty')
        db().table('progress_comments').update({'body': text, 'edited_at': core['now_ist']().isoformat()}) \
            .eq('id', comment_id).execute()
        db().table('progress_notifications').update({'snippet': text[:140]}).eq('comment_id', comment_id).execute()
        return jsonify({'success': True})

    @api('/api/progress/comments/<comment_id>', methods=('DELETE',))
    def delete_comment(comment_id):
        own_comment(comment_id)
        db().table('progress_comments').update({'deleted_at': core['now_ist']().isoformat()}).eq('id', comment_id).execute()
        db().table('progress_notifications').delete().eq('comment_id', comment_id).execute()
        return jsonify({'success': True})

    @api('/api/progress/row-comments')
    def row_comments():
        """Comments of one floor, grouped by work item, for the Comments column."""
        venture_id, block = request.args.get('venture_id', ''), request.args.get('block', '')
        get_venture(venture_id)
        prefix = f"{venture_id}_{block}_floor{request.args.get('floor', '')}_"
        items = {}

        def split(cell_id):
            flat, _, item_id = cell_id[len(prefix):].partition('_')
            return flat, items.setdefault(item_id, {'comments': [], 'unread': []})

        rows = fetch_all(lambda: db().table('progress_comments').select('*').eq('venture_id', venture_id)
                         .is_('deleted_at', 'null').order('created_at'))
        for c in rows:
            if c['cell_id'].startswith(prefix):
                flat, entry = split(c['cell_id'])
                entry['comments'].append(public_comment(c, flat))
        for n in fetch_all(lambda: db().table('progress_notifications').select('*')
                           .eq('user_id', str(me()['id'])).eq('venture_id', venture_id).is_('read_at', 'null')):
            if n.get('comment_id') and n['cell_id'].startswith(prefix):
                split(n['cell_id'])[1]['unread'].append(n['comment_id'])
        return jsonify({'items': items})

    @api('/api/progress/thread')
    def thread():
        """Full comment history of one work item on one floor, with the earlier remarks."""
        target = resolve_target({**request.args.to_dict(), 'flat': '*'}, allow_all=True)
        cells = row_cells(target)
        comments = sorted(live_comments('cell_id', list(cells)), key=lambda c: c['created_at'], reverse=True)
        unread = db().table('progress_notifications').select('comment_id').eq('user_id', str(me()['id'])) \
            .in_('cell_id', list(cells)).is_('read_at', 'null').execute().data or []
        remarks = []
        for row in in_chunks('cell_data', 'id', list(cells)):
            data = row.get('data') or {}
            photos = [p.get('dataUrl') or p.get('url') for p in data.get('remarkImages') or []]
            if data.get('remarks') or photos:
                remarks.append({'flat': cells[row['id']], 'text': data.get('remarks') or '', 'photos': [p for p in photos if p]})
        mark_read(list(cells))
        # A deleted comment that still has replies stays as an empty placeholder above them.
        answered = {c.get('parent_id') for c in comments} - {None} - {c['id'] for c in comments}
        gone = [{'id': c['id'], 'deleted': True, 'parent_id': None, 'created_at': c['created_at'],
                 'flat': cells[c['cell_id']]} for c in in_chunks('progress_comments', 'id', answered)]
        shown = sorted([public_comment(c, cells[c['cell_id']]) for c in comments] + gone,
                       key=lambda c: c['created_at'], reverse=True)
        return jsonify({'target': target, 'flats': [f for f in cells.values() if f != '*'],
                        'comments': shown,
                        'unread': [n['comment_id'] for n in unread if n.get('comment_id')],
                        'remarks': sorted(remarks, key=lambda r: r['flat'])})

    @api('/api/progress/notifications')
    def notifications():
        allowed = {r['id'] for r in venture_rows()}
        rows = db().table('progress_notifications').select('*').eq('user_id', str(me()['id'])) \
            .order('created_at', desc=True).range(0, 49).execute().data or []
        unread = db().table('progress_notifications').select('id,venture_id').eq('user_id', str(me()['id'])) \
            .is_('read_at', 'null').execute().data or []
        return jsonify({'items': [r for r in rows if r['venture_id'] in allowed],
                        'unread': sum(r['venture_id'] in allowed for r in unread)})

    @api('/api/progress/notifications/read', methods=('POST',))
    def notifications_read():
        db().table('progress_notifications').update({'read_at': core['now_ist']().isoformat()}) \
            .eq('user_id', str(me()['id'])).is_('read_at', 'null').execute()
        return jsonify({'success': True})

    @api('/api/progress/feed')
    def feed():
        args = request.args
        ventures = {r['id']: venture_data(r).get('name') or r.get('name') or r['id'] for r in venture_rows()}
        ids = list(ventures)
        if args.get('venture_id'):
            get_venture(args['venture_id'])
            ids = [args['venture_id']]
        if not ids:
            return jsonify({'items': [], 'has_more': False})
        try:
            offset = max(int(args.get('offset', 0)), 0)
            start = datetime.strptime(args['from'], '%Y-%m-%d') if args.get('from') else None
            end = datetime.strptime(args['to'], '%Y-%m-%d') + timedelta(days=1) if args.get('to') else None
        except ValueError:
            raise BadRequest('Invalid date')
        q = db().table('progress_updates').select('*').in_('venture_id', ids)
        for key in ('block', 'floor', 'flat', 'category', 'status', 'author_id'):
            if args.get(key):
                q = q.eq(key, args[key])
        if start:
            q = q.gte('created_at', start.isoformat() + '+05:30')
        if end:
            q = q.lt('created_at', end.isoformat() + '+05:30')
        updates = q.order('created_at', desc=True).range(offset, offset + PAGE).execute().data or []
        has_more, updates = len(updates) > PAGE, updates[:PAGE]
        photos = in_chunks('progress_photos', 'update_id', [u['id'] for u in updates])
        comments = live_comments('cell_id', {u['cell_id'] for u in updates} | {star_id(u) for u in updates})
        urls = signed_urls([p['storage_path'] for p in photos])
        for u in updates:
            mine = sorted((p for p in photos if p['update_id'] == u['id']), key=lambda p: p['created_at'])
            u['photos'] = [{'id': p['id'], 'url': urls.get(p['storage_path'])} for p in mine]
            talk = sorted((c for c in comments if c['cell_id'] in (u['cell_id'], star_id(u))), key=lambda c: c['created_at'])
            u['comment_count'] = len(talk)
            u['last_comment'] = public_comment(talk[-1]) if talk else None
            u['venture_name'] = ventures.get(u['venture_id'])
            u.pop('client_ref', None)
        return jsonify({'items': updates, 'has_more': has_more})

    @api('/api/progress/overview')
    def overview():
        """Status totals for every configured work item of a project."""
        venture_id = request.args.get('venture_id', '')
        data = venture_data(get_venture(venture_id))
        colors = {row['id']: (row.get('data') or {}).get('color') for row in fetch_all(
            lambda: db().table('cell_data').select('*').filter('data->>venture_id', 'eq', venture_id))}
        totals = dict.fromkeys(STATUS_LABELS, 0)
        by_category = {}
        for category, items in categories_of(data).items():
            counts = by_category.setdefault(category, dict.fromkeys(STATUS_LABELS, 0))
            for block in blocks_of(data):
                for floor in range(1, block['floors'] + 1):
                    for flat in flats_of(block, floor, category):
                        for item in items:
                            color = colors.get(f"{venture_id}_{block['id']}_floor{floor}_{flat}_{item['id']}")
                            color = color if color in totals else 'red'
                            counts[color] += 1
                            totals[color] += 1
        return jsonify({'totals': totals, 'categories': by_category})

    @api('/api/progress/work-items', methods=('POST',))
    def add_work_item():
        data = body()
        row = get_venture(str(data.get('venture_id') or ''))
        label = ' '.join(str(data.get('label') or '').split())[:80]
        category = str(data.get('category') or '')
        if not label:
            raise BadRequest('Enter a work description')
        if category not in categories_of(venture_data(row)):
            raise BadRequest('Unknown category')
        apply_all = bool(data.get('apply_all'))
        if apply_all and me().get('role') != 'admin':
            raise BadRequest('Only admins can add work to all projects', 403)
        new_item = {'id': f"item_{core['_slug_id'](label)}_{uuid.uuid4().hex[:8]}", 'label': label}
        item, added = append_work_item(row, category, new_item)
        if apply_all:
            for other in venture_rows():
                if other['id'] != row['id']:
                    added += append_work_item(other, category, new_item)[1]
        return jsonify({'item': {'id': item['id'], 'label': item['label']}, 'added': added})

    @api('/api/progress/work-items/<item_id>', methods=('POST',))
    def rename_work_item(item_id):
        """Rename one work item. Its id stays, so statuses and history stay with it."""
        if me().get('role') == 'worker':
            raise BadRequest('Forbidden', 403)
        data = body()
        row = get_venture(str(data.get('venture_id') or ''))
        label = ' '.join(str(data.get('label') or '').split())[:80]
        if not label:
            raise BadRequest('Enter a work description')
        venture = dict(venture_data(row))
        cats = {name: [dict(i) for i in items] for name, items in categories_of(venture).items()}
        items = next((v for v in cats.values() if any(i.get('id') == item_id for i in v)), None)
        if items is None:
            raise BadRequest('Work item not found. Reload the page.', 404)
        item = next(i for i in items if i.get('id') == item_id)
        if any(i is not item and i.get('label', '').lower() == label.lower() for i in items):
            raise BadRequest('That work description already exists', 409)
        old = item.get('label')
        if label != old:
            item['label'] = label
            venture['work_categories'] = cats
            if venture.get('flat_view_items'):   # the flat view keeps its own copy of the labels
                venture['flat_view_items'] = [
                    label if f == old else {**f, 'label': label} if isinstance(f, dict) and f.get('label') == old else f
                    for f in venture['flat_view_items']]
            db().table('ventures').update({'data': venture}).eq('id', row['id']).execute()
            log_work_item(row['id'], 'rename', item_id, old, label)
        return jsonify({'item': {'id': item_id, 'label': label}})

    def append_work_item(row, category, new_item):
        """Append one work item to one project, leaving the rest of its list alone.
        Returns (the item now on the list, 1 if it was added or 0 if it was already there)."""
        venture = dict(venture_data(row))
        cats = {name: [dict(i) for i in items] for name, items in categories_of(venture).items()}
        name = next((n for n in cats if n.lower() == category.lower()), category)
        items = cats.setdefault(name, [])
        label = new_item['label']
        existing = next((i for i in items if i.get('label', '').lower() == label.lower()), None)
        if existing:
            return existing, 0
        items.append(dict(new_item))
        venture['work_categories'] = cats
        db().table('ventures').update({'data': venture}).eq('id', row['id']).execute()
        log_work_item(row['id'], 'add', new_item['id'], None, new_item['label'])
        return new_item, 1

    def log_work_item(venture_id, action, item_id, old, new):
        """The tracker's edit history. Written here because supervisors cannot write settings from the browser."""
        key = f'editlog_{venture_id}'
        try:
            found = db().table('settings').select('*').eq('key', key).execute().data
            log = (found[0].get('value') if found else None) or {}
            entries = list(log.get('entries') or [])
            entries.append({'action': action, 'section': 'work_item', 'item_id': item_id, 'old_value': old,
                            'new_value': new, 'changed_by': me().get('email'),
                            'changed_at': core['now_ist']().isoformat()})
            value = {**log, 'entries': entries}
            if found:
                db().table('settings').update({'value': value}).eq('key', key).execute()
            else:
                db().table('settings').insert({'key': key, 'value': value}).execute()
        except Exception:
            core['logger'].exception(f'Could not record the edit history for {venture_id}')

    @api('/api/progress/materials')
    def materials():
        venture_id = request.args.get('venture_id', '')
        get_venture(venture_id)
        rows = db().table('materials').select('*') \
            .or_(f'venture_id.eq.{venture_id},venture_id.is.null,venture_id.eq.WAREHOUSE').execute().data or []
        return jsonify([{'id': m['id'], 'name': m.get('name'), 'unit': m.get('unit')} for m in rows])

    @api('/api/progress/usage', methods=('POST',))
    def log_usage():
        data = body()
        target = resolve_target(data)
        try:
            used = float(data.get('qty_used') or 0)
            wasted = float(data.get('qty_wasted') or 0)
        except (TypeError, ValueError):
            raise BadRequest('Quantity must be a number')
        if not data.get('material_id') or not (0 <= used < 1e9 and 0 <= wasted < 1e9 and used + wasted > 0):
            raise BadRequest('Choose a material and enter a quantity')
        try:
            db().rpc('record_cell_usage', {
                'p_cell_id': target['cell_id'], 'p_venture_id': target['venture_id'], 'p_block': target['block'],
                'p_floor': f"floor{target['floor']}", 'p_flat': target['flat'], 'p_work_item': target['work_label'],
                'p_material_id': data['material_id'], 'p_qty_used': used, 'p_qty_wasted': wasted,
                'p_wastage_reason': str(data.get('reason') or '')[:200] or None,
                'p_entry_date': core['now_ist']().date().isoformat(), 'p_created_by': me().get('email')}).execute()
        except Exception as e:
            if 'Insufficient stock' in str(e):
                raise BadRequest('Insufficient stock. Ask admin to transfer more stock to this project.')
            raise
        return jsonify({'success': True})
