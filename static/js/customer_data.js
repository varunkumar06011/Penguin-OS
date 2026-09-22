// ============================================================
// Customer Data Module (Admin)
// Customers (flat buyers), credit/debit payment ledger, documents
// ============================================================

var cdCustomers = [];
var cdDetailCustomer = null;
var cdPayments = [];
var cdDocuments = [];
var cdSearchQuery = '';
var cdStatusFilter = '';
var cdVentureFilter = '';
var cdDateFrom = '';
var cdDateTo = '';
var cdLedgerModeFilter = 'all';
var CD_MAX_FILE_BYTES = 20 * 1024 * 1024; // 20 MB per document

// --- Helpers ---

function cdVentureName(ventureId) {
    if (!ventureId) return '';
    if (typeof venturesList === 'undefined') return '';
    var v = venturesList.find(function(x) { return x.id === ventureId; });
    return v ? v.name : '';
}

// Display label for a flat, including its block when set: "A-101" / "101".
function cdFlatDisplay(c) {
    var block = (c && c.block) ? String(c.block).trim() : '';
    var flat = (c && c.flat_no) ? String(c.flat_no) : '';
    return block ? (block + '-' + flat) : flat;
}

// Populate a Block dropdown from the selected venture's blocks; hide the
// field entirely when the venture has no blocks configured.
function cdPopulateBlockSelect(ventureId, fieldId, selectId, selectedBlock) {
    var field = document.getElementById(fieldId);
    var sel = document.getElementById(selectId);
    if (!field || !sel) return;
    var venture = (typeof venturesList !== 'undefined') ? venturesList.find(function(v) { return v.id === ventureId; }) : null;
    var blocks = (venture && venture.blocks) ? venture.blocks : [];
    sel.innerHTML = '<option value="">-- Select Block --</option>';
    if (!blocks.length) {
        field.style.display = 'none';
        return;
    }
    blocks.forEach(function(b) {
        var o = document.createElement('option');
        o.value = b.id;
        o.textContent = b.name || b.id;
        sel.appendChild(o);
    });
    field.style.display = '';
    if (selectedBlock) sel.value = selectedBlock;
}

async function cdEnsureVentures() {
    if (typeof venturesList !== 'undefined' && venturesList.length) return;
    try {
        var list = await apiGet('/api/ventures');
        if (Array.isArray(list)) venturesList = list;
    } catch (e) {}
}

function cdFmtMoney(amount) {
    return '₹' + (Number(amount) || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 });
}

function cdParseError(e) {
    var msg = e.message || String(e);
    var m = msg.match(/HTTP \d+: (.+)/);
    if (m) {
        try { var j = JSON.parse(m[1]); if (j.error) return j.error; } catch (_) {}
        return m[1];
    }
    return msg;
}

function cdStatusClass(status) {
    if (status === 'closed') return 'completed';
    if (status === 'cancelled') return 'cancelled';
    return 'active';
}

function cdStatusLabel(status) {
    if (status === 'closed') return 'Closed';
    if (status === 'cancelled') return 'Cancelled';
    return 'Active';
}

function cdModeLabel(mode) {
    var labels = { cash: 'Cash', upi: 'UPI', card: 'Card', cheque: 'Cheque', bank_transfer: 'Bank Transfer', other: 'Other' };
    return labels[mode] || mode || '—';
}

function cdFmtSize(bytes) {
    var n = Number(bytes) || 0;
    if (n >= 1024 * 1024) return (n / (1024 * 1024)).toFixed(1) + ' MB';
    if (n >= 1024) return (n / 1024).toFixed(1) + ' KB';
    return n + ' B';
}

function cdOversizedFiles(fileList) {
    var bad = [];
    for (var i = 0; i < fileList.length; i++) {
        if (fileList[i].size > CD_MAX_FILE_BYTES) bad.push(fileList[i].name);
    }
    return bad;
}

function cdRenderFileChips(fileList, containerId) {
    var el = document.getElementById(containerId);
    if (!el) return;
    var html = '';
    for (var i = 0; i < fileList.length; i++) {
        var f = fileList[i];
        var bad = f.size > CD_MAX_FILE_BYTES;
        html += '<span class="cd-file-chip' + (bad ? ' cd-file-bad' : '') + '">' + escapeHtml(f.name) + ' <span class="cd-file-size">(' + cdFmtSize(f.size) + (bad ? ' — over 20 MB' : '') + ')</span></span>';
    }
    el.innerHTML = html;
}

function cdWireDropZone(zoneId, inputId, onFiles) {
    var zone = document.getElementById(zoneId);
    var input = document.getElementById(inputId);
    if (!zone || !input) return;
    zone.addEventListener('click', function() { input.click(); });
    zone.addEventListener('dragover', function(e) { e.preventDefault(); zone.classList.add('drag-over'); });
    zone.addEventListener('dragleave', function() { zone.classList.remove('drag-over'); });
    zone.addEventListener('drop', function(e) {
        e.preventDefault();
        zone.classList.remove('drag-over');
        if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) {
            input.files = e.dataTransfer.files;
            if (onFiles) onFiles(input.files);
        }
    });
    input.addEventListener('change', function() { if (onFiles) onFiles(input.files); });
}

// --- Panel filter handling ---

function populateCDVentureFilter() {
    var sel = document.getElementById('cdVentureFilter');
    if (!sel) return;
    var current = sel.value || '';
    sel.innerHTML = '<option value="">All Ventures</option>';
    if (typeof venturesList !== 'undefined') {
        venturesList.forEach(function(v) {
            var o = document.createElement('option');
            o.value = v.id;
            o.textContent = v.name;
            sel.appendChild(o);
        });
    }
    if (current && typeof venturesList !== 'undefined' && venturesList.some(function(v) { return v.id === current; })) {
        sel.value = current;
    } else {
        sel.value = '';
    }
}

function cdCollectFilters() {
    var si = document.getElementById('cdSearchInput');
    var sf = document.getElementById('cdStatusFilter');
    var vf = document.getElementById('cdVentureFilter');
    var df = document.getElementById('cdDateFrom');
    var dt = document.getElementById('cdDateTo');
    cdSearchQuery = si ? si.value.trim() : '';
    cdStatusFilter = sf ? sf.value : '';
    cdVentureFilter = vf ? vf.value : '';
    cdDateFrom = df ? df.value : '';
    cdDateTo = dt ? dt.value : '';
}

function cdBuildQuery() {
    var params = [];
    if (cdSearchQuery) params.push('search=' + encodeURIComponent(cdSearchQuery));
    if (cdStatusFilter) params.push('status=' + encodeURIComponent(cdStatusFilter));
    if (cdVentureFilter) params.push('venture_id=' + encodeURIComponent(cdVentureFilter));
    if (cdDateFrom) params.push('date_from=' + encodeURIComponent(cdDateFrom));
    if (cdDateTo) params.push('date_to=' + encodeURIComponent(cdDateTo));
    return params.length ? '?' + params.join('&') : '';
}

// --- Data loading ---

async function loadCustomers() {
    try {
        cdCustomers = await apiGet('/api/customers' + cdBuildQuery());
        renderCustomerSummary();
        renderCustomerCards();
    } catch (e) {
        var msg = cdParseError(e) || 'Failed to load customers';
        showToast(msg, true);
        var grid = document.getElementById('customerCardsGrid');
        if (grid) grid.innerHTML = '<div class="att-empty" style="padding:32px 0;text-align:center;color:#c0392b;">' + escapeHtml(msg) + '</div>';
    }
}

// --- Summary banner ---

function renderCustomerSummary() {
    var el = document.getElementById('customerSummaryBar');
    if (!el) return;
    var totalCustomers = cdCustomers.length;
    var totalValue = 0, totalReceived = 0, totalBalance = 0;
    cdCustomers.forEach(function(c) {
        if (c.status === 'cancelled') return;
        totalValue += parseFloat(c.finalized_price) || 0;
        totalReceived += c.total_credit || 0;
        totalBalance += c.balance || 0;
    });
    el.className = 'cp-summary-bar';
    el.innerHTML =
        '<div class="cp-summary-card"><span class="cp-summary-label">Total Customers</span><span class="cp-summary-value">' + totalCustomers + '</span></div>' +
        '<div class="cp-summary-card"><span class="cp-summary-label">Total Finalized Value</span><span class="cp-summary-value">' + cdFmtMoney(totalValue) + '</span></div>' +
        '<div class="cp-summary-card"><span class="cp-summary-label">Total Received</span><span class="cp-summary-value po-fin-paid">' + cdFmtMoney(totalReceived) + '</span></div>' +
        '<div class="cp-summary-card"><span class="cp-summary-label">Total Balance Due</span><span class="cp-summary-value po-fin-outstanding">' + cdFmtMoney(totalBalance) + '</span></div>';
}

// --- Customer cards ---

function renderCustomerCards() {
    var grid = document.getElementById('customerCardsGrid');
    if (!grid) return;
    if (!cdCustomers.length) {
        grid.innerHTML = '<div class="att-empty" style="padding:32px 0;text-align:center;">No customers found. Click "+ New Customer" to get started.</div>';
        return;
    }
    var html = '';
    cdCustomers.forEach(function(c) {
        var balance = Number(c.balance) || 0;
        var ventureName = cdVentureName(c.venture_id);
        html +=
            '<div class="po-card cp-contract-card cd-customer-card" data-customer-id="' + escapeHtml(c.id) + '">' +
                '<div class="cp-card-header">' +
                    '<div>' +
                        '<div class="cp-card-title">' + escapeHtml(c.customer_name) + '</div>' +
                        '<div class="cp-card-subtitle">Flat ' + escapeHtml(cdFlatDisplay(c)) + ' &nbsp;·&nbsp; ' + escapeHtml(c.phone_number) + (ventureName ? ' &nbsp;·&nbsp; ' + escapeHtml(ventureName) : '') + '</div>' +
                    '</div>' +
                    '<div class="cp-card-actions" style="display:flex;align-items:center;gap:6px;">' +
                        '<span class="cp-status ' + cdStatusClass(c.status) + '">' + cdStatusLabel(c.status) + '</span>' +
                        (c.status !== 'cancelled'
                            ? '<button class="cp-delete-contract-btn cd-cancel-customer-btn" data-customer-id="' + escapeHtml(c.id) + '" title="Cancel customer">&#128465;</button>'
                            : '<button class="cp-delete-contract-btn cd-restore-customer-btn" data-customer-id="' + escapeHtml(c.id) + '" title="Restore customer" style="color:#16a34a;">&#8617;</button>') +
                    '</div>' +
                '</div>' +
                '<div class="cp-card-financials">' +
                    '<div class="cp-fin-cell"><span class="cp-fin-label">Finalized</span><span class="cp-fin-value">' + cdFmtMoney(c.finalized_price) + '</span></div>' +
                    '<div class="cp-fin-cell"><span class="cp-fin-label">Received</span><span class="cp-fin-value po-fin-paid">' + cdFmtMoney(c.total_credit) + '</span></div>' +
                    '<div class="cp-fin-cell"><span class="cp-fin-label">Balance</span><span class="cp-fin-value ' + (balance > 0 ? 'po-fin-outstanding' : 'po-fin-clear') + '">' + (balance > 0 ? cdFmtMoney(balance) : (balance < 0 ? '<span class="cp-fin-suffix">Overpaid by ' + cdFmtMoney(Math.abs(balance)) + '</span>' : '&#10003; Clear')) + '</span></div>' +
                '</div>' +
                (c.notes ? '<div class="cp-card-footer"><span>' + escapeHtml(c.notes) + '</span></div>' : '') +
            '</div>';
    });
    grid.innerHTML = html;

    grid.querySelectorAll('.cd-customer-card').forEach(function(card) {
        card.addEventListener('click', function() {
            openCustomerDetail(card.dataset.customerId);
        });
    });

    grid.querySelectorAll('.cd-cancel-customer-btn').forEach(function(btn) {
        btn.addEventListener('click', function(e) {
            e.stopPropagation();
            cancelCustomer(btn.dataset.customerId);
        });
    });

    grid.querySelectorAll('.cd-restore-customer-btn').forEach(function(btn) {
        btn.addEventListener('click', function(e) {
            e.stopPropagation();
            restoreCustomer(btn.dataset.customerId);
        });
    });
}

async function cancelCustomer(customerId) {
    var c = cdCustomers.find(function(x) { return x.id === customerId; });
    if (!c) return;
    showConfirm('Cancel Customer', 'Cancel "' + escapeHtml(c.customer_name) + '"? The payment ledger will be preserved for audit.', async function() {
        try {
            await apiPost('/api/customers/' + encodeURIComponent(c.id) + '/cancel', {});
            showToast('Customer cancelled');
            if (cdDetailCustomer && cdDetailCustomer.id === c.id) closeCustomerDetail();
            await loadCustomers();
        } catch (e) {
            showToast(cdParseError(e) || 'Failed to cancel customer', true);
        }
    }, null, 'Cancel Customer', true);
}

async function restoreCustomer(customerId) {
    var c = cdCustomers.find(function(x) { return x.id === customerId; }) || cdDetailCustomer;
    if (!c) return;
    showConfirm('Restore Customer', 'Restore "' + escapeHtml(c.customer_name) + '" back to Active? The payment ledger is unchanged.', async function() {
        try {
            var r = await fetch('/api/customers/' + encodeURIComponent(c.id), {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ status: 'active' })
            });
            var data = await r.json().catch(function() { return {}; });
            if (!r.ok) throw new Error(data.error || 'Request failed');
            showToast('Customer restored to Active');
            if (cdDetailCustomer && cdDetailCustomer.id === c.id) {
                await refreshCustomerDetail();
            } else {
                await loadCustomers();
            }
        } catch (e) {
            showToast(cdParseError(e) || 'Failed to restore customer', true);
        }
    });
}

// --- New Customer modal ---

async function openCustomerForm() {
    ['cdFormName', 'cdFormFlat', 'cdFormPrice', 'cdFormPhone', 'cdFormNotes', 'cdFormBlock'].forEach(function(id) {
        var el = document.getElementById(id);
        if (el) el.value = '';
    });
    var docs = document.getElementById('cdFormDocs');
    if (docs) docs.value = '';
    var docList = document.getElementById('cdFormDocList');
    if (docList) docList.innerHTML = '';
    await cdEnsureVentures();
    var ventureSel = document.getElementById('cdFormVenture');
    if (ventureSel) {
        ventureSel.innerHTML = '<option value="">-- Select Venture --</option>';
        if (typeof venturesList !== 'undefined') {
            venturesList.forEach(function(v) {
                var o = document.createElement('option');
                o.value = v.id; o.textContent = v.name;
                ventureSel.appendChild(o);
            });
        }
        if (typeof currentVenture !== 'undefined' && currentVenture && currentVenture.id) {
            ventureSel.value = currentVenture.id;
        } else {
            ventureSel.value = '';
        }
        cdPopulateBlockSelect(ventureSel.value, 'cdFormBlockField', 'cdFormBlock', '');
    }
    document.getElementById('customerFormModal').classList.add('show');
}

function closeCustomerForm() {
    document.getElementById('customerFormModal').classList.remove('show');
}

// --- Customer detail modal ---

async function openCustomerDetail(customerId) {
    try {
        cdDetailCustomer = await apiGet('/api/customers/' + encodeURIComponent(customerId), { bypassCache: true });
    } catch (e) {
        showToast(cdParseError(e) || 'Failed to load customer', true);
        return;
    }
    var c = cdDetailCustomer;
    document.getElementById('customerDetailTitle').textContent = c.customer_name + ' — Flat ' + cdFlatDisplay(c);
    renderCustomerDetailSummary();
    renderCustomerDocuments();

    var nameInput = document.getElementById('cdDetailName');
    if (nameInput) nameInput.value = c.customer_name || '';
    var flatInput = document.getElementById('cdDetailFlat');
    if (flatInput) flatInput.value = c.flat_no || '';
    var phoneInput = document.getElementById('cdDetailPhone');
    if (phoneInput) phoneInput.value = c.phone_number || '';
    var priceInput = document.getElementById('cdDetailPrice');
    if (priceInput) priceInput.value = c.finalized_price || '';
    var statusSel = document.getElementById('cdDetailStatus');
    if (statusSel) statusSel.value = c.status || 'active';
    var notesInput = document.getElementById('cdDetailNotes');
    if (notesInput) notesInput.value = c.notes || '';

    await cdEnsureVentures();
    var detailVentureSel = document.getElementById('cdDetailVenture');
    if (detailVentureSel) {
        detailVentureSel.innerHTML = '<option value="">-- Select Venture --</option>';
        if (typeof venturesList !== 'undefined') {
            venturesList.forEach(function(v) {
                var o = document.createElement('option');
                o.value = v.id; o.textContent = v.name;
                detailVentureSel.appendChild(o);
            });
        }
        detailVentureSel.value = c.venture_id || '';
        cdPopulateBlockSelect(c.venture_id || '', 'cdDetailBlockField', 'cdDetailBlock', c.block || '');
    }

    var addTxBtn = document.getElementById('cdAddTxBtn');
    if (addTxBtn) {
        if (c.status === 'cancelled') {
            addTxBtn.disabled = true;
            addTxBtn.textContent = 'Customer Cancelled';
        } else {
            addTxBtn.disabled = false;
            addTxBtn.textContent = 'Add Transaction';
        }
    }
    var txDate = document.getElementById('cdTxDate');
    if (txDate) txDate.value = new Date().toISOString().split('T')[0];

    var docInput = document.getElementById('cdDocUpload');
    if (docInput) docInput.value = '';
    var docChips = document.getElementById('cdDocSelected');
    if (docChips) docChips.innerHTML = '';
    var docBtn = document.getElementById('cdUploadDocsBtn');
    if (docBtn) docBtn.style.display = 'none';
    cdLedgerModeFilter = 'all';
    var ledgerModeSel = document.getElementById('cdLedgerModeFilter');
    if (ledgerModeSel) ledgerModeSel.value = 'all';

    document.getElementById('customerDetailModal').classList.add('show');
    await loadCustomerPayments(c.id);
}

function renderCustomerDetailSummary() {
    var c = cdDetailCustomer;
    var summaryEl = document.getElementById('customerDetailSummary');
    if (!c || !summaryEl) return;
    var balance = Number(c.balance) || 0;
    summaryEl.innerHTML =
        '<div class="cp-card-financials cd-fin-grid-4">' +
            '<div class="cp-fin-cell"><span class="cp-fin-label">Finalized Price</span><span class="cp-fin-value">' + cdFmtMoney(c.finalized_price) + '</span></div>' +
            '<div class="cp-fin-cell"><span class="cp-fin-label">Total Credit (Received)</span><span class="cp-fin-value po-fin-paid">' + cdFmtMoney(c.total_credit) + '</span></div>' +
            '<div class="cp-fin-cell"><span class="cp-fin-label">Total Debit</span><span class="cp-fin-value">' + cdFmtMoney(c.total_debit) + '</span></div>' +
            '<div class="cp-fin-cell"><span class="cp-fin-label">Balance</span><span class="cp-fin-value ' + (balance > 0 ? 'po-fin-outstanding' : 'po-fin-clear') + '">' + (balance > 0 ? cdFmtMoney(balance) : (balance < 0 ? '<span class="cp-fin-suffix">Overpaid by ' + cdFmtMoney(Math.abs(balance)) + '</span>' : '&#10003; Clear')) + '</span></div>' +
        '</div>' +
        '<div class="cp-card-footer" style="margin-top:8px;"><span>Phone: ' + escapeHtml(c.phone_number || '—') + '</span><span>Status: ' + cdStatusLabel(c.status) + '</span></div>';
    var cancelBtn = document.getElementById('cdCancelCustomerBtn');
    var restoreBtn = document.getElementById('cdRestoreCustomerBtn');
    var isCancelled = c.status === 'cancelled';
    if (cancelBtn) cancelBtn.style.display = isCancelled ? 'none' : '';
    if (restoreBtn) restoreBtn.style.display = isCancelled ? '' : 'none';
}

function closeCustomerDetail() {
    document.getElementById('customerDetailModal').classList.remove('show');
    cdDetailCustomer = null;
    cdPayments = [];
    cdDocuments = [];
}

// --- Documents ---

function renderCustomerDocuments() {
    var el = document.getElementById('customerDocumentsList');
    if (!el) return;
    var docs = (cdDetailCustomer && cdDetailCustomer.documents) || cdDocuments || [];
    if (!docs.length) {
        el.innerHTML = '<div class="att-empty" style="padding:8px 0;">No documents uploaded yet.</div>';
        return;
    }
    var html = '<table class="cp-detail-table"><thead><tr><th>File</th><th>Size</th><th>Uploaded</th><th>By</th><th></th></tr></thead><tbody>';
    docs.forEach(function(d) {
        var when = (d.created_at || '').slice(0, 10);
        html += '<tr>' +
            '<td>' + escapeHtml(d.file_name) + '</td>' +
            '<td>' + cdFmtSize(d.file_size) + '</td>' +
            '<td>' + escapeHtml(when) + '</td>' +
            '<td>' + escapeHtml(d.uploaded_by || '—') + '</td>' +
            '<td><a class="btn-text" href="' + escapeHtml(d.file_url) + '" target="_blank" rel="noopener" style="font-size:0.75rem;">Download</a></td>' +
        '</tr>';
    });
    html += '</tbody></table>';
    el.innerHTML = html;
}

async function reloadCustomerDocuments() {
    if (!cdDetailCustomer) return;
    try {
        cdDocuments = await apiGet('/api/customers/' + encodeURIComponent(cdDetailCustomer.id) + '/documents', { bypassCache: true });
        cdDetailCustomer.documents = cdDocuments;
        renderCustomerDocuments();
    } catch (e) {
        showToast(cdParseError(e) || 'Failed to load documents', true);
    }
}

async function uploadCustomerDocuments(fileInputId) {
    var input = document.getElementById(fileInputId);
    if (!input || !input.files || !input.files.length) {
        showToast('Please select at least one file', true);
        return false;
    }
    var oversized = cdOversizedFiles(input.files);
    if (oversized.length) {
        showToast('File "' + oversized[0] + '" exceeds the 20 MB per-file limit', true);
        return false;
    }
    var fd = new FormData();
    for (var i = 0; i < input.files.length; i++) {
        fd.append('files', input.files[i]);
    }
    var res = await apiUpload('/api/customers/' + encodeURIComponent(cdDetailCustomer.id) + '/documents', fd);
    input.value = '';
    var chips = document.getElementById('cdDocSelected');
    if (chips) chips.innerHTML = '';
    var btn = document.getElementById('cdUploadDocsBtn');
    if (btn) btn.style.display = 'none';
    if (res.failed_uploads && res.failed_uploads.length) {
        showToast('Failed to upload: ' + res.failed_uploads.map(function(f) { return f.file; }).join(', '), true);
    }
    return res;
}

// --- Payment ledger ---

async function loadCustomerPayments(customerId) {
    try {
        cdPayments = await apiGet('/api/customers/' + encodeURIComponent(customerId) + '/payments', { bypassCache: true });
        renderCustomerPayments();
    } catch (e) {
        cdPayments = [];
        renderCustomerPayments();
    }
}

function renderCustomerPayments() {
    var el = document.getElementById('customerPaymentsList');
    if (!el) return;
    var rows = cdPayments;
    if (cdLedgerModeFilter !== 'all') {
        rows = rows.filter(function(p) { return p.mode_of_payment === cdLedgerModeFilter; });
    }
    if (!rows.length) {
        el.innerHTML = '<div class="att-empty" style="padding:16px 0;">No ledger entries yet.</div>';
        return;
    }
    // sr_no and balance are computed by the backend — display them as returned.
    var html = '<table class="cp-detail-table"><thead><tr><th>Sr. No.</th><th class="cp-date-cell">Date</th><th>Description</th><th>Mode</th><th class="cp-amt-cell">Credit</th><th class="cp-amt-cell">Debit</th><th class="cp-amt-cell">Balance</th><th></th></tr></thead><tbody>';
    rows.forEach(function(p) {
        var bal = Number(p.balance) || 0;
        html += '<tr>' +
            '<td>' + (p.sr_no || '') + '</td>' +
            '<td class="cp-date-cell">' + escapeHtml(p.entry_date) + '</td>' +
            '<td>' + escapeHtml(p.description || '—') + '</td>' +
            '<td>' + escapeHtml(cdModeLabel(p.mode_of_payment)) + '</td>' +
            '<td class="cp-amt-cell po-fin-paid">' + (Number(p.credit_amount) > 0 ? cdFmtMoney(p.credit_amount) : '—') + '</td>' +
            '<td class="cp-amt-cell">' + (Number(p.debit_amount) > 0 ? cdFmtMoney(p.debit_amount) : '—') + '</td>' +
            '<td class="cp-amt-cell ' + (bal > 0 ? 'po-fin-outstanding' : 'po-fin-clear') + '">' + cdFmtMoney(bal) + '</td>' +
            '<td><button class="btn-text cd-delete-pay-btn" data-pay-id="' + escapeHtml(p.id) + '" style="color:#dc2626;font-size:0.75rem;">Delete</button></td>' +
        '</tr>';
    });
    html += '</tbody></table>';
    el.innerHTML = html;

    el.querySelectorAll('.cd-delete-pay-btn').forEach(function(btn) {
        btn.addEventListener('click', function() {
            var payId = btn.dataset.payId;
            var reason = window.prompt('Enter reason for deleting this ledger entry (required for audit trail):');
            if (!reason || !reason.trim()) {
                if (reason !== null) showToast('Deletion reason is required', true);
                return;
            }
            showConfirm('Delete Ledger Entry', 'Soft-delete this ledger entry? Reason: "' + reason.trim() + '"', async function() {
                try {
                    var r = await fetch('/api/customer-payments/' + encodeURIComponent(payId) + '/delete', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ deletion_reason: reason.trim() })
                    });
                    var data = await r.json().catch(function() { return {}; });
                    if (!r.ok) throw new Error(data.error || 'Request failed');
                    showToast('Ledger entry deleted (soft-delete)');
                    if (cdDetailCustomer) {
                        await refreshCustomerDetail();
                    }
                } catch (e) {
                    showToast(cdParseError(e) || 'Failed to delete entry', true);
                }
            }, null, 'Delete', true);
        });
    });
}

async function refreshCustomerDetail() {
    if (!cdDetailCustomer) return;
    var id = cdDetailCustomer.id;
    try {
        cdDetailCustomer = await apiGet('/api/customers/' + encodeURIComponent(id), { bypassCache: true });
        renderCustomerDetailSummary();
        renderCustomerDocuments();
        var statusSel = document.getElementById('cdDetailStatus');
        if (statusSel) statusSel.value = cdDetailCustomer.status || 'active';
    } catch (e) {}
    await loadCustomerPayments(id);
    await loadCustomers();
}

// --- Event wiring ---

document.addEventListener('DOMContentLoaded', function() {
    var si = document.getElementById('cdSearchInput');
    if (si) {
        si.addEventListener('keydown', function(e) {
            if (e.key === 'Enter') {
                cdCollectFilters();
                loadCustomers();
            }
        });
    }

    var applyBtn = document.getElementById('cdApplyFiltersBtn');
    if (applyBtn) applyBtn.addEventListener('click', function() {
        cdCollectFilters();
        loadCustomers();
    });

    var formVentureSel = document.getElementById('cdFormVenture');
    if (formVentureSel) formVentureSel.addEventListener('change', function() {
        cdPopulateBlockSelect(this.value, 'cdFormBlockField', 'cdFormBlock', '');
    });
    var detailVentureSelEv = document.getElementById('cdDetailVenture');
    if (detailVentureSelEv) detailVentureSelEv.addEventListener('change', function() {
        cdPopulateBlockSelect(this.value, 'cdDetailBlockField', 'cdDetailBlock', '');
    });

    cdWireDropZone('cdFormDocDrop', 'cdFormDocs', function(files) {
        cdRenderFileChips(files, 'cdFormDocList');
        var bad = cdOversizedFiles(files);
        if (bad.length) showToast('File "' + bad[0] + '" exceeds the 20 MB per-file limit', true);
    });

    cdWireDropZone('cdDocDropZone', 'cdDocUpload', function(files) {
        cdRenderFileChips(files, 'cdDocSelected');
        var btn = document.getElementById('cdUploadDocsBtn');
        if (btn) {
            if (files.length) {
                btn.style.display = '';
                btn.textContent = 'Upload ' + files.length + ' file' + (files.length > 1 ? 's' : '');
            } else {
                btn.style.display = 'none';
            }
        }
        var bad = cdOversizedFiles(files);
        if (bad.length) showToast('File "' + bad[0] + '" exceeds the 20 MB per-file limit', true);
    });

    var saveBtn = document.getElementById('saveCustomerBtn');
    if (saveBtn) saveBtn.addEventListener('click', async function() {
        var customer_name = document.getElementById('cdFormName').value.trim();
        var flat_no = document.getElementById('cdFormFlat').value.trim();
        var finalized_price = parseFloat(document.getElementById('cdFormPrice').value);
        var phone_number = document.getElementById('cdFormPhone').value.trim();
        var venture_id = document.getElementById('cdFormVenture') ? document.getElementById('cdFormVenture').value : '';
        var block = document.getElementById('cdFormBlock') ? document.getElementById('cdFormBlock').value : '';
        var notes = document.getElementById('cdFormNotes').value.trim();
        var docsInput = document.getElementById('cdFormDocs');

        if (!customer_name) { showToast('Please enter customer name', true); return; }
        if (!flat_no) { showToast('Please enter flat no.', true); return; }
        if (!finalized_price || finalized_price <= 0) { showToast('Please enter a valid finalized price (> 0)', true); return; }
        if (!phone_number) { showToast('Please enter phone number', true); return; }
        if (docsInput && docsInput.files.length) {
            var bad = cdOversizedFiles(docsInput.files);
            if (bad.length) { showToast('File "' + bad[0] + '" exceeds the 20 MB per-file limit', true); return; }
        }

        var fd = new FormData();
        fd.append('customer_name', customer_name);
        fd.append('flat_no', flat_no);
        fd.append('finalized_price', finalized_price);
        fd.append('phone_number', phone_number);
        if (venture_id) fd.append('venture_id', venture_id);
        if (block) fd.append('block', block);
        if (notes) fd.append('notes', notes);
        if (docsInput) {
            for (var i = 0; i < docsInput.files.length; i++) {
                fd.append('files', docsInput.files[i]);
            }
        }

        saveBtn.disabled = true;
        saveBtn.textContent = 'Creating...';
        try {
            var res = await apiUpload('/api/customers', fd);
            if (res.failed_uploads && res.failed_uploads.length) {
                showToast('Customer created, but failed to upload: ' + res.failed_uploads.map(function(f) { return f.file; }).join(', '), true);
            } else {
                showToast('Customer created');
            }
            closeCustomerForm();
            await loadCustomers();
        } catch (e) {
            showToast(cdParseError(e) || 'Failed to create customer', true);
        } finally {
            saveBtn.disabled = false;
            saveBtn.textContent = 'Create Customer';
        }
    });

    var closeBtn = document.getElementById('closeCustomerForm');
    if (closeBtn) closeBtn.addEventListener('click', closeCustomerForm);
    var cancelBtn = document.getElementById('cancelCustomerForm');
    if (cancelBtn) cancelBtn.addEventListener('click', closeCustomerForm);
    var formModal = document.getElementById('customerFormModal');
    if (formModal) formModal.addEventListener('click', function(e) {
        if (e.target === formModal) closeCustomerForm();
    });

    var closeDetail = document.getElementById('closeCustomerDetail');
    if (closeDetail) closeDetail.addEventListener('click', closeCustomerDetail);
    var detailModal = document.getElementById('customerDetailModal');
    if (detailModal) detailModal.addEventListener('click', function(e) {
        if (e.target === detailModal) closeCustomerDetail();
    });

    var updateBtn = document.getElementById('cdUpdateCustomerBtn');
    if (updateBtn) updateBtn.addEventListener('click', async function() {
        if (!cdDetailCustomer) return;
        var customer_name = document.getElementById('cdDetailName').value.trim();
        var flat_no = document.getElementById('cdDetailFlat').value.trim();
        var phone_number = document.getElementById('cdDetailPhone').value.trim();
        var finalized_price = parseFloat(document.getElementById('cdDetailPrice').value);
        var status = document.getElementById('cdDetailStatus').value;
        var venture_id = document.getElementById('cdDetailVenture') ? document.getElementById('cdDetailVenture').value : '';
        var block = document.getElementById('cdDetailBlock') ? document.getElementById('cdDetailBlock').value : '';
        var notes = document.getElementById('cdDetailNotes').value.trim();
        if (!customer_name) { showToast('Customer name is required', true); return; }
        if (!flat_no) { showToast('Flat no. is required', true); return; }
        if (!phone_number) { showToast('Phone number is required', true); return; }
        if (!finalized_price || finalized_price <= 0) { showToast('Finalized price must be greater than 0', true); return; }
        try {
            var r = await fetch('/api/customers/' + encodeURIComponent(cdDetailCustomer.id), {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    customer_name: customer_name,
                    flat_no: flat_no,
                    phone_number: phone_number,
                    finalized_price: finalized_price,
                    status: status,
                    venture_id: venture_id || null,
                    block: block || null,
                    notes: notes
                })
            });
            var data = await r.json().catch(function() { return {}; });
            if (!r.ok) throw new Error(data.error || 'Request failed');
            showToast('Customer updated');
            await refreshCustomerDetail();
        } catch (e) {
            showToast(cdParseError(e) || 'Failed to update customer', true);
        }
    });

    var uploadBtn = document.getElementById('cdUploadDocsBtn');
    if (uploadBtn) uploadBtn.addEventListener('click', async function() {
        if (!cdDetailCustomer) return;
        uploadBtn.disabled = true;
        var origText = uploadBtn.textContent;
        uploadBtn.textContent = 'Uploading...';
        try {
            var res = await uploadCustomerDocuments('cdDocUpload');
            if (res && res.documents && res.documents.length) {
                showToast(res.documents.length + ' document(s) uploaded');
            }
            await reloadCustomerDocuments();
        } catch (e) {
            showToast(cdParseError(e) || 'Failed to upload documents', true);
        } finally {
            uploadBtn.disabled = false;
            uploadBtn.textContent = origText;
        }
    });

    var addTxBtn = document.getElementById('cdAddTxBtn');
    if (addTxBtn) addTxBtn.addEventListener('click', async function() {
        if (!cdDetailCustomer || addTxBtn.disabled) return;
        var entry_date = document.getElementById('cdTxDate').value;
        var description = document.getElementById('cdTxDesc').value.trim();
        var mode = document.getElementById('cdTxMode').value;
        var credit = parseFloat(document.getElementById('cdTxCredit').value) || 0;
        var debit = parseFloat(document.getElementById('cdTxDebit').value) || 0;
        if (!entry_date) { showToast('Please select a date', true); return; }
        if (credit < 0 || debit < 0) { showToast('Amounts cannot be negative', true); return; }
        if ((credit > 0) === (debit > 0)) { showToast('Enter either a credit or a debit amount (not both)', true); return; }
        addTxBtn.disabled = true;
        addTxBtn.textContent = 'Adding...';
        try {
            await apiPost('/api/customers/' + encodeURIComponent(cdDetailCustomer.id) + '/payments', {
                entry_date: entry_date,
                description: description,
                mode_of_payment: mode,
                credit_amount: credit,
                debit_amount: debit
            });
            showToast('Transaction recorded');
            document.getElementById('cdTxDesc').value = '';
            document.getElementById('cdTxCredit').value = '';
            document.getElementById('cdTxDebit').value = '';
            await refreshCustomerDetail();
        } catch (e) {
            showToast(cdParseError(e) || 'Failed to record transaction', true);
        } finally {
            addTxBtn.disabled = false;
            addTxBtn.textContent = 'Add';
        }
    });

    var modeFilter = document.getElementById('cdLedgerModeFilter');
    if (modeFilter) modeFilter.addEventListener('change', function() {
        cdLedgerModeFilter = this.value;
        renderCustomerPayments();
    });

    var cancelCustBtn = document.getElementById('cdCancelCustomerBtn');
    if (cancelCustBtn) cancelCustBtn.addEventListener('click', function() {
        if (!cdDetailCustomer) return;
        cancelCustomer(cdDetailCustomer.id);
    });

    var restoreCustBtn = document.getElementById('cdRestoreCustomerBtn');
    if (restoreCustBtn) restoreCustBtn.addEventListener('click', function() {
        if (!cdDetailCustomer) return;
        restoreCustomer(cdDetailCustomer.id);
    });
});
