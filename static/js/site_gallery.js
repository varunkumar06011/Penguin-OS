/* Site Updates > Photos: daily project photos, and the manager's choice of what the website shows.
   Loaded by site.html after site.js; site.js calls window.SiteGallery.render(). */
(function () {
'use strict';
const { h, t, api, query, toast, shrink, newRef } = window.PP;
const BASE = '/api/progress/gallery';
const MAX_FILES = 30;

const state = {
    venture: '', category: '', note: '', publish: false, files: [], sending: false,
    filters: { venture_id: '', from: '', to: '', status: '' }
};
let info = null;       // gallery bootstrap
let token = 0;         // drops results of a screen that has been replaced
let polls = 0;

const STATUS_TEXT = { private: 'Not public', pending: 'Waiting to send', syncing: 'Sending…', synced: 'On website', failed: 'Failed to send' };
const dateLabel = (iso) => new Date(`${iso}T00:00:00Z`).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });
const field = (label, control) => h('label', { class: 'field' }, t(label), control);
const option = (value, label) => h('option', { value }, label);

function select(options, value, onchange, name) {
    const node = h('select', { name, onchange: (e) => onchange(e.target.value) }, options.map(([v, l]) => option(v, l)));
    node.value = String(value);
    return node;
}

async function render(main, boot, seq) {
    const mine = ++token;
    try {
        info = await api(BASE + '/bootstrap');
    } catch (e) {
        // Never leave the previous tab's content under the Photos heading.
        if (mine === token) main.replaceChildren(h('p', { class: 'empty' }, e.message));
        return;
    }
    if (mine !== token) return;
    if (!info.ventures.length) { main.replaceChildren(h('p', { class: 'empty' }, t('No projects assigned to you. Ask your manager.'))); return; }
    if (!info.ventures.some((v) => v.id === state.venture)) state.venture = info.ventures[0]?.id || '';
    const venture = info.ventures.find((v) => v.id === state.venture);
    if (venture && !venture.categories.includes(state.category)) state.category = venture.categories[0];

    const strip = h('div', { class: 'gal-strip' });
    const sendBtn = h('button', { type: 'button', class: 'pp-btn pp-primary gal-send', onclick: () => send(paint, reloadList) });
    const paint = () => {
        strip.replaceChildren(...state.files.map((f) => h('div', { class: `gal-thumb ${f.status}` },
            h('img', { src: f.preview, alt: '' }),
            f.status === 'sending' && h('span', { class: 'gal-badge' }, '…'),
            f.status === 'error' && h('span', { class: 'gal-badge err', title: f.error }, '!'),
            !state.sending && h('button', { type: 'button', class: 'gal-x', 'aria-label': t('Delete'), onclick: () => remove(f, paint) }, '×'))));
        const waiting = state.files.length;
        sendBtn.hidden = !waiting;
        sendBtn.disabled = state.sending;
        sendBtn.textContent = state.sending ? t('Sending…') : `${t('Upload')} ${waiting} ${t('photos')}`;
    };

    const camera = h('input', { type: 'file', accept: 'image/*', capture: 'environment', hidden: true, onchange: (e) => add(e, paint) });
    const library = h('input', { type: 'file', accept: 'image/*', multiple: true, hidden: true, onchange: (e) => add(e, paint) });
    const noteBox = h('textarea', {
        name: 'note', rows: 2, maxlength: 500, placeholder: t('Work description (optional)'),
        oninput: (e) => { state.note = e.target.value; }
    });
    noteBox.value = state.note;

    const upload = h('section', { class: 'gal-box' },
        h('div', { class: 'selectors' },
            field('Project', select(info.ventures.map((v) => [v.id, v.name]), state.venture, (x) => { state.venture = x; render(main, boot, seq); }, 'g-project')),
            field('Category', select((venture?.categories || []).map((c) => [c, c === info.general ? t(c) : window.PP.categoryName(c)]), state.category, (x) => { state.category = x; }, 'g-category'))),
        field('Description', noteBox),
        h('p', { class: 'pp-muted' }, t('If a manager approves this photo for the website, the description is shown with it. Do not write private details.')),
        h('div', { class: 'pp-row gal-pick' },
            h('button', { type: 'button', class: 'pp-btn', onclick: () => camera.click() }, '📷 ' + t('Take photo')),
            h('button', { type: 'button', class: 'pp-btn', onclick: () => library.click() }, '🖼 ' + t('From gallery')), camera, library),
        info.is_manager && h('label', { class: 'gal-check' },
            h('input', { type: 'checkbox', checked: state.publish, onchange: (e) => { state.publish = e.target.checked; } }),
            t('Also show these on the website')),
        strip, sendBtn);

    const list = h('div', { class: 'gal-list' });
    const more = h('button', { type: 'button', class: 'pp-btn more', hidden: true }, t('Load more'));
    const banner = h('div', {});
    let offset = 0;

    const loadList = async (append) => {
        const mineList = token;
        if (!append) offset = 0;
        try {
            const page = await api(`${BASE}/photos?` + query({ ...state.filters, offset }));
            if (mineList !== token) return;
            if (!append) list.replaceChildren();
            drawGroups(list, page.items, reloadList, append);
            offset += page.items.length;
            more.hidden = !page.has_more;
            if (!offset) list.replaceChildren(h('p', { class: 'empty' }, t('No photos yet')));
            if (page.items.some((p) => ['pending', 'syncing'].includes(p.sync_status)) && info.configured && polls < 6) {
                polls += 1;
                setTimeout(() => { if (mineList === token) reloadList(true); }, 4000);
            }
        } catch (e) { toast(e.message, true); }
    };
    const reloadList = async (quiet) => {
        if (!quiet) polls = 0;
        if (info.is_manager) { try { info = { ...info, ...(await api(BASE + '/bootstrap')) }; drawBanner(); } catch (e) { /* keep the old numbers */ } }
        await loadList(false);
    };
    more.addEventListener('click', () => loadList(true));

    const drawBanner = () => {
        const s = info.summary || {};
        banner.replaceChildren(...[
            info.is_manager && !info.configured && h('p', { class: 'gal-note warn' }, t('Website sync is not set up on the server yet. Approved photos wait here until it is.')),
            info.is_manager && s.review ? h('p', { class: 'gal-note' }, `${s.review} ${t('photos are waiting for your approval.')}`) : null,
            info.is_manager && s.failed ? h('div', { class: 'gal-note warn' }, `${s.failed} ${t('photos could not be sent to the website.')} `,
                h('button', { type: 'button', class: 'pp-btn', onclick: async () => { try { await api(BASE + '/retry', {}); toast(t('Retrying…')); reloadList(); } catch (e) { toast(e.message, true); } } }, t('Retry all'))) : null
        ].filter(Boolean));
    };

    const f = state.filters;
    const set = (key) => (value) => { f[key] = value; reloadList(); };
    const date = (key) => { const n = h('input', { type: 'date', name: 'g-' + key, onchange: (e) => set(key)(e.target.value) }); n.value = f[key]; return n; };
    const statuses = info.is_manager
        ? [['', t('All')], ['review', t('Waiting for approval')], ['public', t('Shown on website')], ['failed', t('Failed to send')]] : null;
    const bar = h('div', { class: 'filters' },
        field('Project', select([['', t('All')]].concat(info.ventures.map((v) => [v.id, v.name])), f.venture_id, set('venture_id'), 'gf-project')),
        field('From date', date('from')), field('To date', date('to')),
        statuses && field('Status', select(statuses, f.status, set('status'), 'gf-status')));
    const approveAll = info.is_manager && h('button', {
        type: 'button', class: 'pp-btn', onclick: async () => {
            const ids = [...list.querySelectorAll('[data-review="1"]')].map((n) => n.dataset.id);
            if (!ids.length) return toast(t('Nothing waiting for approval here'));
            if (!window.confirm(`${t('Show')} ${ids.length} ${t('photos on the website?')}`)) return;
            try { await api(BASE + '/photos/bulk', { ids, public: true }); toast(t('Approved')); reloadList(); } catch (e) { toast(e.message, true); }
        }
    }, t('Approve all shown'));

    main.replaceChildren(upload, h('h2', {}, t('Photos')), banner, bar, approveAll || '', list, more);
    paint();
    drawBanner();
    await loadList(false);
}

/* ---------------- choosing and sending ---------------- */
function add(event, paint) {
    const chosen = [...event.target.files];
    event.target.value = '';
    const room = Math.max(0, MAX_FILES - state.files.length);
    chosen.slice(0, room).forEach((file) => {
        state.files.push({ file, ref: newRef(), preview: URL.createObjectURL(file), status: 'ready', error: '' });
    });
    if (chosen.length > room) toast(`${MAX_FILES} ${t('photos at a time')}`, true);
    paint();
}

function remove(item, paint) {
    URL.revokeObjectURL(item.preview);
    state.files = state.files.filter((f) => f !== item);
    paint();
}

async function send(paint, reload) {
    if (state.sending || !state.files.length) return;
    state.sending = true;
    let sent = 0;
    for (const item of [...state.files]) {
        item.status = 'sending';
        paint();
        try {
            const form = new FormData();
            form.append('photo', await shrink(item.file), 'photo.jpg');
            form.append('venture_id', state.venture);
            form.append('category', state.category);
            form.append('note', state.note);
            form.append('client_ref', item.ref);      // same id on a resend, so a retry never doubles the photo
            if (state.publish) form.append('publish', '1');
            await api(BASE + '/photos', form);
            URL.revokeObjectURL(item.preview);
            state.files = state.files.filter((f) => f !== item);
            sent += 1;
        } catch (e) {
            item.status = 'error';
            item.error = e.message;
        }
    }
    state.sending = false;
    if (!state.files.length) state.note = '';
    paint();
    if (sent) toast(`${sent} ${t('photos uploaded')}`);
    if (state.files.length) toast(t('Some photos did not upload. Tap Upload to try again.'), true);
    const box = document.querySelector('textarea[name=note]');
    if (box && !state.files.length) box.value = '';
    reload();
}

/* ---------------- the photo list ---------------- */
function drawGroups(list, items, reload, append) {
    items.forEach((p) => {
        const key = p.photo_date;
        let group = [...list.querySelectorAll('.gal-day')].find((n) => n.dataset.date === key);
        if (!group) {
            group = h('section', { class: 'gal-day', 'data-date': key },
                h('h3', {}, `${p.day_name}, ${dateLabel(key)}`), h('div', { class: 'gal-grid' }));
            list.appendChild(group);
        }
        group.querySelector('.gal-grid').appendChild(photoCard(p, reload));
    });
}

function photoCard(p, reload) {
    const act = (fn) => async () => { try { await fn(); await reload(); } catch (e) { toast(e.message, true); } };
    const status = h('span', { class: `gal-status s-${p.sync_status}${p.is_public ? ' pub' : ''}` }, t(STATUS_TEXT[p.sync_status] || p.sync_status));
    const box = h('article', { class: 'gal-card', 'data-id': p.id, 'data-review': !p.is_public ? '1' : '0' },
        h('img', { src: p.thumb, alt: '', loading: 'lazy', onclick: () => window.PP.lightbox(p.url || p.thumb) }),
        h('div', { class: 'gal-meta' },
            h('strong', {}, p.photo_time + ' IST'),
            h('span', { class: 'pp-muted' }, `${p.project_name} · ${p.category === info.general ? t(p.category) : window.PP.categoryName(p.category)}`),
            p.note && h('p', {}, p.note),
            h('span', { class: 'pp-muted' }, p.uploaded_by_name || p.uploaded_by)));
    if (!info.is_manager) { box.querySelector('.gal-meta').appendChild(status); return box; }
    box.querySelector('.gal-meta').appendChild(status);
    if (p.sync_status === 'failed' && p.sync_error) box.querySelector('.gal-meta').appendChild(h('span', { class: 'gal-err' }, p.sync_error));
    box.appendChild(h('div', { class: 'pp-row gal-actions' },
        h('button', {
            type: 'button', class: 'pp-btn' + (p.is_public ? '' : ' pp-primary'),
            onclick: act(() => api(`${BASE}/photos/${p.id}/visibility`, { public: !p.is_public }))
        }, p.is_public ? t('Hide from website') : t('Show on website')),
        ['failed', 'pending'].includes(p.sync_status) && h('button', { type: 'button', class: 'pp-btn', onclick: act(() => api(`${BASE}/photos/${p.id}/retry`, {})) }, t('Retry')),
        h('button', {
            type: 'button', class: 'pp-btn', onclick: act(async () => {
                const next = window.prompt(t('Description shown with the photo'), p.note || '');
                if (next !== null) await api(`${BASE}/photos/${p.id}/note`, { note: next });
            })
        }, t('Edit description'))));
    return box;
}

window.SiteGallery = { render };
})();
