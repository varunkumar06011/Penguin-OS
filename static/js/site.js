/* Mobile-first site page: add updates, review all updates, alerts, progress. */
(function () {
'use strict';
const { h, t, api, query, chip, when } = window.PP;
const main = document.getElementById('siteMain');

let boot = null;
let tab = 'add';
let unread = 0;
let notes = [];
let renderSeq = 0;
const sel = { venture: '', block: '', floor: 1, flat: '', category: '' };
const filters = { venture_id: '', block: '', floor: '', flat: '', category: '', status: '', from: '', to: '' };

const venture = () => boot.ventures.find((v) => v.id === sel.venture);
const block = () => venture().blocks.find((b) => b.id === sel.block);
const flatsFor = (b, floor) => Array.from({ length: b.flats_per_floor }, (_, i) => String(floor * 100 + i + 1));
const flatName = (flat) => (flat.startsWith('P-') ? `${t('Common area')} ${flat}` : flat);

function normalise() {
    if (!venture()) sel.venture = boot.ventures[0].id;
    const v = venture();
    if (!v.blocks.some((b) => b.id === sel.block)) sel.block = v.blocks[0]?.id || '';
    const b = block();
    if (!b) return;
    if (sel.floor > b.floors) sel.floor = 1;
    const flats = [...flatsFor(b, sel.floor), ...new Set(v.categories.flatMap((c) => c.flats || []))];
    if (!flats.includes(sel.flat)) sel.flat = flats[0];
}

const field = (label, control) => h('label', { class: 'field' }, t(label), control);
function select(options, value, onchange, name) {
    const node = h('select', { name, onchange: (e) => onchange(e.target.value) },
        options.map(([v, label]) => h('option', { value: v }, label)));
    node.value = String(value);
    return node;
}
const tile = (label, active, onclick) => h('button', { type: 'button', class: 'tile' + (active ? ' active' : ''), onclick }, label);

/* ---------------- add update ---------------- */
async function renderAdd(seq) {
    normalise();
    const v = venture();
    const b = block();
    const top = h('div', { class: 'selectors' },
        field('Project', select(boot.ventures.map((x) => [x.id, x.name]), sel.venture, (x) => { sel.venture = x; render(); }, 'project')),
        v.blocks.length > 1 && field('Block', select(v.blocks.map((x) => [x.id, x.name]), sel.block, (x) => { sel.block = x; render(); }, 'block')));
    if (!b) return main.replaceChildren(top);

    let cells = {};
    let rows = {};
    try {
        const [status, comments] = await Promise.all([
            api('/api/progress/status?' + query({ venture_id: v.id, block: b.id })),
            api('/api/progress/row-comments?' + query({ venture_id: v.id, block: b.id, floor: sel.floor }))]);
        cells = status.cells;
        rows = comments.items;
    } catch (e) { window.PP.toast(e.message, true); }
    if (seq !== renderSeq) return;

    const common = [...new Set(v.categories.flatMap((c) => c.flats || []))];
    const categories = v.categories.filter((c) => (c.flats ? c.flats.includes(sel.flat) : !common.includes(sel.flat)));
    if (!categories.some((c) => c.name === sel.category)) sel.category = categories[0]?.name || '';
    const category = categories.find((c) => c.name === sel.category);

    const works = (category?.items || []).map((item) => {
        const info = cells[`${v.id}_${b.id}_floor${sel.floor}_${sel.flat}_${item.id}`] || {};
        const data = rows[item.id] || { comments: [], unread: [] };
        const comments = data.comments.filter((c) => c.flat === '*' || c.flat === sel.flat);
        const unread = comments.filter((c) => data.unread.includes(c.id)).length;
        const thread = (extra) => window.PP.openThread({ venture_id: v.id, block: b.id, floor: sel.floor, item_id: item.id },
            { isManager: boot.is_manager, flat: sel.flat, onClose: refresh, ...extra });
        return h('div', { class: 'work-box' }, h('button', {
            type: 'button', class: 'work', 'data-item': item.id,
            onclick: () => window.PP.open({ venture_id: v.id, block: b.id, floor: sel.floor, flat: sel.flat, item_id: item.id },
                { onChange: render, onClose: refresh })
        },
            h('span', {}, t(item.label),
                info.photos ? h('small', {}, `📷 ${info.photos}`) : null),
            chip(info.color)),
            window.PP.commentSummary({ comments, unread, canAdd: true, onView: () => thread(), onAdd: () => thread({ add: true }) }));
    });

    main.replaceChildren(top,
        h('h2', {}, t('1. Choose floor')),
        h('div', { class: 'tiles floors' }, Array.from({ length: b.floors }, (_, i) => tile(String(i + 1), sel.floor === i + 1, () => {
            const index = flatsFor(b, sel.floor).indexOf(sel.flat);
            sel.floor = i + 1;
            if (index >= 0) sel.flat = flatsFor(b, sel.floor)[index];
            render();
        }))),
        h('h2', {}, t('2. Choose flat')),
        h('div', { class: 'tiles flats' }, [...flatsFor(b, sel.floor), ...common].map((f) => tile(flatName(f), sel.flat === f, () => { sel.flat = f; render(); }))),
        h('h2', {}, t('3. Choose work')),
        h('div', { class: 'cats' }, categories.map((c) => tile(window.PP.categoryName(c.name), c.name === sel.category, () => { sel.category = c.name; render(); }))),
        h('div', { class: 'works' }, works),
        ...(category && boot.user.role !== 'worker' ? [addWork(v, category)] : []));
}

function addWork(v, category) {
    const box = h('div', {});
    const button = h('button', {
        type: 'button', class: 'add-work', onclick: () => {
            const input = h('input', { type: 'text', maxlength: 80, placeholder: t('Name of the new work') });
            const form = h('form', {
                class: 'add-form', onsubmit: async (e) => {
                    e.preventDefault();
                    if (!input.value.trim()) return;
                    try {
                        await api('/api/progress/work-items', { venture_id: v.id, category: category.name, label: input.value });
                        await loadBoot();
                        render();
                    } catch (err) { window.PP.toast(err.message, true); }
                }
            }, input, h('button', { class: 'pp-btn pp-primary' }, t('Add')), h('button', { type: 'button', class: 'pp-btn', onclick: render }, t('Cancel')));
            box.replaceChildren(form);
            input.focus();
        }
    }, '+ ', t('Add new work'));
    box.appendChild(button);
    return box;
}

/* ---------------- all updates ---------------- */
async function renderFeed(seq) {
    const chosen = boot.ventures.find((v) => v.id === filters.venture_id);
    const pool = chosen ? [chosen] : boot.ventures;
    const blocks = [...new Map(pool.flatMap((v) => v.blocks).map((b) => [b.id, b])).values()];
    const floors = Math.max(0, ...blocks.map((b) => b.floors));
    const perFloor = Math.max(0, ...blocks.map((b) => b.flats_per_floor));
    const floorList = filters.floor ? [Number(filters.floor)] : Array.from({ length: floors }, (_, i) => i + 1);
    const flats = floorList.flatMap((f) => Array.from({ length: perFloor }, (_, i) => String(f * 100 + i + 1)))
        .concat([...new Set(pool.flatMap((v) => v.categories.flatMap((c) => c.flats || [])))]);
    const categories = [...new Set(pool.flatMap((v) => v.categories.map((c) => c.name)))];
    const all = [['', t('All')]];
    const set = (key, clear = []) => (value) => { filters[key] = value; clear.forEach((k) => { filters[k] = ''; }); render(); };
    const date = (key) => {
        const node = h('input', { type: 'date', name: key, onchange: (e) => set(key)(e.target.value) });
        node.value = filters[key];
        return node;
    };

    const bar = h('div', { class: 'filters' },
        field('Project', select(all.concat(boot.ventures.map((v) => [v.id, v.name])), filters.venture_id, set('venture_id', ['block', 'floor', 'flat', 'category']), 'f-project')),
        field('Block', select(all.concat(blocks.map((b) => [b.id, b.name])), filters.block, set('block'), 'f-block')),
        field('Floor', select(all.concat(Array.from({ length: floors }, (_, i) => [i + 1, i + 1])), filters.floor, set('floor', ['flat']), 'f-floor')),
        field('Flat', select(all.concat(flats.map((f) => [f, f])), filters.flat, set('flat'), 'f-flat')),
        field('Category', select(all.concat(categories.map((c) => [c, window.PP.categoryName(c)])), filters.category, set('category'), 'f-category')),
        field('Status', select(all.concat(Object.entries(window.PP.STATUSES).map(([k, l]) => [k, t(l)])), filters.status, set('status'), 'f-status')),
        field('From date', date('from')), field('To date', date('to')));
    const list = h('div', { class: 'feed' });
    const more = h('button', { class: 'pp-btn more', hidden: true }, t('Load more'));
    main.replaceChildren(bar, list, more);

    let offset = 0;
    const load = async () => {
        more.disabled = true;
        try {
            const page = await api('/api/progress/feed?' + query({ ...filters, offset }));
            if (seq !== renderSeq) return;
            page.items.forEach((u) => list.appendChild(card(u)));
            offset += page.items.length;
            more.hidden = !page.has_more;
            if (!offset) list.replaceChildren(h('p', { class: 'empty' }, t('No updates yet')));
        } catch (e) { window.PP.toast(e.message, true); }
        more.disabled = false;
    };
    more.addEventListener('click', load);
    await load();
}

function card(u) {
    const open = (scrollTo) => window.PP.open(window.PP.targetOf(u), { scrollTo, onClose: render });
    return h('article', { class: 'card' },
        h('h3', {}, `${u.flat} · ${t(u.work_label)}`),
        h('div', { class: 'pp-muted' }, `${u.venture_name} · ${t('Block')} ${u.block} · ${t('Floor')} ${u.floor} · ${window.PP.categoryName(u.category)}`),
        h('div', { class: 'pp-meta-line' }, chip(u.status), h('span', { class: 'pp-muted' }, `${u.author} · ${when(u.created_at)}`)),
        u.note && h('p', {}, u.note),
        h('div', { class: 'pp-photos' }, u.photos.map((p) => h('img', { src: p.url, alt: '', loading: 'lazy', onclick: () => open() }))),
        u.last_comment && h('div', { class: 'last' }, h('strong', {}, u.last_comment.author_name + ': '), u.last_comment.body),
        h('div', { class: 'pp-row' }, h('button', { class: 'pp-btn', onclick: () => open('comments') }, `💬 ${u.comment_count} ${t('comments')}`),
            h('button', { class: 'pp-btn', onclick: () => open() }, `📷 ${u.photos.length} ${t('photos')}`)));
}

/* ---------------- alerts and progress ---------------- */
function renderAlerts() {
    main.replaceChildren(
        h('button', {
            class: 'pp-btn', onclick: async () => { await api('/api/progress/notifications/read', {}); await refresh(); }
        }, t('Mark all read')),
        h('h2', {}, t('Alerts')),
        window.PP.notificationList(notes, (n) => window.PP.openNotification(n, { isManager: boot.is_manager, onClose: refresh })));
}

async function renderOverview(seq) {
    if (!boot.ventures.some((v) => v.id === sel.venture)) sel.venture = boot.ventures[0].id;
    const data = await api('/api/progress/overview?' + query({ venture_id: sel.venture }));
    if (seq !== renderSeq) return;
    const sum = (counts) => Object.values(counts).reduce((a, b) => a + b, 0) || 1;
    const bar = (counts) => h('div', { class: 'bar' }, ['green', 'blue', 'yellow', 'red'].map((c) =>
        h('span', { class: `pp-${c}`, style: `width:${(100 * counts[c]) / sum(counts)}%` })));
    main.replaceChildren(
        field('Project', select(boot.ventures.map((x) => [x.id, x.name]), sel.venture, (x) => { sel.venture = x; render(); }, 'o-project')),
        h('div', { class: 'totals' }, Object.keys(window.PP.STATUSES).map((c) => h('div', { class: 'total' }, chip(c), h('strong', {}, data.totals[c])))),
        ...Object.entries(data.categories).flatMap(([name, counts]) => [
            h('div', { class: 'pp-meta-line' }, h('strong', {}, window.PP.categoryName(name)),
                h('span', { class: 'pp-muted' }, `${Math.round((100 * counts.green) / sum(counts))}% ${t('Completed')}`)),
            bar(counts)]));
}

/* ---------------- shell ---------------- */
const TABS = [['add', 'Add update'], ['feed', 'All updates'], ['photos', 'Photos'], ['alerts', 'Alerts'], ['overview', 'Progress']];

function chrome() {
    document.getElementById('siteTitle').textContent = t('Site Updates');
    document.getElementById('langBtn').textContent = window.PP.lang === 'en' ? 'తెలుగు' : 'English';
    document.getElementById('signOutBtn').textContent = t('Sign out');
    const link = document.getElementById('dashLink');
    link.textContent = '← ' + t('Dashboard');
    link.hidden = !boot || boot.user.role === 'worker';
    document.getElementById('siteTabs').replaceChildren(...TABS
        .filter(([id]) => id !== 'overview' || (boot && boot.user.role !== 'worker'))
        .map(([id, label]) => h('button', {
            type: 'button', class: tab === id ? 'active' : '', 'data-tab': id,
            onclick: () => { tab = id; history.replaceState(null, '', '#' + id); render(); }
        }, t(label), id === 'alerts' && unread ? h('b', {}, unread) : null)));
}

async function render() {
    const seq = ++renderSeq;
    chrome();
    if (!boot) return;
    if (!boot.ventures.length) return main.replaceChildren(h('p', { class: 'empty' }, t('No projects assigned to you. Ask your manager.')));
    try {
        if (tab === 'add') await renderAdd(seq);
        else if (tab === 'feed') await renderFeed(seq);
        else if (tab === 'photos') await window.SiteGallery.render(main, boot, seq);
        else if (tab === 'alerts') renderAlerts();
        else await renderOverview(seq);
    } catch (e) { window.PP.toast(e.message, true); }
}

async function loadNotes() {
    const data = await api('/api/progress/notifications');
    notes = data.items;
    unread = data.unread;
}

async function refresh() {
    try { await loadNotes(); } catch (e) { return; }
    if (tab === 'alerts' || tab === 'add') await render(); else chrome();
}

async function loadBoot() { boot = await api('/api/progress/bootstrap'); }

document.getElementById('langBtn').addEventListener('click', () => { window.PP.setLang(window.PP.lang === 'en' ? 'te' : 'en'); render(); });
document.getElementById('signOutBtn').addEventListener('click', async () => {
    await fetch('/logout', { method: 'POST' });
    window.location.href = '/login';
});

window.addEventListener('hashchange', () => {
    const hash = location.hash.slice(1);
    if (TABS.some(([id]) => id === hash)) { tab = hash; window.PP.close(); render(); }
});

/* Check for new comments every 30s; only the badge changes while you work. */
setInterval(async () => {
    if (document.hidden) return;
    const before = unread;
    try { await loadNotes(); } catch (e) { return; }
    if (unread !== before) {
        chrome();
        if (unread > before) window.PP.toast(`🔔 ${t('Alerts')}: ${unread}`);
        if (tab === 'alerts' && !window.PP.isOpen) renderAlerts();
    }
}, 30000);

(async function start() {
    document.documentElement.lang = window.PP.lang;
    const hash = location.hash.slice(1);
    try {
        await Promise.all([loadBoot(), loadNotes()]);
    } catch (e) {
        main.replaceChildren(h('p', { class: 'empty' }, e.message));
        return;
    }
    tab = TABS.some(([id]) => id === hash) ? hash : (boot.is_manager ? 'feed' : 'add');
    render();
})();
})();
