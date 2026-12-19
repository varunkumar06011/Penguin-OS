/* Tracker > Flat Checklist: one tick-list per flat, using the block and floor tabs above it. */
(function () {
    const box = document.getElementById('flatChecklistContainer');
    const trackerView = document.getElementById('trackerView');
    if (!box || !trackerView) return;

    const OTHER = 'OTHER WORK';
    let data = null;          // { flats: [{flat, items}], categories: [] } for the floor on screen
    let shownKey = '';        // venture|block|floor the data belongs to
    let selectedFlat = null;
    let loadSeq = 0;
    let saving = 0;
    let addOpen = false;

    const floorKey = () => `${currentVenture?.id}|${currentBlock}|${currentFloor}`;
    const isOpen = () => currentView === 'checklist' && currentVenture &&
        trackerView.style.display !== 'none' && box.style.display !== 'none';

    function el(tag, className, text) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined) node.textContent = text;
        return node;
    }

    async function call(url, payload) {
        const res = await fetch(url, payload === undefined ? { cache: 'no-store' } : {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload)
        });
        const json = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(json.error || 'Something went wrong. Please try again.');
        return json;
    }

    async function load() {
        const key = floorKey(), seq = ++loadSeq;
        const venture = currentVenture;
        const query = new URLSearchParams({ venture_id: venture.id, block: currentBlock, floor: currentFloor });
        try {
            const result = await call('/api/flat-checklist?' + query);
            if (seq !== loadSeq || key !== floorKey()) return;
            if (result.work_categories) {   // standard areas were just added to the project
                venture.work_categories = result.work_categories;
                venture.flat_checklist_seeded = true;
                document.getElementById('workViewContainer')._rendered = false;
            }
            data = result;
            shownKey = key;
            render();
        } catch (err) {
            if (seq !== loadSeq) return;
            data = null;
            shownKey = '';
            const retry = el('button', 'fc-btn', 'Try again');
            retry.type = 'button';
            retry.addEventListener('click', load);
            box.replaceChildren(el('p', 'fc-message', err.message), retry);
        }
    }

    window.renderFlatChecklist = function () {
        box.style.display = '';
        if (shownKey !== floorKey()) {
            data = null;
            addOpen = false;
            box.replaceChildren(el('p', 'fc-message', 'Loading checklist…'));
        }
        return load();
    };

    function totals(items) {
        const total = items.length;
        const done = items.filter((i) => i.status === 'green').length;
        return { total, done, pending: total - done, percent: total ? Math.floor(done * 100 / total) : 0 };
    }

    function when(item) {
        const at = item.completed_at ? new Date(item.completed_at) : null;
        if (at && !isNaN(at)) {
            return at.toLocaleString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit' });
        }
        return item.completed_date || '';
    }

    function bar(percent) {
        const track = el('div', 'fc-bar');
        const fill = el('span');
        fill.style.width = percent + '%';
        track.append(fill);
        return track;
    }

    function flatPicker() {
        const wrap = el('div', 'fc-flats');
        wrap.setAttribute('aria-label', 'Flat number');
        data.flats.forEach(({ flat, items }) => {
            const t = totals(items);
            const button = el('button', 'fc-flat' + (flat === selectedFlat ? ' active' : ''));
            button.type = 'button';
            button.dataset.flat = flat;
            button.setAttribute('aria-pressed', String(flat === selectedFlat));
            button.append(el('strong', '', 'Flat ' + flat), el('span', '', t.percent + '%'), bar(t.percent));
            button.addEventListener('click', () => {
                selectedFlat = flat;
                addOpen = false;
                render();
            });
            wrap.append(button);
        });
        return wrap;
    }

    function summary(items) {
        const t = totals(items);
        const wrap = el('div', 'fc-summary');
        const head = el('div', 'fc-summary-head');
        head.append(el('h3', '', 'Flat ' + selectedFlat), el('span', 'fc-percent', t.percent + '% complete'));
        const counts = el('div', 'fc-counts');
        [['Total', t.total], ['Completed', t.done], ['Pending', t.pending]].forEach(([label, n]) => {
            const cell = el('div', 'fc-count fc-count-' + label.toLowerCase());
            cell.append(el('strong', '', String(n)), el('span', '', label));
            counts.append(cell);
        });
        wrap.append(head, bar(t.percent), counts);
        return wrap;
    }

    function row(item) {
        const done = item.status === 'green';
        const label = el('label', 'fc-item' + (done ? ' done' : ''));
        const check = el('input');
        check.type = 'checkbox';
        check.checked = done;
        check.dataset.item = item.id;
        check.addEventListener('change', () => toggle(item, check));
        const text = el('span', 'fc-text');
        const name = el('span', 'fc-name', item.label);
        if (item.custom) name.append(el('span', 'fc-tag', 'Added for this flat'));
        text.append(name);
        if (done) {
            const parts = [item.completed_by, when(item)].filter(Boolean);
            text.append(el('small', '', 'Completed' + (parts.length ? ' · ' + parts.join(' · ') : '')));
        } else if (item.status === 'yellow' || item.status === 'blue') {
            text.append(el('small', 'fc-status-' + item.status, item.status === 'yellow' ? 'In progress' : 'Patch work'));
        }
        label.append(check, text);
        return label;
    }

    function addForm() {
        if (!addOpen) {
            const button = el('button', 'fc-btn fc-add', '+ Add Work Item');
            button.type = 'button';
            button.addEventListener('click', () => {
                addOpen = true;
                render();
                box.querySelector('.fc-form input').focus();
            });
            return button;
        }
        const form = el('form', 'fc-form');
        const input = el('input');
        input.maxLength = 80;
        input.required = true;
        input.placeholder = 'Work to be done in Flat ' + selectedFlat;
        input.setAttribute('aria-label', 'Work item');
        const select = el('select');
        select.setAttribute('aria-label', 'Category');
        // headings this flat already has from earlier "Other Work" names
        const flatItems = data.flats.find((f) => f.flat === selectedFlat).items;
        const named = [...new Set(flatItems.map((i) => i.category))].filter((c) => c !== OTHER && !data.categories.includes(c));
        [...data.categories, ...named, OTHER].forEach((name) => {
            const option = el('option', '', heading(name));
            option.value = name;
            select.append(option);
        });
        select.value = OTHER;
        const otherName = el('input', 'fc-other');
        otherName.maxLength = 40;
        otherName.placeholder = 'Other work name (e.g. Carpentry)';
        otherName.setAttribute('aria-label', 'Other work name');
        select.addEventListener('change', () => {
            otherName.hidden = select.value !== OTHER;
        });
        const save = el('button', 'fc-btn fc-primary', 'Add');
        const cancel = el('button', 'fc-btn', 'Cancel');
        cancel.type = 'button';
        cancel.addEventListener('click', () => { addOpen = false; render(); });
        form.append(input, select, otherName, save, cancel);
        form.addEventListener('submit', async (event) => {
            event.preventDefault();
            if (!input.value.trim()) return;
            save.disabled = true;
            const key = shownKey, flat = selectedFlat;
            try {
                const result = await call('/api/flat-checklist/items', {
                    venture_id: currentVenture.id, block: currentBlock, floor: currentFloor,
                    flat, label: input.value,
                    category: data.categories.includes(select.value) ? select.value : OTHER,
                    other_name: data.categories.includes(select.value) ? '' :
                        select.value === OTHER ? otherName.value : select.value
                });
                if (key !== shownKey) return;
                data.flats.find((f) => f.flat === flat).items.push(result.item);
                addOpen = false;
                render();
                showToast('Work item added to Flat ' + flat);
            } catch (err) {
                save.disabled = false;
                showToast(err.message, true);
            }
        });
        return form;
    }

    /* Category keys are stored in capitals; show the familiar names. */
    function titleCase(name) {
        const known = getWorkCategoryDisplayName(name);
        return known !== name ? known : name.toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase());
    }

    /* Names typed by a supervisor are shown exactly as typed. */
    function heading(name) {
        return name === OTHER || data.categories.includes(name) ? titleCase(name) : name;
    }

    function render() {
        if (!data) return;
        if (!data.flats.some((f) => f.flat === selectedFlat)) selectedFlat = data.flats[0]?.flat || null;
        const flat = data.flats.find((f) => f.flat === selectedFlat);
        if (!flat) {
            box.replaceChildren(el('p', 'fc-message', 'No flats are set up on this floor.'));
            return;
        }
        const list = el('div', 'fc-list');
        const groups = new Map();
        [...data.categories, OTHER].forEach((c) => groups.set(c, []));
        flat.items.forEach((item) => {
            if (!groups.has(item.category)) groups.set(item.category, []);
            groups.get(item.category).push(item);
        });
        groups.forEach((items, category) => {
            if (!items.length) return;
            const section = el('section', 'fc-section');
            const t = totals(items);
            const head = el('h4', '', heading(category));
            head.append(el('span', '', `${t.done}/${t.total}`));
            section.append(head, ...items.map(row));
            list.append(section);
        });
        box.replaceChildren(flatPicker(), summary(flat.items), addForm(), list);
    }

    async function toggle(item, check) {
        const done = check.checked;
        if (!done && !window.confirm(`Mark "${item.label}" as not completed?`)) {
            check.checked = true;
            return;
        }
        const key = shownKey, flat = selectedFlat, ventureId = currentVenture.id;
        const before = { ...item };
        Object.assign(item, { status: done ? 'green' : 'red', completed_by: done ? currentUser : null,
            completed_at: done ? new Date().toISOString() : null, completed_date: null });
        saving++;
        render();
        box.querySelector(`input[data-item="${CSS.escape(item.id)}"]`)?.focus({ preventScroll: true });
        try {
            const result = await call('/api/flat-checklist/tick', {
                venture_id: ventureId, block: currentBlock, floor: currentFloor, flat, item_id: item.id, done
            });
            Object.assign(item, result.item);
            if (result.cell) {   // keep the Work View grid in step without a reload
                cellsCache[result.cell_id] = { ...result.cell, id: result.cell_id };
                document.getElementById('workViewContainer')._rendered = false;
            }
            showToast(done ? 'Marked completed' : 'Marked not completed');
        } catch (err) {
            Object.assign(item, before);
            showToast('Not saved: ' + err.message, true);
        } finally {
            saving--;
            if (key === shownKey) render();
        }
    }

    /* Show other people's ticks without a page reload, but never while the user is busy. */
    function refresh() {
        if (isOpen() && !document.hidden && !saving && !addOpen) load();
    }
    setInterval(refresh, 30000);
    document.addEventListener('visibilitychange', refresh);
})();
