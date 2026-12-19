/* Work View presentation: collapsible categories and table sizing. Reads the page only; no data is touched. */
(function () {
    const view = document.getElementById('trackerView');
    const work = document.getElementById('workViewContainer');
    if (!view || !work) return;
    const collapsed = new Set();   // categories folded away, remembered while the page is open

    function setCollapsed(section, key, button, on) {
        section.classList.toggle('wv-collapsed', on);
        button.setAttribute('aria-expanded', String(!on));
        if (on) collapsed.add(key); else collapsed.delete(key);
    }

    function makeCollapsible(section) {
        const header = section.querySelector('.section-header, .mobile-category-header');
        if (!header || header.querySelector('.wv-toggle') || header.querySelector('.cat-label')) return;   // .cat-label = edit mode
        const key = section.dataset.category || header.textContent;
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'wv-toggle';
        button.setAttribute('aria-label', 'Show or hide this category');
        header.prepend(button);
        section.classList.add('wv-collapsible');
        const rows = section.querySelectorAll('tbody tr[data-item-id]').length;
        if (rows) {
            const count = document.createElement('span');
            count.className = 'wv-count';
            count.textContent = rows + (rows === 1 ? ' item' : ' items');
            header.insertBefore(count, header.querySelector('.work-add-fab'));
        }
        header.addEventListener('click', (e) => {
            const other = e.target.closest('button');
            if (other && other !== button) return;   // add and reorder buttons keep doing their own job
            setCollapsed(section, key, button, !section.classList.contains('wv-collapsed'));
            fit();
        });
        setCollapsed(section, key, button, collapsed.has(key));
    }

    /* A table only gets its own scroll area when it cannot fit, so wide screens keep a single page scroll. */
    function fit() {
        const bar = document.getElementById('bulkStickyBar');
        work.querySelectorAll('.work-view-section').forEach((section) => {
            const box = section.querySelector('.grid-container');
            const table = section.querySelector('.tracker-table');
            const header = section.querySelector('.section-header');
            if (!box || !table || !box.clientWidth) return;
            table.style.setProperty('--wv-flats', table.querySelectorAll('thead th').length - 3);
            section.style.setProperty('--wv-head-top', ((bar ? bar.offsetHeight : 44) + header.offsetHeight) + 'px');
            const tooWide = table.offsetWidth > box.clientWidth + 1;
            if (section.classList.contains('wv-scroll') !== tooWide) section.classList.toggle('wv-scroll', tooWide);
        });
    }

    let queued = false;
    function refresh() {
        if (queued) return;
        queued = true;
        requestAnimationFrame(() => {
            queued = false;
            work.querySelectorAll('.work-view-section, .mobile-category-section').forEach(makeCollapsible);
            fit();
        });
    }

    new MutationObserver(refresh).observe(work, { childList: true, subtree: true });
    new ResizeObserver(refresh).observe(work);
    window.addEventListener('resize', refresh);
    refresh();
})();
