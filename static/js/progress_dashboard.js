/* Dashboard integration: clicking a work item opens the detail panel, each
   cell shows photos / comments / last update, and a bell shows alerts.
   Loaded after cells.js; relies on its globals. */
(function () {
'use strict';
const { h, t, api, query } = window.PP;
const container = document.getElementById('workViewContainer');
if (!container) return;

let summary = {};
let rows = {};
let isManager = false;
/* Stays false until the database has the new tables: the dashboard then behaves as before. */
let ready = false;
let summaryKey = '';
let loadedAt = 0;

/* ---- open the panel instead of the old colour popup ---- */
const originalPopup = window.openStatusPopup;
window.openStatusPopup = function (cellId, workItem, flat, color) {
    const prefix = `${currentBlock}_floor${currentFloor}_${flat}_`;
    if (!ready || !currentVenture || !cellId.startsWith(prefix)) return originalPopup(cellId, workItem, flat, color);
    window.PP.open(
        { venture_id: currentVenture.id, block: currentBlock, floor: currentFloor, flat: String(flat), item_id: cellId.slice(prefix.length) },
        { onChange: (target, result) => applyChange(target, result, workItem) });
};

async function applyChange(target, result, workItem) {
    try {
        const fresh = await apiGet('/api/cell/' + encodeURIComponent(target.cell_id));
        if (fresh && Object.keys(fresh).length) cellsCache[target.cell_id] = fresh;
        loadedAt = 0;
        await renderWorkView(true);
        if (result && result.previous_color === 'green' && fresh.color !== 'green') {
            // Its modal stacks above the panel and only appears if usage was logged.
            promptDowngradeReversal(target.cell_id, target.flat, workItem);
        }
    } catch (e) {
        console.warn('Could not refresh cell', e);
    }
}

/* ---- per-cell photo / comment / last-updated line ---- */
function decorate() {
    observer.disconnect();
    container.querySelectorAll('[data-cell-id]').forEach((button) => {
        const host = button.parentElement;
        const info = summary[button.dataset.cellId];
        let meta = host.querySelector('.pp-cell-meta');
        const counts = info && (info.photos || info.comments)
            ? [info.photos ? `📷 ${info.photos}` : '', info.comments ? `💬 ${info.comments}` : ''].filter(Boolean).join(' ') : '';
        const updated = info && info.updated_at
            ? `${new Date(info.updated_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })} · ${String(info.updated_by || '').split('@')[0].slice(0, 10)}` : '';
        const signature = `${counts}|${updated}|${info ? info.unread : 0}`;
        if (meta && meta.dataset.signature === signature) return;
        if (meta) meta.remove();
        if (!counts && !updated) return;
        meta = h('div', { class: 'pp-cell-meta', 'data-signature': signature },
            counts && h('span', { class: info.unread ? 'pp-unread' : '' }, counts),
            updated && h('span', {}, updated));
        button.after(meta);
    });
    decorateComments();
    observer.observe(container, { childList: true, subtree: true });
}

/* ---- Comments column (desktop) and comment strip (mobile rows) ---- */
function itemOf(row) {
    const button = row.querySelector('[data-cell-id]');
    const prefix = currentVenture && `${currentVenture.id}_${currentBlock}_floor${currentFloor}_`;
    if (!button || !prefix || !button.dataset.cellId.startsWith(prefix)) return null;
    const rest = button.dataset.cellId.slice(prefix.length);
    const cut = rest.indexOf('_');
    return { flat: rest.slice(0, cut), item_id: rest.slice(cut + 1) };
}

function showThread(itemId, extra) {
    window.PP.openThread(
        { venture_id: currentVenture.id, block: currentBlock, floor: currentFloor, item_id: itemId },
        { isManager, onChange: () => { loadedAt = 0; return refresh(); }, onClose: () => { loadedAt = 0; refresh(); pollAlerts(); }, ...extra });
}

function decorateComments() {
    container.querySelectorAll('.remarks-cell, .mobile-work-row').forEach((host) => {
        const mobile = host.classList.contains('mobile-work-row');
        const found = itemOf(mobile ? host : host.parentElement);
        if (!found) return;
        /* The cell's original text is the existing remarks data: keep it on show. */
        if (!mobile && host.dataset.legacy === undefined) host.dataset.legacy = host.textContent;
        const data = rows[found.item_id] || { comments: [], unread: [] };
        const comments = mobile ? data.comments.filter((c) => c.flat === '*' || c.flat === found.flat) : data.comments;
        const unread = comments.filter((c) => data.unread.includes(c.id)).length;
        const signature = JSON.stringify([comments.map((c) => [c.id, c.edited_at]), unread, isManager]);
        const old = host.querySelector('.pp-cm-box');
        if (old && old.dataset.signature === signature) return;
        const box = h('div', { class: 'pp-cm-box', 'data-signature': signature },
            window.PP.commentSummary({
                comments, unread, canAdd: true,
                onView: () => showThread(found.item_id),
                onAdd: () => showThread(found.item_id, { add: true, flat: mobile ? found.flat : '*' })
            }),
            !mobile && host.dataset.legacy ? h('button', { type: 'button', class: 'pp-cm-legacy', title: host.dataset.legacy, onclick: () => showThread(found.item_id) },
                `${t('Earlier remarks')}: ${host.dataset.legacy}`) : null);
        if (mobile) { if (old) old.remove(); host.appendChild(box); } else host.replaceChildren(box);
    });
}

async function refresh() {
    if (!ready || !currentVenture || !currentBlock || !container.querySelector('[data-cell-id]')) return;
    const key = `${currentVenture.id}|${currentBlock}|${currentFloor}`;
    if (key !== summaryKey || Date.now() - loadedAt > 25000) {
        summaryKey = key;
        loadedAt = Date.now();
        try {
            const where = { venture_id: currentVenture.id, block: currentBlock };
            const [status, comments] = await Promise.all([
                api('/api/progress/status?' + query(where)),
                api('/api/progress/row-comments?' + query({ ...where, floor: currentFloor }))]);
            if (key !== summaryKey) return;
            summary = status.cells;
            rows = comments.items;
        } catch (e) {
            summary = {};
            rows = {};
        }
    }
    decorate();
}

let pending = null;
const observer = new MutationObserver(() => {
    clearTimeout(pending);
    pending = setTimeout(refresh, 150);
});
observer.observe(container, { childList: true, subtree: true });

/* ---- alerts bell ---- */
const count = h('b', { hidden: true });
const bell = h('button', { type: 'button', class: 'pp-bell', onclick: openAlerts }, '🔔 Site alerts', count);

async function pollAlerts() {
    if (document.hidden) return;
    try {
        const data = await api('/api/progress/notifications');
        count.textContent = data.unread;
        count.hidden = !data.unread;
    } catch (e) { /* offline, or tables not created yet */ }
}

async function openAlerts() {
    let data;
    try { data = await api('/api/progress/notifications'); }
    catch (e) { window.PP.toast(e.message, true); return; }
    const close = () => overlay.remove();
    const overlay = h('div', { class: 'pp-overlay modal show', onclick: (e) => { if (e.target === overlay) close(); } },
        h('div', { class: 'pp-panel' },
            h('div', { class: 'pp-panel-head' }, h('h3', {}, t('Alerts')), h('button', { class: 'pp-x', onclick: close }, '×')),
            h('div', { class: 'pp-panel-body' },
                h('div', { class: 'pp-row' },
                    h('button', { class: 'pp-btn', onclick: async () => { await api('/api/progress/notifications/read', {}); close(); pollAlerts(); } }, t('Mark all read')),
                    h('a', { class: 'pp-btn', href: '/site#feed' }, t('All updates'))),
                h('br'),
                window.PP.notificationList(data.items, (n) => {
                    close();
                    window.PP.openNotification(n, { isManager, onClose: () => { loadedAt = 0; refresh(); pollAlerts(); } });
                }))));
    document.body.appendChild(overlay);
}

/* Comments replace typing remarks. What was already written stays visible, read-only. */
function retireRemarks() {
    document.body.classList.add('pp-comments-on');
    const box = document.getElementById('remarksTextarea');
    if (!box) return;
    box.readOnly = true;
    box.placeholder = 'No earlier remarks. Use the Comments column to add a comment.';
    if (box.previousElementSibling) box.previousElementSibling.textContent = 'Earlier remarks';
    const save = document.getElementById('saveRemarksBtn');
    if (save) save.textContent = 'Save Photos';
}

function start() {
    ready = true;
    retireRemarks();
    document.body.appendChild(bell);
    pollAlerts();
    setInterval(() => { pollAlerts(); if (!window.PP.isOpen) refresh(); }, 30000);
    /* Lets the phone layout move the menu and alert buttons into a bar while the tracker is on screen. */
    setInterval(() => document.body.classList.toggle('pp-tracking', container.offsetParent !== null), 500);
    api('/api/me').then((me) => { isManager = window.PP.MANAGERS.includes(me.role); loadedAt = 0; refresh(); }).catch(() => {});
}

function hideSiteUpdates() {
    document.head.appendChild(h('style', {}, '#openSiteUpdatesLink { display: none !important; }'));
}

api('/api/progress/ready').then((res) => (res.ready ? start() : hideSiteUpdates())).catch(hideSiteUpdates);
})();
