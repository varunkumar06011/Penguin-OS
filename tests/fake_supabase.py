"""In-memory stand-in for the parts of supabase-py the app uses, plus demo data.

Lets the worker-to-manager workflow run without touching a real database.
"""
import copy
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Result:
    def __init__(self, data):
        self.data = data
        self.count = len(data) if isinstance(data, list) else None


def _value(row, column):
    if '->>' in column:
        outer, inner = column.split('->>')
        value = (row.get(outer) or {}).get(inner)
        return None if value is None else str(value)
    return row.get(column)


def _same(a, b):
    return a == b or (a is not None and b is not None and str(a) == str(b))


class Query:
    def __init__(self, db, table):
        self.db, self.rows = db, db.tables.setdefault(table, [])
        self.filters, self.orders, self.window = [], [], None
        self.action, self.payload = 'select', None

    def select(self, *a, **k):
        return self

    def insert(self, payload):
        self.action, self.payload = 'insert', payload
        return self

    def upsert(self, payload, on_conflict='id'):
        self.action, self.payload = 'upsert', payload
        return self

    def update(self, payload):
        self.action, self.payload = 'update', payload
        return self

    def delete(self):
        self.action = 'delete'
        return self

    def _where(self, fn):
        self.filters.append(fn)
        return self

    def eq(self, c, v):
        return self._where(lambda r: _same(_value(r, c), v))

    def filter(self, c, op, v):
        assert op == 'eq'
        return self.eq(c, v)

    def ilike(self, c, v):
        return self._where(lambda r: str(_value(r, c)).lower() == v.lower())

    def in_(self, c, values):
        wanted = {str(v) for v in values}
        return self._where(lambda r: str(_value(r, c)) in wanted)

    def is_(self, c, v):
        return self._where(lambda r: _value(r, c) is None)

    def gte(self, c, v):
        return self._where(lambda r: str(_value(r, c)) >= v)

    def lt(self, c, v):
        return self._where(lambda r: str(_value(r, c)) < v)

    def or_(self, expr):
        def matches(r):
            for part in expr.split(','):
                column, op, value = part.split('.', 2)
                actual = _value(r, column)
                if (op == 'is' and actual is None) or (op == 'eq' and _same(actual, value)):
                    return True
            return False
        return self._where(matches)

    def order(self, c, desc=False):
        self.orders.append((c, desc))
        return self

    def range(self, start, end):
        self.window = (start, end + 1)
        return self

    def limit(self, n):
        return self.range(0, n - 1)

    def execute(self):
        if self.action in ('insert', 'upsert'):
            items = self.payload if isinstance(self.payload, list) else [self.payload]
            for item in items:
                item = copy.deepcopy(item)
                old = next((r for r in self.rows if 'id' in item and r.get('id') == item['id']), None)
                if old is not None and self.action == 'upsert':
                    old.update(item)
                else:
                    self.rows.append(item)
            return Result(copy.deepcopy(items))
        found = [r for r in self.rows if all(f(r) for f in self.filters)]
        if self.action == 'update':
            for r in found:
                r.update(copy.deepcopy(self.payload))
        elif self.action == 'delete':
            for r in found:
                self.rows.remove(r)
        for column, desc in reversed(self.orders):
            found.sort(key=lambda r: str(r.get(column) or ''), reverse=desc)
        if self.window:
            found = found[slice(*self.window)]
        return Result(copy.deepcopy(found))


class Bucket:
    def __init__(self, files):
        self.files = files

    def upload(self, path, data, options=None):
        self.files[path] = data

    def download(self, path):
        return self.files[path]

    def create_signed_url(self, path, expires):
        return {'signedURL': '/static/_test_photos/' + path}


class Storage:
    def __init__(self):
        self.files, self.buckets = {}, []

    def list_buckets(self):
        return self.buckets

    def create_bucket(self, name, _name, options):
        self.buckets.append({'name': name, **options})

    def from_(self, name):
        return Bucket(self.files)


class FakeSupabase:
    def __init__(self, tables):
        self.tables, self.storage, self.rpc_calls = tables, Storage(), []

    def table(self, name):
        return Query(self, name)

    def rpc(self, name, params):
        self.rpc_calls.append((name, params))
        if name == 'record_cell_usage':
            self.table('cell_material_usage').insert({
                'id': f'u{len(self.rpc_calls)}', 'cell_id': params['p_cell_id'], 'material_id': params['p_material_id'],
                'qty_used': params['p_qty_used'], 'qty_wasted': params['p_qty_wasted'],
                'entry_date': params['p_entry_date']}).execute()
        return types.SimpleNamespace(execute=lambda: Result({'success': True}))


PASSWORD = 'test-password'


def seed():
    from werkzeug.security import generate_password_hash
    pw = generate_password_hash(PASSWORD, method='pbkdf2:sha256:1000')

    names = {'w1': 'Ravi Kumar', 'w2': 'Suresh Babu', 'm1': 'Nagarjuna', 'm2': 'Kawshal', 'a1': 'Site Admin', 's1': 'Prasad'}

    def user(uid, email, role, org='org1'):
        return {'full_name': names.get(uid, ''), 'id': uid, 'email': email, 'role': role, 'org_id': org, 'active': True, 'password_hash': pw}

    def venture(vid, name, org='org1'):
        return {'id': vid, 'name': name, 'org_id': org,
                'data': {'id': vid, 'name': name, 'blocks': [{'id': 'A', 'name': 'Block A', 'floors': 5, 'flats_per_floor': 6}]}}

    legacy = 'gate_A_floor1_101_item_civil_work_lintel_1'
    return FakeSupabase({
        'users': [user('w1', 'ravi.worker', 'worker'), user('w2', 'suresh.worker', 'worker'),
                  user('m1', 'nagarjuna', 'manager'), user('m2', 'kawshal', 'manager'),
                  user('a1', 'boss', 'admin'), user('s1', 'supervisor1', 'supervisor'),
                  user('x1', 'outsider', 'manager', org='org2')],
        'ventures': [venture('gate', 'Gateway'), venture('lake', 'Lake View'), venture('other', 'Other Org', 'org2')],
        'user_ventures': [{'user_id': 'w1', 'venture_id': 'gate'}, {'user_id': 'w2', 'venture_id': 'lake'}],
        'cell_data': [{'id': legacy, 'data': {
            'color': 'yellow', 'venture_id': 'gate', 'block': 'A', 'floor': '1', 'remarks': 'Old note',
            'timeline': [{'color': 'yellow', 'status_label': 'In progress', 'date': '1 Jun 2026', 'changed_by': 'supervisor1'}],
            'updated_at': '2026-06-01T10:00:00.000Z', 'updated_by': 'supervisor1'}}],
        'materials': [{'id': 'mat1', 'name': 'Cement', 'unit': 'bag', 'venture_id': None}],
    })


def load_app():
    """Import app.py wired to a fresh fake database. Returns (app_module, db)."""
    os.environ.update(DEV_MODE='1', SUPABASE_URL='', SUPABASE_SERVICE_KEY='', SUPABASE_ANON_KEY='', DATABASE_URL='')
    stub = types.ModuleType('supabase')
    stub.create_client, stub.Client = (lambda *a: None), object
    sys.modules['supabase'] = stub
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    import app as app_module
    app_module.supabase = seed()
    app_module._active_cache.clear()
    return app_module, app_module.supabase
