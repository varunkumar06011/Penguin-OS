"""V Grand restaurant "Scan - Scratch - Win" campaign. Public, no app login.

    /scratch         customer page (this is what the poster QR opens)
    /scratch/staff   counter staff: check a code, mark it used, export contacts

Data is one table, vg_scratch_rewards (migrations/manual/036). Nothing else in
the app is read or written.

Environment:
    VG_STAFF_PIN      staff page password, 8+ characters. Unset = staff page closed.
    VG_CAMPAIGN_DATE  the single day the campaign runs, IST (default 2026-12-25)
"""
import csv
import hmac
import io
import os
import re
import secrets
import time
from datetime import date

from flask import Response, jsonify, render_template, request, session
from itsdangerous import BadSignature, Signer

TABLE = 'vg_scratch_rewards'
COOKIE = 'vg_device'
REWARDS = {
    'off10':    ('10% OFF', 'on your total bill'),
    'off5':     ('5% OFF', 'on your total bill'),
    'mocktail': ('FREE MOCKTAIL', 'one mocktail on us'),
    'dessert':  ('FREE DESSERT', 'one dessert on us'),
    'sundae':   ('FREE SUNDAE COMBO', 'one sundae combo on us'),
    'biryani':  ('FREE DUM BIRYANI', 'one dum biryani on us'),
    'thumsup':  ('FREE THUMS UP', 'one Thums Up on us'),
    'family15': ('15% OFF', 'on your family visit'),
}


def register(app, core):
    """`core` is app.py's globals(); read lazily so the live client is used."""
    failed_pins = {}

    def db():
        return core['supabase']

    def campaign_day():
        return date.fromisoformat(os.environ.get('VG_CAMPAIGN_DATE') or '2026-12-25')

    def phase():
        today, day = core['now_ist']().date(), campaign_day()
        return 'before' if today < day else 'live' if today == day else 'over'

    def signer():
        return Signer(app.secret_key, salt='vg-scratch-device')

    def device_id():
        """The phone's id: from its cookie, or its saved copy if cookies were cleared."""
        for token in (request.cookies.get(COOKIE), request.headers.get('X-VG-Device')):
            if token:
                try:
                    return signer().unsign(token).decode()
                except BadSignature:
                    pass
        return None

    def row_for(device):
        rows = db().table(TABLE).select('*').eq('device_id', device).execute().data if device else []
        return rows[0] if rows else None

    def view(device, row):
        out = {'phase': phase(), 'date': campaign_day().strftime('%d %b %Y'), 'step': 'scratch'}
        if row:
            title, detail = REWARDS[row['kind']]
            out.update(step='contact', title=title, detail=detail)
            if row.get('claimed_at'):
                out.update(step='claimed', code=row['code'], name=row['name'],
                           phone='XXXXXX' + row['phone'][-4:], used=bool(row.get('redeemed_at')))
        token = signer().sign(device).decode()
        out['device'] = token
        response = jsonify(out)
        response.set_cookie(COOKIE, token, max_age=90 * 86400, httponly=True, samesite='Lax',
                            secure=app.config.get('SESSION_COOKIE_SECURE', True))
        response.headers['Cache-Control'] = 'no-store'
        return response

    def refuse(message, status=400):
        return jsonify({'error': message}), status

    @app.before_request
    def _vg_needs_database():
        if request.path.startswith('/api/scratch/') and not db():
            return refuse('Service is not available right now. Please ask our staff.', 503)

    # ---------------- customer ----------------

    @app.route('/scratch')
    def vg_scratch_page():
        return render_template('scratch.html')

    @app.route('/api/scratch/state')
    def vg_scratch_state():
        device = device_id()
        return view(device or secrets.token_hex(16), row_for(device))

    @app.route('/api/scratch/reveal', methods=['POST'])
    def vg_scratch_reveal():
        device = device_id()
        if not device:
            return refuse('Please reload the page')
        row = row_for(device)
        if not row:
            if phase() != 'live':
                return refuse('The offer is open only on ' + campaign_day().strftime('%d %b'), 403)
            rows = db().rpc('vg_scratch_reserve', {'p_device': device}).execute().data
            if not rows:
                return refuse('All 100 rewards have been taken. Thank you for celebrating with us!', 409)
            row = rows[0]
        return view(device, row)

    @app.route('/api/scratch/claim', methods=['POST'])
    def vg_scratch_claim():
        device = device_id()
        row = row_for(device)
        if not row:
            return refuse('Your scratch card expired. Please reload and scratch again.', 409)
        if not row.get('claimed_at'):
            if phase() != 'live':
                return refuse('This offer has closed', 403)
            body = request.get_json(silent=True) or {}
            name = ' '.join(str(body.get('name') or '').split())[:60]
            phone = re.sub(r'[\s\-()]', '', str(body.get('phone') or ''))
            phone = re.sub(r'^(\+?91|0)(?=[6-9]\d{9}$)', '', phone)
            if len(name) < 2:
                return refuse('Please enter your name')
            if not re.fullmatch(r'[6-9][0-9]{9}', phone):
                return refuse('Please enter a valid 10-digit mobile number')
            result = db().rpc('vg_scratch_claim', {'p_device': device, 'p_name': name, 'p_phone': phone}).execute().data
            if result == 'phone_used':
                return refuse('This mobile number has already claimed a reward', 409)
            if result != 'ok':
                return refuse('Please reload and try again', 409)
            row = row_for(device)
        return view(device, row)

    # ---------------- staff ----------------

    def claimed_rows():
        rows = db().table(TABLE).select('*').order('claimed_at', desc=True).execute().data or []
        return [r for r in rows if r.get('claimed_at')]

    @app.route('/scratch/staff')
    def vg_staff_page():
        return render_template('scratch_staff.html')

    @app.route('/api/scratch/staff/login', methods=['POST'])
    def vg_staff_login():
        pin = os.environ.get('VG_STAFF_PIN') or ''
        if len(pin) < 8:
            return refuse('Set VG_STAFF_PIN (8+ characters) on the server first', 503)
        ip, now = core['get_client_ip'](), time.time()
        recent = [t for t in failed_pins.get(ip, []) if now - t < 600]
        if len(recent) >= 8:
            return refuse('Too many wrong tries. Wait 10 minutes.', 429)
        given = str((request.get_json(silent=True) or {}).get('pin') or '')
        if not hmac.compare_digest(given.encode(), pin.encode()):
            failed_pins[ip] = recent + [now]
            return refuse('Wrong PIN', 401)
        session['vg_staff'] = True
        return jsonify({'ok': True})

    @app.route('/api/scratch/staff/list')
    def vg_staff_list():
        if not session.get('vg_staff'):
            return refuse('Please log in', 401)
        rows = claimed_rows()
        return jsonify({
            'claimed': len(rows),
            'used': sum(1 for r in rows if r.get('redeemed_at')),
            'rows': [{'code': r['code'], 'name': r['name'], 'phone': r['phone'],
                      'reward': ' '.join(REWARDS[r['kind']]), 'used': bool(r.get('redeemed_at'))} for r in rows],
        })

    @app.route('/api/scratch/staff/redeem', methods=['POST'])
    def vg_staff_redeem():
        if not session.get('vg_staff'):
            return refuse('Please log in', 401)
        code = str((request.get_json(silent=True) or {}).get('code') or '').upper()
        done = db().table(TABLE).update({'redeemed_at': core['now_ist']().isoformat()}) \
            .eq('code', code).is_('redeemed_at', 'null').execute().data
        if not done:
            return refuse('Code not found or already used', 409)
        return jsonify({'ok': True})

    @app.route('/api/scratch/staff/export.csv')
    def vg_staff_export():
        if not session.get('vg_staff'):
            return refuse('Please log in', 401)
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(['Code', 'Name', 'Mobile', 'Reward', 'Claimed at', 'Used at'])
        for r in claimed_rows():
            name = r['name']
            if name[:1] in ('=', '+', '-', '@'):   # keep spreadsheets from running it as a formula
                name = "'" + name
            writer.writerow([r['code'], name, r['phone'], ' '.join(REWARDS[r['kind']]),
                             r['claimed_at'], r.get('redeemed_at') or ''])
        return Response(out.getvalue(), mimetype='text/csv',
                        headers={'Content-Disposition': 'attachment; filename=vgrand-rewards.csv'})
