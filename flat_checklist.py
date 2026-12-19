"""Flat-by-flat work checklist inside the Infrastructure Tracker.

Registered from app.py. No new tables:

* Standard items are the project's own work descriptions. Ticking one writes the
  same `cell_data` row the Work View grid uses, so both always agree.
* Custom items belong to one flat. They are `cell_data` rows without the
  venture_id/block/floor keys that reports filter on, so they show up only in
  that flat's checklist.
"""
import uuid

from flask import jsonify, request, session

from progress import AUTO_REMARK_PREFIXES, AUTO_REMARKS, CATEGORY_FLATS, STATUS_LABELS

ROLES = ('admin', 'manager', 'supervisor')
CUSTOM_KIND = 'flat_custom_item'
OTHER = 'OTHER WORK'
SEEDED = 'flat_checklist_seeded'

# (words that show a project already covers the area, category to add if none does, its items)
STANDARD_AREAS = [
    (('CIVIL',), 'CIVIL WORK', ['Brickwork', 'Plastering', 'Patchwork']),
    (('ELECTRIC',), 'ELECTRICAL WORK', ['Electrical pipes', 'Wiring', 'Switches and fittings']),
    (('PLUMB',), 'PLUMBING', ['Water pipelines', 'Drainage', 'Bathroom fittings']),
    (('PAINT',), 'PAINTING', ['Wall putty', 'Primer', 'Wall painting']),
    (('FLOOR',), 'FLOORING', ['Floor tiles', 'Skirting']),
    (('CEILING',), 'CEILING', ['Ceiling work', 'Ceiling finishing']),
    (('DOOR', 'WINDOW'), 'DOORS AND WINDOWS',
     ['Doors installation and finishing', 'Windows installation and finishing']),
]


class Refused(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def register(app, core):
    """`core` is app.py's globals(); read lazily so the live client is used."""

    def db():
        client = core['supabase']
        if not client:
            raise Refused('Database is not connected', 503)
        return client

    def me():
        return session['user']

    def fetch_all(build):
        rows, offset = [], 0
        while True:
            chunk = build().range(offset, offset + 999).execute().data or []
            rows.extend(chunk)
            if len(chunk) < 1000:
                return rows
            offset += 1000

    # ---------------- project, floor and flat ----------------

    def get_venture(venture_id):
        org_id = me().get('org_id')
        rows = db().table('ventures').select('*').or_(f'org_id.eq.{org_id},org_id.is.null').execute().data or []
        row = next((r for r in rows if r['id'] == venture_id), None)
        if not row or venture_id in ('__all__', 'WAREHOUSE') or venture_id not in core['_allowed_ventures'](me()):
            raise Refused('You do not have access to this project', 403)
        return row

    def resolve_floor(src):
        venture_id = str(src.get('venture_id') or '')
        row = get_venture(venture_id)
        data = row.get('data') if isinstance(row.get('data'), dict) else {}
        block = next((b for b in data.get('blocks') or [] if str(b.get('id')) == str(src.get('block'))), None)
        if not block:
            raise Refused('Unknown block')
        try:
            floor = int(src.get('floor'))
        except (TypeError, ValueError):
            raise Refused('Unknown floor')
        if not 1 <= floor <= int(block.get('floors') or 5):
            raise Refused('Unknown floor')
        per_floor = int(block.get('flats_per_floor') or core['FLATS_PER_FLOOR'])
        return {'row': row, 'data': data, 'venture_id': venture_id, 'block': str(block['id']), 'floor': floor,
                'flats': [str(floor * 100 + i) for i in range(1, per_floor + 1)]}

    def resolve_flat(src):
        where = resolve_floor(src)
        flat = str(src.get('flat') or '')
        if flat not in where['flats']:
            raise Refused('Unknown flat')
        where['flat'] = flat
        return where

    def categories_of(data):
        raw = data.get('work_categories') or core['DEFAULT_WORK_CATEGORIES']
        clean = {k: (v if isinstance(v, list) else []) for k, v in raw.items()}
        return core['_ensure_work_categories'](clean)

    def flat_categories(data):
        """Corridor and elevation work is common-area work, not part of a flat."""
        return {k: v for k, v in categories_of(data).items() if k not in CATEGORY_FLATS}

    def add_missing_standard_areas(where):
        """Once per project: add the standard areas it has no category for. Nothing existing is changed."""
        data = where['data']
        if data.get(SEEDED):
            return False
        names = [n.upper() for n in flat_categories(data)]
        missing = [(category, labels) for words, category, labels in STANDARD_AREAS
                   if not any(word in name for name in names for word in words)]
        if not missing:
            return False
        cats = {name: list(items) for name, items in categories_of(data).items()}
        for category, labels in missing:
            slug = core['_slug_id'](category)
            cats[category] = [{'id': f"item_{slug}_{core['_slug_id'](label)}", 'label': label} for label in labels]
        data = {**data, 'work_categories': cats, SEEDED: True}
        db().table('ventures').update({'data': data}).eq('id', where['row']['id']).execute()
        where['data'] = data
        return True

    # ---------------- cells ----------------

    def cell_id(where, flat, item_id):
        return f"{where['venture_id']}_{where['block']}_floor{where['floor']}_{flat}_{item_id}"

    def read_cells(ids):
        found = {}
        for i in range(0, len(ids), 100):
            for row in db().table('cell_data').select('*').in_('id', ids[i:i + 100]).execute().data or []:
                found[row['id']] = row.get('data') or {}
        return found

    def custom_rows(where):
        rows = fetch_all(lambda: db().table('cell_data').select('*')
                         .filter('data->>cl_venture', 'eq', where['venture_id'])
                         .filter('data->>cl_block', 'eq', where['block'])
                         .filter('data->>cl_floor', 'eq', str(where['floor'])))
        return sorted((r for r in rows if (r.get('data') or {}).get('kind') == CUSTOM_KIND),
                      key=lambda r: r['data'].get('created_at') or '')

    def public_item(item_id, category, label, cell, custom=False):
        color = cell.get('color') or 'red'
        item = {'id': item_id, 'category': category, 'label': label, 'custom': custom, 'status': color,
                'completed_by': None, 'completed_at': None, 'completed_date': None}
        if color == 'green':
            last = next((e for e in reversed(cell.get('timeline') or []) if e.get('color') == 'green'), None)
            if last:
                item.update(completed_by=last.get('changed_by'), completed_at=last.get('at'),
                            completed_date=last.get('date'))
            else:
                item.update(completed_by=cell.get('updated_by'), completed_at=cell.get('updated_at'))
        return item

    def tick(cell, done):
        """Return the cell with the box ticked or cleared, or None if nothing changes.
        Same merge rules as the Work View; history, remarks and photos are kept."""
        current = cell.get('color') or 'red'
        if (current == 'green') == done:
            return None
        timeline = list(cell.get('timeline') or [])
        if done:
            color = 'green'
        else:   # go back to what it was before it was completed
            color = next((e.get('color') for e in reversed(timeline)
                          if e.get('color') in ('red', 'yellow', 'blue')), 'red')
        now = core['now_ist']()
        today = f"{now.day} {now.strftime('%b %Y')}"
        remarks = '\n'.join(line for line in (cell.get('remarks') or '').split('\n')
                            if not line.startswith(AUTO_REMARK_PREFIXES)).strip()
        if color in AUTO_REMARKS:
            remarks = '\n'.join(filter(None, [remarks, AUTO_REMARKS[color].format(today)]))
        timeline.append({'color': color, 'status_label': STATUS_LABELS[color], 'date': today,
                         'at': now.isoformat(), 'changed_by': me().get('email')})
        return {**cell, 'color': color, 'remarks': remarks, 'timeline': timeline,
                'updated_at': now.isoformat(), 'updated_by': me().get('email')}

    def add_to_site_updates(where, category, label, item_id, color):
        """List the tick in the Site Updates feed, when that feature's tables exist."""
        try:
            db().table('progress_updates').insert({
                'id': str(uuid.uuid4()), 'venture_id': where['venture_id'], 'block': where['block'],
                'floor': where['floor'], 'flat': where['flat'], 'item_id': item_id, 'category': category,
                'work_label': label, 'cell_id': cell_id(where, where['flat'], item_id), 'status': color,
                'status_changed': True, 'note': '', 'author_id': str(me()['id']), 'author': me().get('email'),
                'author_role': me().get('role'), 'client_ref': str(uuid.uuid4()),
                'created_at': core['now_ist']().isoformat()}).execute()
        except Exception as e:
            core['logger'].info(f'Checklist tick not added to Site Updates: {e}')

    # ---------------- routes ----------------

    def api(rule, methods=('GET',)):
        def decorator(f):
            def view():
                user = session.get('user')
                if not isinstance(user, dict) or not core['_is_user_active'](user.get('id')):
                    return jsonify({'error': 'Please sign in again'}), 401
                if user.get('role') not in ROLES:
                    return jsonify({'error': 'Forbidden'}), 403
                try:
                    return f()
                except Refused as e:
                    return jsonify({'error': str(e)}), e.status
                except Exception:
                    core['logger'].exception(f'Flat checklist error on {request.path}')
                    return jsonify({'error': 'Something went wrong. Please try again.'}), 500
            app.add_url_rule(rule, endpoint=f'checklist_{f.__name__}', view_func=view, methods=list(methods))
            return view
        return decorator

    def body():
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else {}

    @api('/api/flat-checklist')
    def floor_checklist():
        """Every flat of one floor with its own items and totals."""
        where = resolve_floor(request.args)
        added = add_missing_standard_areas(where)
        cats = flat_categories(where['data'])
        cells = read_cells([cell_id(where, flat, i['id'])
                            for flat in where['flats'] for items in cats.values() for i in items])
        custom = custom_rows(where)
        flats = []
        for flat in where['flats']:
            items = [public_item(i['id'], category, i.get('label', ''), cells.get(cell_id(where, flat, i['id']), {}))
                     for category, entries in cats.items() for i in entries]
            items += [public_item(r['id'], r['data'].get('category') or OTHER, r['data'].get('label', ''),
                                  r['data'], custom=True) for r in custom if r['data'].get('cl_flat') == flat]
            flats.append({'flat': flat, 'items': items})
        result = {'flats': flats, 'categories': list(cats)}
        if added:   # the page must pick these up before it next saves the project settings
            result['work_categories'] = where['data']['work_categories']
        return jsonify(result)

    @api('/api/flat-checklist/tick', methods=('POST',))
    def tick_item():
        data = body()
        where = resolve_flat(data)
        item_id, done = str(data.get('item_id') or ''), data.get('done')
        if not isinstance(done, bool):
            raise Refused('Say whether the work is done')
        found = next(((category, i) for category, entries in flat_categories(where['data']).items()
                      for i in entries if i['id'] == item_id), None)
        if found:
            category, label = found[0], found[1].get('label', '')
            row_id = cell_id(where, where['flat'], item_id)
            cell = read_cells([row_id]).get(row_id, {})
        else:
            row = next((r for r in custom_rows(where)
                        if r['id'] == item_id and r['data'].get('cl_flat') == where['flat']), None)
            if not row:
                raise Refused('That work item is not on this flat', 404)
            row_id, cell = row['id'], row['data']
            category, label = cell.get('category') or OTHER, cell.get('label', '')
        updated = tick(cell, done)
        if updated is None:   # already in that state: keep the original name and time
            return jsonify({'item': public_item(item_id, category, label, cell, custom=not found),
                            'cell_id': row_id, 'cell': None})
        if found:
            updated.update(venture_id=where['venture_id'], block=where['block'], floor=str(where['floor']))
        db().table('cell_data').upsert({'id': row_id, 'data': updated}, on_conflict='id').execute()
        if found:
            add_to_site_updates(where, category, label, item_id, updated['color'])
        return jsonify({'item': public_item(item_id, category, label, updated, custom=not found),
                        'cell_id': row_id, 'cell': updated if found else None})

    @api('/api/flat-checklist/items', methods=('POST',))
    def add_item():
        data = body()
        where = resolve_flat(data)
        label = ' '.join(str(data.get('label') or '').split())[:80]
        if not label:
            raise Refused('Enter the work to be done')
        cats = flat_categories(where['data'])
        category = str(data.get('category') or OTHER)
        if category != OTHER and category not in cats:
            raise Refused('Unknown category')
        mine = [r['data'] for r in custom_rows(where) if r['data'].get('cl_flat') == where['flat']]
        other_name = ' '.join(str(data.get('other_name') or '').split())[:40]
        if category == OTHER and other_name:   # reuse a heading this flat already has, whatever its capitals
            headings = list(cats) + [OTHER] + [c.get('category') for c in mine]
            category = next((h for h in headings if h and h.lower() == other_name.lower()), other_name)
        existing = [i.get('label', '') for i in cats.get(category, [])]
        existing += [c.get('label', '') for c in mine if c.get('category') == category]
        if label.lower() in (e.lower() for e in existing):
            raise Refused('That work item is already on this checklist', 409)
        row_id = f'flatcustom_{uuid.uuid4().hex}'
        now = core['now_ist']().isoformat()
        cell = {'kind': CUSTOM_KIND, 'cl_venture': where['venture_id'], 'cl_block': where['block'],
                'cl_floor': str(where['floor']), 'cl_flat': where['flat'], 'category': category, 'label': label,
                'color': 'red', 'remarks': '', 'timeline': [], 'created_by': me().get('email'), 'created_at': now,
                'updated_by': me().get('email'), 'updated_at': now}
        db().table('cell_data').upsert({'id': row_id, 'data': cell}, on_conflict='id').execute()
        return jsonify({'item': public_item(row_id, category, label, cell, custom=True)})
