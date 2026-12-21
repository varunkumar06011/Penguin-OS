/* Shared by the site page and the dashboard: language, API calls and the
   work-item detail panel. Everything lives under window.PP to avoid clashing
   with the dashboard's globals. */
(function () {
'use strict';

const TE = {
    'Yet to start': 'మొదలు కాలేదు', 'In progress': 'పని జరుగుతోంది', 'Patch work': 'ప్యాచ్ పని', 'Completed': 'పూర్తయింది',
    'Site Updates': 'సైట్ అప్‌డేట్స్', 'Add update': 'అప్‌డేట్ పంపండి', 'All updates': 'అన్ని అప్‌డేట్స్', 'Alerts': 'నోటిఫికేషన్లు', 'Progress': 'పురోగతి',
    'Project': 'ప్రాజెక్ట్', 'Block': 'బ్లాక్', 'Floor': 'అంతస్తు', 'Flat': 'ఫ్లాట్', 'Work': 'పని', 'Category': 'పని రకం', 'Status': 'స్థితి',
    'From date': 'ఏ తేదీ నుండి', 'To date': 'ఏ తేదీ వరకు', 'All': 'అన్నీ',
    '1. Choose floor': '1. అంతస్తు ఎంచుకోండి', '2. Choose flat': '2. ఫ్లాట్ ఎంచుకోండి', '3. Choose work': '3. పని ఎంచుకోండి',
    'Add new work': 'కొత్త పని చేర్చండి', 'Name of the new work': 'కొత్త పని పేరు', 'Add': 'చేర్చు', 'Cancel': 'రద్దు',
    'Take photo': 'ఫోటో తీయండి', 'From gallery': 'గ్యాలరీ నుండి', 'Note (optional)': 'గమనిక (ఐచ్ఛికం)', 'Send update': 'అప్‌డేట్ పంపండి',
    'Sending…': 'పంపుతోంది…', 'Update sent': 'అప్‌డేట్ పంపబడింది', 'Choose a status, add a photo or write a note first': 'ముందుగా స్థితి ఎంచుకోండి, ఫోటో పెట్టండి లేదా గమనిక రాయండి',
    'Could not send. Check the network and tap Send again.': 'పంపలేకపోయాం. నెట్‌వర్క్ చూసి మళ్ళీ పంపండి.',
    'New status': 'కొత్త స్థితి', 'Current status': 'ప్రస్తుత స్థితి', 'Last updated': 'చివరిగా మార్చింది',
    'Photos and updates': 'ఫోటోలు, అప్‌డేట్స్', 'No updates yet': 'ఇంకా అప్‌డేట్స్ లేవు', 'Older photos': 'పాత ఫోటోలు',
    'Manager comments': 'మేనేజర్ కామెంట్స్', 'No comments yet': 'ఇంకా కామెంట్స్ లేవు', 'Write a comment or reply': 'కామెంట్ లేదా జవాబు రాయండి', 'Send': 'పంపు',
    'Comment on this': 'దీనిపై కామెంట్ చేయండి', 'Commenting on a photo': 'ఫోటోపై కామెంట్', 'Commenting on an update': 'అప్‌డేట్‌పై కామెంట్',
    'Material usage': 'సామగ్రి వాడకం', 'No usage logged': 'ఇంకా ఏమీ నమోదు కాలేదు', 'Material': 'సామగ్రి', 'Qty used': 'వాడినది', 'Wasted': 'వృథా', 'Reason (if wasted)': 'కారణం (వృథా అయితే)', 'Log usage': 'నమోదు చేయి',
    'History': 'చరిత్ర', 'No history yet': 'ఇంకా చరిత్ర లేదు', 'Close': 'మూసివేయి', 'Loading…': 'లోడ్ అవుతోంది…', 'Load more': 'మరిన్ని చూడండి',
    'Mark all read': 'అన్నీ చదివినట్లు', 'No notifications': 'నోటిఫికేషన్లు లేవు', 'commented': 'కామెంట్ చేశారు', 'replied': 'జవాబిచ్చారు', 'added photos': 'ఫోటోలు పంపారు',
    'photos': 'ఫోటోలు', 'comments': 'కామెంట్స్', 'Comments': 'కామెంట్స్', 'Add Comment': 'కామెంట్ చేర్చు', 'View All': 'అన్నీ చూడు',
    'All flats': 'అన్ని ఫ్లాట్లు', 'Edit': 'సవరించు', 'Delete': 'తొలగించు', 'Save': 'సేవ్', 'edited': 'సవరించారు', 'Reply': 'జవాబు', 'Write a comment': 'కామెంట్ రాయండి',
    'Comment deleted': 'కామెంట్ తొలగించబడింది', 'Delete this comment?': 'ఈ కామెంట్ తొలగించాలా?', 'Earlier remarks': 'పాత రిమార్కులు', 'No projects assigned to you. Ask your manager.': 'మీకు ఏ ప్రాజెక్ట్ కేటాయించలేదు. మీ మేనేజర్‌ను అడగండి.',
    'Photos': 'ఫోటోలు', 'Upload': 'అప్‌లోడ్', 'Description': 'వివరణ', 'Work description (optional)': 'పని వివరణ (ఐచ్ఛికం)', 'photos uploaded': 'ఫోటోలు అప్‌లోడ్ అయ్యాయి', 'No photos yet': 'ఇంకా ఫోటోలు లేవు',
    'Dashboard': 'డాష్‌బోర్డ్', 'Sign out': 'సైన్ అవుట్', 'Common area': 'కామన్ ఏరియా',
    'Civil Work': 'సివిల్ పని', 'Electrical & Plumbing': 'ఎలక్ట్రికల్ & ప్లంబింగ్', 'Ceiling': 'సీలింగ్', 'Painting': 'పెయింటింగ్', 'Flooring': 'ఫ్లోరింగ్', 'Corridors': 'కారిడార్లు', 'Elevation Work': 'ఎలివేషన్ పని',
    'Brick work': 'ఇటుక పని', 'Lintel': 'లింటెల్', 'Mesh': 'మెష్', 'Plaster': 'ప్లాస్టర్', 'Wiring': 'వైరింగ్', 'Electrical pipe': 'ఎలక్ట్రికల్ పైప్', 'Primer': 'ప్రైమర్', 'Tile Laying': 'టైల్స్ వేయడం', 'Tile Cutting': 'టైల్స్ కటింగ్', 'Lift': 'లిఫ్ట్', 'Cupboards': 'కప్‌బోర్డులు', 'Connections': 'కనెక్షన్లు'
};
const CATEGORY_NAMES = {
    'CIVIL WORK': 'Civil Work', 'ELECTRICAL & PLUMBING WORK': 'Electrical & Plumbing', 'POP CEILING': 'Ceiling',
    'PAINTING': 'Painting', 'FLOORING': 'Flooring', 'CORRIDORS': 'Corridors', 'ELEVATION WORK': 'Elevation Work'
};
const STATUSES = { red: 'Yet to start', yellow: 'In progress', blue: 'Patch work', green: 'Completed' };
const MANAGERS = ['admin', 'manager'];

let lang = 'en';
try { lang = localStorage.getItem('ppLang') || 'en'; } catch (e) { /* private mode */ }

const t = (s) => (lang === 'te' && TE[s]) || s;
const categoryName = (c) => t(CATEGORY_NAMES[c] || c);

/* Tiny DOM builder. Strings are always set as text, never parsed as HTML. */
function h(tag, attrs, ...children) {
    const node = document.createElement(tag);
    Object.entries(attrs || {}).forEach(([key, value]) => {
        if (value === null || value === undefined || value === false) return;
        if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
        else if (key === 'class') node.className = value;
        else node.setAttribute(key, value === true ? '' : value);
    });
    children.flat().forEach((c) => {
        if (c === null || c === undefined || c === false) return;
        node.appendChild(c instanceof Node ? c : document.createTextNode(String(c)));
    });
    return node;
}

async function api(path, data, method) {
    const opts = method === 'DELETE' ? { method } : data === undefined ? {} : data instanceof FormData
        ? { method: 'POST', body: data }
        : { method: method || 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) };
    const res = await fetch(path, opts);
    const json = await res.json().catch(() => ({}));
    if (res.status === 401) window.location.href = '/login';
    if (!res.ok) {
        const error = new Error(json.error || `HTTP ${res.status}`);
        error.status = res.status;
        throw error;
    }
    return json;
}

const query = (params) => new URLSearchParams(Object.entries(params).filter(([, v]) => v !== '' && v !== null && v !== undefined)).toString();

function when(value) {
    if (!value) return '';
    const d = new Date(value);
    if (isNaN(d)) return value;
    return d.toLocaleString(lang === 'te' ? 'te-IN' : 'en-IN',
        { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit' });
}

const chip = (color) => h('span', { class: `pp-chip pp-${color || 'red'}` }, t(STATUSES[color || 'red']));

function toast(message, isError) {
    const node = h('div', { class: 'pp-toast' + (isError ? ' pp-error' : ''), role: 'status' }, message);
    document.body.appendChild(node);
    setTimeout(() => node.remove(), 3500);
}

/* Shrink on the phone before uploading: faster on weak networks. */
function shrink(file) {
    return new Promise((resolve, reject) => {
        const url = URL.createObjectURL(file);
        const img = new Image();
        img.onload = () => {
            const scale = Math.min(1, 1600 / Math.max(img.width, img.height));
            const canvas = h('canvas', { width: Math.round(img.width * scale), height: Math.round(img.height * scale) });
            canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height);
            URL.revokeObjectURL(url);
            canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error('Could not read photo'))), 'image/jpeg', 0.8);
        };
        img.onerror = () => { URL.revokeObjectURL(url); reject(new Error(`${file.name}: not a supported photo`)); };
        img.src = url;
    });
}

const newRef = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 10);

function lightbox(src, onComment) {
    const box = h('div', { class: 'pp-lightbox', onclick: (e) => { if (e.target === box) box.remove(); } },
        h('img', { src, alt: '' }),
        h('div', { class: 'pp-row' },
            onComment && h('button', { class: 'pp-btn pp-primary', onclick: () => { box.remove(); onComment(); } }, t('Comment on this')),
            h('button', { class: 'pp-btn', onclick: () => box.remove() }, t('Close'))));
    document.body.appendChild(box);
}

/* ---------------- comments ---------------- */
const initials = (name) => String(name || '?').split(/[\s._@-]+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join('') || '?';
const flatLabel = (flat) => (flat === '*' ? t('All flats') : `${t('Flat')} ${flat}`);
const avatar = (name) => h('span', { class: 'pp-avatar', 'aria-hidden': 'true' }, initials(name));

/* One comment with author and time. Anyone can reply; only the writer can edit or delete. */
function commentCard(c, after, extra) {
    if (c.deleted) return h('div', { class: 'pp-comment pp-gone', 'data-id': c.id }, h('p', { class: 'pp-muted' }, t('Comment deleted')));
    const text = h('p', {}, c.body);
    const card = h('div', { class: 'pp-comment' + (MANAGERS.includes(c.author_role) ? ' pp-from-manager' : '') + (extra && extra.unread ? ' pp-is-unread' : ''), 'data-id': c.id },
        h('div', { class: 'pp-comment-head' }, avatar(c.author_name),
            h('div', {}, h('strong', {}, c.author_name), h('div', { class: 'pp-muted' }, when(c.created_at) + (c.edited_at ? ` · ${t('edited')}` : ''))),
            h('span', { class: 'pp-tag' }, flatLabel(c.flat))),
        extra && extra.image, text);
    const actions = h('div', { class: 'pp-row pp-actions' });
    const run = async (request) => {
        try { await request(); await after(); } catch (e) { toast(e.message, true); }
    };
    /* A small inline box used for both replying and editing. */
    const compose = (value, label, submit, replace) => {
        const box = h('textarea', { class: 'pp-reply', rows: 2, maxlength: 1000, placeholder: t('Write a comment or reply') });
        box.value = value;
        const save = h('button', {
            type: 'button', class: 'pp-btn pp-orange pp-save', onclick: async () => {
                if (!box.value.trim()) return;
                save.disabled = true;
                await run(() => submit(box.value));
                save.disabled = false;
            }
        }, t(label));
        const form = h('div', {}, box, h('div', { class: 'pp-row' }, save,
            h('button', { type: 'button', class: 'pp-btn', onclick: () => { if (replace) form.replaceWith(replace); else form.remove(); actions.hidden = false; } }, t('Cancel'))));
        if (replace) replace.replaceWith(form); else card.appendChild(form);
        actions.hidden = true;
        box.focus();
    };
    actions.appendChild(h('button', {
        type: 'button', class: 'pp-link pp-reply-btn',
        onclick: () => compose('', 'Reply', (body) => api(`/api/progress/comments/${c.id}/replies`, { body }))
    }, t('Reply')));
    if (c.can_edit) {
        actions.appendChild(h('button', {
            type: 'button', class: 'pp-link pp-edit',
            onclick: () => compose(c.body, 'Save', (body) => api(`/api/progress/comments/${c.id}`, { body }, 'PUT'), text)
        }, t('Edit')));
        actions.appendChild(h('button', {
            type: 'button', class: 'pp-link pp-delete', onclick: () => {
                if (window.confirm(t('Delete this comment?'))) run(() => api(`/api/progress/comments/${c.id}`, undefined, 'DELETE'));
            }
        }, t('Delete')));
    }
    card.appendChild(actions);
    return card;
}

/* Conversations: each comment followed by its replies, oldest reply first. */
function commentList(comments, after, extraOf) {
    const ids = new Set(comments.map((c) => c.id));
    const isReply = (c) => c.parent_id && ids.has(c.parent_id);
    return comments.filter((c) => !isReply(c)).map((top) => {
        const replies = comments.filter((c) => isReply(c) && c.parent_id === top.id)
            .sort((a, b) => a.created_at.localeCompare(b.created_at));
        return h('div', { class: 'pp-thread' }, commentCard(top, after, extraOf && extraOf(top)),
            replies.length ? h('div', { class: 'pp-replies' }, replies.map((r) => commentCard(r, after, extraOf && extraOf(r)))) : null);
    });
}

/* Compact view of a work item's comments for the Comments column. */
function commentSummary({ comments, unread, canAdd, onView, onAdd }) {
    const latest = comments[comments.length - 1];
    return h('div', { class: 'pp-cm' + (unread ? ' pp-is-unread' : '') },
        latest && h('button', { type: 'button', class: 'pp-cm-latest', onclick: onView },
            avatar(latest.author_name),
            h('span', { class: 'pp-cm-main' },
                h('span', { class: 'pp-cm-who' }, h('strong', {}, latest.author_name), unread ? h('i', {}, String(unread)) : null),
                h('span', { class: 'pp-cm-text' }, latest.body),
                h('span', { class: 'pp-muted' }, `${when(latest.created_at)} · ${flatLabel(latest.flat)}`))),
        h('span', { class: 'pp-cm-actions' },
            canAdd && h('button', { type: 'button', class: 'pp-cm-add', onclick: onAdd }, `+ ${t('Add Comment')}`),
            comments.length > 0 && h('button', { type: 'button', class: 'pp-link pp-cm-all', onclick: onView }, `${t('View All')} (${comments.length})`)));
}

/* Side panel: complete comment history of one work item on one floor. */
async function openThread(target, opts = {}) {
    mount(target, opts, 'thread');
    await reload();
    if (current && opts.add) current.body.querySelector('.pp-reply')?.focus();
}

function renderThread() {
    const { data, body, title, opts } = current;
    const { target } = data;
    title.replaceChildren(h('h3', {}, t(target.work_label)),
        h('div', { class: 'pp-muted' }, `${t('Comments')} · ${categoryName(target.category)} · ${t('Block')} ${target.block} · ${t('Floor')} ${target.floor}`));
    const after = async () => { await reload(); await changed({}); };
    const select = h('select', { class: 'pp-flat-select', 'aria-label': t('Flat') },
        h('option', { value: '*' }, t('All flats')), data.flats.map((f) => h('option', { value: f }, flatLabel(f))));
    select.value = opts.flat || '*';
    const text = h('textarea', { class: 'pp-reply', rows: 3, maxlength: 1000, placeholder: t('Write a comment') });
    const send = h('button', {
        type: 'button', class: 'pp-btn pp-orange pp-send-comment', onclick: async () => {
            if (!text.value.trim()) return;
            send.disabled = true;
            try {
                await api('/api/progress/comments', { ...target, flat: select.value, body: text.value });
                await after();
            } catch (e) { toast(e.message, true); send.disabled = false; }
        }
    }, t('Add Comment'));
    body.replaceChildren(
        h('section', { class: 'pp-section' }, select, text, send),
        h('section', { class: 'pp-section pp-comments' }, h('h4', {}, `${t('Comments')} (${data.comments.filter((c) => !c.deleted).length})`),
            data.comments.length ? commentList(data.comments, after, (c) => ({ unread: current.unread.has(c.id) }))
                : h('p', { class: 'pp-muted' }, t('No comments yet'))));
    if (data.remarks.length) {
        body.appendChild(h('section', { class: 'pp-section pp-remarks-old' }, h('h4', {}, t('Earlier remarks')),
            data.remarks.map((r) => h('div', { class: 'pp-line' }, h('strong', {}, flatLabel(r.flat)), h('div', { class: 'pp-remarks' }, r.text),
                h('div', { class: 'pp-photos' }, r.photos.map((src) => h('img', { src, alt: '', onclick: () => lightbox(src) })))))));
    }
}

function openNotification(n, opts = {}) {
    if (n.flat === '*') return openThread({ venture_id: n.venture_id, block: n.block, floor: n.floor, item_id: n.item_id }, opts);
    return open(targetOf(n), { ...opts, scrollTo: 'comments' });
}

/* ---------------- detail panel ---------------- */
let current = null;

function close() {
    if (!current) return;
    current.root.remove();
    document.body.classList.remove('pp-locked');
    const done = current.opts.onClose;
    current = null;
    if (done) done();
}

function mount(target, opts, kind) {
    close();
    const body = h('div', { class: 'pp-panel-body' }, h('p', { class: 'pp-muted' }, t('Loading…')));
    const title = h('div', { class: 'pp-title' });
    const root = h('div', { class: 'pp-overlay show modal', onclick: (e) => { if (e.target === root) close(); } },
        h('div', { class: 'pp-panel', role: 'dialog', 'aria-modal': 'true' },
            h('div', { class: 'pp-panel-head' }, title, h('button', { class: 'pp-x', 'aria-label': t('Close'), onclick: close }, '×')),
            body));
    document.body.appendChild(root);
    document.body.classList.add('pp-locked');
    current = { target, opts, root, body, title, kind, data: null, about: null, draft: newDraft(), unread: new Set() };
}

async function open(target, opts = {}) {
    mount(target, opts, 'cell');
    await reload();
    if (current && opts.scrollTo === 'comments') current.body.querySelector('.pp-comments')?.scrollIntoView();
}

const newDraft = () => ({ ref: newRef(), updateId: null, status: null, note: '', photos: [], busy: false });

async function reload() {
    const panel = current;
    if (!panel) return;
    try {
        const data = await api(`/api/progress/${panel.kind}?` + query(panel.target));
        if (panel !== current) return;
        panel.data = data;
        (data.unread || []).forEach((id) => panel.unread.add(id));
        render();
    } catch (e) {
        if (panel === current) panel.body.replaceChildren(h('p', { class: 'pp-error-text' }, e.message));
    }
}

async function changed(result) {
    if (current && current.opts.onChange) await current.opts.onChange(current.data.target, result);
}

function render() {
    if (current.kind === 'thread') return renderThread();
    const { data, body, title } = current;
    const target = data.target;
    const scroll = body.scrollTop;
    title.replaceChildren(
        h('h3', {}, `${target.flat} · ${t(target.work_label)}`),
        h('div', { class: 'pp-muted' }, `${categoryName(target.category)} · ${t('Block')} ${target.block} · ${t('Floor')} ${target.floor}`));
    body.replaceChildren(
        h('div', { class: 'pp-now' }, h('span', {}, t('Current status'), ' '), chip(data.cell.color),
            data.cell.updated_at && h('div', { class: 'pp-muted' }, `${t('Last updated')}: ${when(data.cell.updated_at)} · ${data.cell.updated_by || ''}`)),
        composer(), updatesSection(), commentsSection(), materialSection(), historySection());
    body.scrollTop = scroll;
}

function composer() {
    const draft = current.draft;
    const thumbs = h('div', { class: 'pp-thumbs' });
    const drawThumbs = () => thumbs.replaceChildren(...draft.photos.map((p) => h('div', { class: 'pp-thumb' },
        h('img', { src: p.preview, alt: '' }),
        !p.done && h('button', { 'aria-label': 'Remove', onclick: () => { draft.photos.splice(draft.photos.indexOf(p), 1); drawThumbs(); } }, '×'))));
    drawThumbs();

    const pick = async (input) => {
        for (const file of Array.from(input.files)) {
            if (draft.photos.length >= 10) break;
            try {
                const blob = await shrink(file);
                draft.photos.push({ blob, ref: newRef(), preview: URL.createObjectURL(blob), done: false });
            } catch (e) { toast(e.message, true); }
        }
        input.value = '';
        drawThumbs();
    };
    const camera = h('input', { type: 'file', accept: 'image/*', capture: 'environment', hidden: true, class: 'pp-camera', onchange: (e) => pick(e.target) });
    const gallery = h('input', { type: 'file', accept: 'image/*', multiple: true, hidden: true, class: 'pp-gallery', onchange: (e) => pick(e.target) });

    const statusButtons = h('div', { class: 'pp-statuses' }, Object.entries(STATUSES).map(([color, label]) =>
        h('button', {
            class: `pp-status pp-${color}` + (draft.status === color ? ' active' : ''), 'data-status': color,
            'aria-pressed': String(draft.status === color),
            onclick: (e) => {
                draft.status = draft.status === color ? null : color;
                statusButtons.querySelectorAll('button').forEach((b) => {
                    const on = b === e.currentTarget && !!draft.status;
                    b.classList.toggle('active', on);
                    b.setAttribute('aria-pressed', String(on));
                });
            }
        }, t(label))));

    const note = h('textarea', { class: 'pp-note', rows: 2, maxlength: 1000, placeholder: t('Note (optional)'), oninput: (e) => { draft.note = e.target.value; } });
    note.value = draft.note;
    const send = h('button', { class: 'pp-btn pp-primary pp-big pp-send', disabled: draft.busy, onclick: () => submit(send) }, t(draft.busy ? 'Sending…' : 'Send update'));

    return h('section', { class: 'pp-section pp-composer' },
        h('h4', {}, t('Add update')),
        h('div', { class: 'pp-label' }, t('New status')), statusButtons,
        h('div', { class: 'pp-row' },
            h('button', { class: 'pp-btn pp-big', onclick: () => camera.click() }, '📷 ', t('Take photo')),
            h('button', { class: 'pp-btn pp-big', onclick: () => gallery.click() }, '🖼 ', t('From gallery')),
            camera, gallery),
        thumbs, note, send);
}

/* Safe to tap again after a network failure: the refs stop duplicates. */
async function submit(button) {
    const panel = current;
    const draft = panel.draft;
    if (draft.busy) return;
    if (!draft.updateId && !draft.status && !draft.note.trim() && !draft.photos.length) {
        toast(t('Choose a status, add a photo or write a note first'), true);
        return;
    }
    draft.busy = true;
    button.disabled = true;
    button.textContent = t('Sending…');
    try {
        let result = { previous_color: null };
        if (!draft.updateId) {
            result = await api('/api/progress/updates', {
                ...panel.target, status: draft.status, note: draft.note, has_photos: draft.photos.length > 0, client_ref: draft.ref
            });
            draft.updateId = result.id;
        }
        for (const photo of draft.photos.filter((p) => !p.done)) {
            const form = new FormData();
            form.append('photo', photo.blob, 'photo.jpg');
            form.append('client_ref', photo.ref);
            await api(`/api/progress/updates/${draft.updateId}/photos`, form);
            photo.done = true;
        }
        draft.photos.forEach((p) => URL.revokeObjectURL(p.preview));
        panel.draft = newDraft();
        toast(t('Update sent'));
        if (panel === current) { await reload(); await changed(result); }
    } catch (e) {
        draft.busy = false;
        toast(e.status && e.status < 500 ? e.message : t('Could not send. Check the network and tap Send again.'), true);
        if (panel === current) render();
    }
}

function commentOn(about) {
    current.about = about;
    render();
    current.body.querySelector('.pp-reply')?.focus();
}

function updatesSection() {
    const { updates, cell } = current.data;
    const cards = updates.map((u) => h('article', { class: 'pp-update' },
        h('div', { class: 'pp-meta-line' }, h('strong', {}, u.author), h('span', { class: 'pp-muted' }, when(u.created_at))),
        u.status_changed && chip(u.status),
        u.note && h('p', {}, u.note),
        h('div', { class: 'pp-photos' }, u.photos.map((p) => h('img', {
            src: p.url, alt: '', loading: 'lazy', onclick: () => lightbox(p.url, () => commentOn({ photo_id: p.id, url: p.url }))
        }))),
        h('button', { class: 'pp-link', onclick: () => commentOn({ update_id: u.id }) }, '💬 ', t('Comment on this'))));
    const legacy = (cell.remarkImages || []).map((a) => a.dataUrl || a.url).filter(Boolean);
    return h('section', { class: 'pp-section' },
        h('h4', {}, t('Photos and updates')),
        cards.length ? cards : h('p', { class: 'pp-muted' }, t('No updates yet')),
        legacy.length > 0 && [h('div', { class: 'pp-label' }, t('Older photos')),
            h('div', { class: 'pp-photos' }, legacy.map((src) => h('img', { src, alt: '', onclick: () => lightbox(src) })))]);
}

function commentsSection() {
    const { comments, updates } = current.data;
    const photoUrl = {};
    updates.forEach((u) => u.photos.forEach((p) => { photoUrl[p.id] = p.url; }));
    const text = h('textarea', { class: 'pp-reply', rows: 2, maxlength: 1000, placeholder: t('Write a comment or reply') });
    const send = h('button', {
        class: 'pp-btn pp-primary pp-send-comment', onclick: async () => {
            if (!text.value.trim()) return;
            send.disabled = true;
            const panel = current;
            try {
                const about = panel.about || {};
                await api('/api/progress/comments', { ...panel.target, body: text.value, update_id: about.update_id, photo_id: about.photo_id });
                if (panel !== current) return;
                panel.about = null;
                await reload();
                await changed({});
            } catch (e) { toast(e.message, true); send.disabled = false; }
        }
    }, t('Send'));
    const about = current.about;
    return h('section', { class: 'pp-section pp-comments' },
        h('h4', {}, t('Comments')),
        comments.length ? commentList(comments, async () => { await reload(); await changed({}); }, (c) => ({
            image: c.photo_id && photoUrl[c.photo_id] ? h('img', { class: 'pp-about-img', src: photoUrl[c.photo_id], alt: '', onclick: () => lightbox(photoUrl[c.photo_id]) }) : null
        })) : h('p', { class: 'pp-muted' }, t('No comments yet')),
        about && h('div', { class: 'pp-about' },
            about.url ? h('img', { src: about.url, alt: '' }) : null,
            h('span', {}, t(about.photo_id ? 'Commenting on a photo' : 'Commenting on an update')),
            h('button', { class: 'pp-link', onclick: () => commentOn(null) }, t('Cancel'))),
        text, send);
}

function materialSection() {
    const { usage, target } = current.data;
    const select = h('select', {}, h('option', { value: '' }, t('Material')));
    const used = h('input', { type: 'number', min: 0, step: 'any', inputmode: 'decimal', placeholder: t('Qty used') });
    const wasted = h('input', { type: 'number', min: 0, step: 'any', inputmode: 'decimal', placeholder: t('Wasted') });
    const reason = h('input', { type: 'text', placeholder: t('Reason (if wasted)') });
    const form = h('div', { class: 'pp-usage-form' }, select, used, wasted, reason,
        h('button', {
            class: 'pp-btn', onclick: async () => {
                try {
                    await api('/api/progress/usage', { ...current.target, material_id: select.value, qty_used: used.value, qty_wasted: wasted.value, reason: reason.value });
                    await reload();
                } catch (e) { toast(e.message, true); }
            }
        }, t('Log usage')));
    const details = h('details', {
        class: 'pp-section', ontoggle: async () => {
            if (!details.open || select.options.length > 1) return;
            try {
                const list = await api('/api/progress/materials?' + query({ venture_id: target.venture_id }));
                list.forEach((m) => select.appendChild(h('option', { value: m.id }, `${m.name} (${m.unit || ''})`)));
            } catch (e) { toast(e.message, true); }
        }
    }, h('summary', {}, `${t('Material usage')} (${usage.length})`),
        usage.length ? usage.map((u) => h('div', { class: 'pp-line' },
            `${u.material_name} — ${u.qty_used || 0} ${u.unit || ''}`
            + (u.qty_wasted > 0 ? `, ${t('Wasted')} ${u.qty_wasted}` : '')
            + (u.reversed_qty > 0 ? `, −${u.reversed_qty}` : '') + ` · ${u.entry_date || ''}`))
            : h('p', { class: 'pp-muted' }, t('No usage logged')),
        form);
    return details;
}

function historySection() {
    const { timeline, remarks } = current.data.cell;
    return h('details', { class: 'pp-section' }, h('summary', {}, `${t('History')} (${timeline.length})`),
        timeline.length ? [...timeline].reverse().map((e) => h('div', { class: 'pp-line' },
            chip(e.color), ` ${e.date || ''} · ${e.changed_by || ''}`)) : h('p', { class: 'pp-muted' }, t('No history yet')),
        remarks && h('p', { class: 'pp-remarks' }, remarks));
}

/* ---------------- notifications ---------------- */
const KIND = { comment: 'commented', reply: 'replied', photo: 'added photos' };

function notificationList(items, onOpen) {
    if (!items.length) return h('p', { class: 'pp-muted' }, t('No notifications'));
    return h('div', {}, items.map((n) => h('button', { class: 'pp-note-item' + (n.read_at ? '' : ' unread'), onclick: () => onOpen(n) },
        h('strong', {}, `${n.flat === '*' ? t('All flats') : n.flat} · ${t(n.work_label)}`),
        h('span', {}, `${n.actor} ${t(KIND[n.kind] || n.kind)}: ${n.snippet}`),
        h('span', { class: 'pp-muted' }, when(n.created_at)))));
}

const targetOf = (row) => ({ venture_id: row.venture_id, block: row.block, floor: row.floor, flat: row.flat, item_id: row.item_id });

window.PP = {
    h, t, api, query, when, openThread, openNotification, commentSummary, chip, toast, open, close, categoryName, notificationList, targetOf, lightbox, STATUSES, MANAGERS, shrink, newRef,
    get lang() { return lang; },
    get isOpen() { return !!current; },
    setLang(value) {
        lang = value;
        try { localStorage.setItem('ppLang', value); } catch (e) { /* private mode */ }
        document.documentElement.lang = value;
        if (current && current.data) render();
    }
};
})();
