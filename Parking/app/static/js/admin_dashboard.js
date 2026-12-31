// Admin Dashboard JavaScript Interactivity
let currentAdmin = null;
const gateSessionsMap = {};

function escapeHtml(val) {
  if (val === null || val === undefined) return '';
  return String(val)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function statusPillClass(val) {
  return (val || '').toLowerCase().replace(/\s+/g, '-');
}

document.addEventListener('DOMContentLoaded', async () => {
  // 1. Verify Admin Session
  try {
    currentAdmin = await API.get('/api/auth/me');
    if (currentAdmin.role !== 'ADMIN') {
      API.clearAuth();
      window.location.href = '/admin-login';
      return;
    }
    document.getElementById('admin-display-name').innerText = currentAdmin.full_name;
  } catch (e) {
    API.clearAuth();
    window.location.href = '/admin-login';
    return;
  }

  // 2. Setup Navigation Tabs
  const navLinks = document.querySelectorAll('.sidebar-menu .nav-link');
  navLinks.forEach(link => {
    link.addEventListener('click', () => {
      navLinks.forEach(l => l.classList.remove('active'));
      link.classList.add('active');

      const targetTab = link.getAttribute('data-tab');
      document.querySelectorAll('.tab-panel').forEach(panel => {
        panel.classList.remove('active');
      });
      const activePanel = document.getElementById(targetTab);
      if (activePanel) activePanel.classList.add('active');

      // Refresh corresponding module
      if (targetTab === 'admin-tab-overview') loadOverviewStats();
      if (targetTab === 'admin-tab-gate') loadGateModule();
      if (targetTab === 'admin-tab-slots') loadSlotManagement();
      if (targetTab === 'admin-tab-bookings') loadAdminBookings();
      if (targetTab === 'admin-tab-users') loadAdminUsers();
      if (targetTab === 'admin-tab-history') loadAdminHistory();
      if (targetTab === 'admin-tab-ev') loadAdminEV();
      if (targetTab === 'admin-tab-helmets') loadAdminHelmets();
      if (targetTab === 'admin-tab-cctv') loadAdminCCTV();
      if (targetTab === 'admin-tab-staff') loadAdminStaff();
      if (targetTab === 'admin-tab-emergency') loadAdminEmergency();
      if (targetTab === 'admin-tab-settings') loadAdminSettings();
      if (targetTab === 'admin-tab-reports') loadAdminReports();
      if (targetTab === 'admin-tab-traffic') loadAdminTraffic();
    });
  });

  // Admin Logout
  document.getElementById('btn-admin-logout').addEventListener('click', () => {
    API.logout();
  });

  // Initial load
  await loadOverviewStats();
  await loadGateModule();
  await loadAdminHistory();
});

// ----------------- Overview Stats -----------------
async function loadOverviewStats() {
  try {
    const stats = await API.get('/api/reports/dashboard-stats');
    document.getElementById('stat-total-slots').innerText = stats.total_slots;
    document.getElementById('stat-available-slots').innerText = stats.available_slots;
    document.getElementById('stat-occupied-slots').innerText = stats.occupied_slots;
    document.getElementById('stat-reserved-slots').innerText = stats.reserved_slots;
    document.getElementById('stat-parked-vehicles').innerText = stats.active_vehicles_count;
    document.getElementById('stat-today-revenue').innerText = `₹${stats.today_revenue.toFixed(2)}`;
    document.getElementById('stat-total-revenue').innerText = `₹${stats.total_revenue.toFixed(2)}`;
    document.getElementById('stat-active-ev').innerText = stats.active_ev_sessions;
    document.getElementById('stat-active-helmets').innerText = stats.active_helmet_rentals;
    document.getElementById('stat-emergencies').innerText = stats.open_emergencies;
    document.getElementById('stat-guards-duty').innerText = stats.guards_on_duty;

    // Load brief recent activity in overview
    const sessions = await API.get('/api/sessions/all');
    const recentTable = document.getElementById('overview-recent-sessions');
    if (recentTable) {
      recentTable.innerHTML = sessions.slice(0, 5).map(s => `
        <tr>
          <td><strong>${s.session_code}</strong></td>
          <td>${s.slot_number}</td>
          <td>${s.plate_number}</td>
          <td>${new Date(s.entry_time).toLocaleTimeString()}</td>
          <td><span class="status-pill ${statusPillClass(s.status)}">${escapeHtml(s.status)}</span></td>
        </tr>
      `).join('');
    }
  } catch (err) {
    showToast(err.message, 'error');
  }
}

// ----------------- Gate Entry & Exit -----------------
async function loadGateModule() {
  const slotSelect = document.getElementById('gate-slot-id');
  const activeTable = document.getElementById('gate-active-sessions');
  const queueTable = document.getElementById('gate-verification-queue');

  try {
    // Populate available slots
    const slots = await API.get('/api/slots?is_active=true&status=Available');
    if (slotSelect) {
      slotSelect.innerHTML = '<option value="">-- Select Available Slot --</option>' +
        slots.map(s => `<option value="${s.id}">${escapeHtml(s.slot_number)} (${escapeHtml(s.floor)} - ${escapeHtml(s.slot_type)})</option>`).join('');
    }

    // Load active parked vehicles
    const sessions = await API.get('/api/sessions/all?status=Active');
    sessions.forEach(s => { gateSessionsMap[s.id] = s; });

    if (activeTable) {
      if (sessions.length === 0) {
        activeTable.innerHTML = '<tr><td colspan="9" class="text-muted" style="text-align:center;">No vehicles currently parked in active sessions.</td></tr>';
      } else {
        activeTable.innerHTML = sessions.map(s => {
          const entryTime = new Date(s.entry_time);
          const elapsedMins = Math.max(1, Math.round((new Date() - entryTime) / 60000));
          const couponLabel = s.coupon_id || s.session_code;
          const verStatus = s.verification_status || (s.in_side_verification ? 'Verification Required' : 'Pending');
          return `
            <tr>
              <td><strong>${escapeHtml(couponLabel)}</strong></td>
              <td><strong>${escapeHtml(s.slot_number)}</strong> (${escapeHtml(s.slot_floor)})</td>
              <td><strong>${escapeHtml(s.plate_number)}</strong></td>
              <td>${escapeHtml(s.vehicle_type)}</td>
              <td>${entryTime.toLocaleTimeString()}</td>
              <td>~${elapsedMins} mins</td>
              <td>₹${s.hourly_rate.toFixed(2)}/hr</td>
              <td><span class="status-pill ${statusPillClass(verStatus)}">${escapeHtml(verStatus)}</span></td>
              <td style="white-space:nowrap;">
                <button class="btn btn-outline btn-sm" onclick="openCouponModal(${s.id})">Coupon</button>
                <button class="btn btn-primary btn-sm" onclick="openCheckOutModal(${s.id})">
                  Check Out &amp; Bill
                </button>
              </td>
            </tr>
          `;
        }).join('');
      }
    }

    // Load Side Verification Area Queue
    const queue = await API.get('/api/sessions/verification-queue');
    queue.forEach(s => { gateSessionsMap[s.id] = s; });

    if (queueTable) {
      if (queue.length === 0) {
        queueTable.innerHTML = '<tr><td colspan="6" class="text-muted" style="text-align:center;">No vehicles in side verification area. Entry &amp; exit lanes are clear.</td></tr>';
      } else {
        queueTable.innerHTML = queue.map(s => {
          const couponLabel = s.coupon_id || s.session_code;
          const plateInfo = s.verification_stage === 'Exit'
            ? `Entry: <strong>${escapeHtml(s.plate_number)}</strong><br>Exit: <strong>${escapeHtml(s.exit_plate_number || 'UNREADABLE')}</strong>`
            : `Entered: <strong>${escapeHtml(s.plate_number)}</strong>`;
          return `
            <tr>
              <td><strong>${escapeHtml(couponLabel)}</strong></td>
              <td>${escapeHtml(s.verification_stage || 'Gate')}</td>
              <td>${plateInfo}</td>
              <td style="font-size:0.82rem;">
                <div>${escapeHtml(s.verification_reason || 'Verification needed')}</div>
                <div style="color:var(--warning); font-weight:600;">${escapeHtml(s.verification_area || 'Side Verification Area')}</div>
              </td>
              <td><span class="status-pill verification-required">${escapeHtml(s.verification_status)}</span></td>
              <td>
                <button class="btn btn-admin btn-sm" onclick="openSideVerifyModal(${s.id})">
                  Verify (Approve / Reject)
                </button>
              </td>
            </tr>
          `;
        }).join('');
      }
    }
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function showCouponModalData(session) {
  if (!session) return;
  gateSessionsMap[session.id] = session;
  document.getElementById('coupon-display-id').innerText = session.coupon_id || session.session_code;
  document.getElementById('coupon-display-plate').innerText = session.plate_number;
  document.getElementById('coupon-display-slot').innerText = `${session.slot_number} (${session.slot_floor || ''})`;
  document.getElementById('coupon-display-entry').innerText = formatDateTime(session.entry_time);
  document.getElementById('coupon-display-status').innerText = session.verification_status || (session.in_side_verification ? 'Verification Required' : 'Pending');

  const sideNote = document.getElementById('coupon-side-area-note');
  if (sideNote) {
    if (session.in_side_verification) {
      sideNote.style.display = 'flex';
      sideNote.innerText = `Verification Required: ${session.verification_reason || 'Plate unreadable/invalid'}. Direct vehicle to ${session.verification_area || 'Side Verification Area'} so main lanes stay clear.`;
    } else {
      sideNote.style.display = 'none';
      sideNote.innerText = '';
    }
  }
  const modal = document.getElementById('coupon-modal');
  if (modal) modal.classList.add('active');
}

function openCouponModal(sessionId) {
  showCouponModalData(gateSessionsMap[sessionId]);
}

function closeCouponModal() {
  const modal = document.getElementById('coupon-modal');
  if (modal) modal.classList.remove('active');
}

function printParkingCoupon() {
  const area = document.getElementById('coupon-printable-area');
  if (!area) return;
  const win = window.open('', '_blank', 'width=460,height=520');
  if (!win) {
    window.print();
    return;
  }
  win.document.write(`
    <!DOCTYPE html>
    <html>
      <head>
        <title>Parking Entry Coupon</title>
        <style>
          body { font-family: Arial, sans-serif; padding: 20px; color: #0f172a; }
        </style>
      </head>
      <body>${area.innerHTML}</body>
    </html>
  `);
  win.document.close();
  win.focus();
  win.print();
}

document.addEventListener('DOMContentLoaded', () => {
  // Gate Check In Form
  const gateCheckInForm = document.getElementById('gate-check-in-form');
  if (gateCheckInForm) {
    gateCheckInForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const slotId = parseInt(document.getElementById('gate-slot-id').value);
      const plate = document.getElementById('gate-plate').value.trim().toUpperCase();
      const unreadable = document.getElementById('gate-plate-unreadable')?.checked || false;
      const type = document.getElementById('gate-type').value;
      const notes = document.getElementById('gate-notes').value.trim();

      if (!slotId) {
        showToast('Please select an available parking slot', 'error');
        return;
      }
      if (!plate && !unreadable) {
        showToast('Please enter vehicle license plate or mark it unreadable', 'error');
        return;
      }

      try {
        const isEm = document.getElementById('gate-is-emergency')?.checked || false;
        const emSvc = document.getElementById('gate-em-service')?.value || null;
        const res = await API.post('/api/sessions/check-in', {
          slot_id: slotId,
          plate_number: plate,
          vehicle_type: type,
          is_emergency: isEm,
          emergency_service_type: isEm ? emSvc : null,
          notes: notes,
          plate_unreadable: unreadable
        });
        if (res.verification_status === 'Verification Required') {
          showToast(`Plate flagged: Verification Required! Directed to ${res.verification_area}. Main lane remains clear.`, 'info');
        } else {
          showToast(`Vehicle ${res.plate_number} checked in! Coupon: ${res.coupon_id}`, 'success');
        }
        gateCheckInForm.reset();
        const emWrap = document.getElementById('gate-em-svc-wrap');
        if (emWrap) emWrap.style.display = 'none';
        showCouponModalData(res);
        await loadGateModule();
        await loadOverviewStats();
        await loadAdminHistory();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }

  // Exit Gate Verification Form (by Coupon ID & Vehicle Number)
  const exitVerifyForm = document.getElementById('gate-exit-verify-form');
  if (exitVerifyForm) {
    exitVerifyForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const couponId = document.getElementById('exit-coupon-id').value.trim().toUpperCase();
      const plate = document.getElementById('exit-plate-verify').value.trim().toUpperCase();
      const unreadable = document.getElementById('exit-plate-unreadable')?.checked || false;
      const paymentMethod = document.getElementById('exit-payment-method').value;

      if (!couponId) {
        showToast('Please enter the parking Coupon ID', 'error');
        return;
      }
      if (!plate && !unreadable) {
        showToast('Please enter exiting vehicle number or mark plate unreadable', 'error');
        return;
      }

      try {
        const res = await API.post('/api/sessions/verify-exit', {
          coupon_id: couponId,
          plate_number: plate,
          payment_method: paymentMethod,
          plate_unreadable: unreadable
        });
        if (res.verification_status === 'Verification Required') {
          showToast(`Verification Required! Direct vehicle to ${res.verification_area}. Exit lane remains clear.`, 'info');
        } else {
          showToast(`Exit verified for ${res.plate_number} (${res.coupon_id})! Fee: ₹${res.total_amount.toFixed(2)}`, 'success');
        }
        exitVerifyForm.reset();
        await loadGateModule();
        await loadOverviewStats();
        await loadAdminHistory();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }
});

// Check Out Modal
function openCheckOutModal(sessionId) {
  const modal = document.getElementById('checkout-modal');
  const session = gateSessionsMap[sessionId];
  if (!modal || !session) return;

  const entry = new Date(session.entry_time);
  const now = new Date();
  const elapsedMinutes = Math.max(1, Math.round((now - entry) / 60000));
  const billedHours = Math.ceil(elapsedMinutes / 60);
  const totalDue = (billedHours * session.hourly_rate).toFixed(2);

  document.getElementById('co-session-id').value = session.id;
  document.getElementById('co-coupon-display').innerText = session.coupon_id || session.session_code;
  document.getElementById('co-plate-display').innerText = session.plate_number;
  document.getElementById('co-slot-display').innerText = session.slot_number;
  document.getElementById('co-entry-display').innerText = formatDateTime(entry);
  document.getElementById('co-duration-display').innerText = `${elapsedMinutes} minutes (~${billedHours} billed hrs)`;
  document.getElementById('co-amount-display').innerText = `₹${totalDue}`;

  document.getElementById('co-coupon-id').value = '';
  document.getElementById('co-exit-plate').value = '';
  const coUnreadable = document.getElementById('co-plate-unreadable');
  if (coUnreadable) coUnreadable.checked = false;

  modal.classList.add('active');
}

function closeCheckOutModal() {
  const modal = document.getElementById('checkout-modal');
  if (modal) modal.classList.remove('active');
}

document.addEventListener('DOMContentLoaded', () => {
  const coForm = document.getElementById('checkout-form');
  if (coForm) {
    coForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const sessionId = parseInt(document.getElementById('co-session-id').value);
      const couponId = document.getElementById('co-coupon-id').value.trim().toUpperCase();
      const exitPlate = document.getElementById('co-exit-plate').value.trim().toUpperCase();
      const unreadable = document.getElementById('co-plate-unreadable')?.checked || false;
      const paymentMethod = document.getElementById('co-payment-method').value;
      const notes = document.getElementById('co-notes').value.trim();

      if (!exitPlate && !unreadable) {
        showToast('Please enter the exiting vehicle number or mark plate unreadable', 'error');
        return;
      }

      try {
        const res = await API.post(`/api/sessions/${sessionId}/check-out`, {
          payment_method: paymentMethod,
          notes: notes,
          coupon_id: couponId,
          exit_plate_number: exitPlate,
          plate_unreadable: unreadable
        });
        if (res.verification_status === 'Verification Required') {
          showToast(`Verification Required! Direct vehicle to ${res.verification_area}. Exit lane stays clear.`, 'info');
        } else {
          showToast(`Checkout complete for ${res.plate_number}! Total: ₹${res.total_amount.toFixed(2)}`, 'success');
        }
        closeCheckOutModal();
        await loadGateModule();
        await loadOverviewStats();
        await loadAdminHistory();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }
});

// Side Verification Modal (Staff / Admin Approve or Reject)
async function openSideVerifyModal(sessionId) {
  const session = gateSessionsMap[sessionId];
  const modal = document.getElementById('side-verify-modal');
  if (!session || !modal) return;

  const stage = session.verification_stage || 'Entry';
  document.getElementById('sv-session-id').value = session.id;
  document.getElementById('sv-stage').value = stage;
  document.getElementById('sv-coupon-display').innerText = session.coupon_id || session.session_code;
  document.getElementById('sv-stage-display').innerText = stage;
  document.getElementById('sv-entry-plate-display').innerText = session.plate_number;
  document.getElementById('sv-exit-plate-display').innerText = session.exit_plate_number || '-';
  document.getElementById('sv-area-display').innerText = session.verification_area || 'Side Verification Area';
  document.getElementById('sv-reason-display').innerText = session.verification_reason || '-';
  document.getElementById('sv-corrected-plate').value = '';
  document.getElementById('sv-notes').value = '';

  const slotGroup = document.getElementById('sv-slot-group');
  const payGroup = document.getElementById('sv-payment-group');
  if (stage === 'Entry') {
    slotGroup.style.display = 'block';
    payGroup.style.display = 'none';
  } else {
    slotGroup.style.display = 'none';
    payGroup.style.display = 'block';
  }

  // Populate verifying staff + admin options
  const verifierSelect = document.getElementById('sv-verified-by');
  const adminLabel = currentAdmin ? `${currentAdmin.full_name} (Admin)` : 'Facility Administrator (Admin)';
  let verifierOptions = `<option value="${escapeHtml(adminLabel)}">${escapeHtml(adminLabel)}</option>`;
  try {
    const staffList = await API.get('/api/staff?status=On%20Duty');
    verifierOptions += staffList.map(st => {
      const label = `${st.name} (${st.badge_number} - ${st.role})`;
      return `<option value="${escapeHtml(label)}">${escapeHtml(label)}</option>`;
    }).join('');
  } catch (e) {
    // Fallback to admin only
  }
  verifierSelect.innerHTML = verifierOptions;

  // Populate available slots if Entry stage
  if (stage === 'Entry') {
    const slotSelect = document.getElementById('sv-slot-id');
    try {
      const slots = await API.get('/api/slots?is_active=true&status=Available');
      slotSelect.innerHTML = slots.map(sl =>
        `<option value="${sl.id}" ${sl.id === session.slot_id ? 'selected' : ''}>${escapeHtml(sl.slot_number)} (${escapeHtml(sl.floor)} - ${escapeHtml(sl.slot_type)})</option>`
      ).join('');
    } catch (e) {
      slotSelect.innerHTML = `<option value="${session.slot_id}">${escapeHtml(session.slot_number)}</option>`;
    }
  }

  modal.classList.add('active');
}

function closeSideVerifyModal() {
  const modal = document.getElementById('side-verify-modal');
  if (modal) modal.classList.remove('active');
}

async function submitSideVerification(action) {
  const sessionId = parseInt(document.getElementById('sv-session-id').value);
  const stage = document.getElementById('sv-stage').value;
  const verifiedBy = document.getElementById('sv-verified-by').value;
  const correctedPlate = document.getElementById('sv-corrected-plate').value.trim().toUpperCase();
  const slotIdVal = document.getElementById('sv-slot-id').value;
  const paymentMethod = document.getElementById('sv-payment-method').value;
  const notes = document.getElementById('sv-notes').value.trim();

  const payload = {
    action: action,
    verified_by: verifiedBy,
    corrected_plate_number: correctedPlate || null,
    payment_method: paymentMethod,
    notes: notes || null
  };
  if (stage === 'Entry' && slotIdVal) {
    payload.slot_id = parseInt(slotIdVal);
  }

  try {
    const res = await API.post(`/api/sessions/${sessionId}/verify`, payload);
    showToast(`${stage} ${action.toLowerCase()}ed for coupon ${res.coupon_id || res.session_code}!`, action === 'Approve' ? 'success' : 'info');
    closeSideVerifyModal();
    await loadGateModule();
    await loadOverviewStats();
    await loadAdminHistory();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

// ----------------- Slot Management -----------------
async function loadSlotManagement() {
  const table = document.getElementById('admin-slots-table');
  const floorFilter = document.getElementById('admin-slot-floor-filter')?.value || '';
  const statusFilter = document.getElementById('admin-slot-status-filter')?.value || '';

  try {
    let url = '/api/slots?';
    if (floorFilter) url += `&floor=${encodeURIComponent(floorFilter)}`;
    if (statusFilter) url += `&status=${encodeURIComponent(statusFilter)}`;

    const slots = await API.get(url);
    if (table) {
      table.innerHTML = slots.map(s => `
        <tr>
          <td><strong>${s.slot_number}</strong></td>
          <td>${s.floor}</td>
          <td>${s.slot_type}</td>
          <td>₹${s.hourly_rate ? s.hourly_rate.toFixed(2) : '20.00'}/hr</td>
          <td><span class="status-pill ${s.status.toLowerCase()}">${s.status}</span></td>
          <td>${s.is_active ? '<span style="color:var(--success);">&#10003; Active</span>' : '<span style="color:var(--danger);">&#10007; Inactive</span>'}</td>
          <td>
            <button class="btn btn-outline btn-sm" onclick="openEditSlotModal(${s.id}, '${s.slot_number}', '${s.floor}', '${s.slot_type}', '${s.status}', ${s.hourly_rate || 20.0}, ${s.is_active})">
              Edit
            </button>
            <button class="btn btn-danger btn-sm" onclick="deleteSlot(${s.id}, '${s.slot_number}')">
              Delete
            </button>
          </td>
        </tr>
      `).join('');
    }
  } catch (err) {
    showToast(err.message, 'error');
  }
}

// Add Slot Modal
function openAddSlotModal() {
  const modal = document.getElementById('add-slot-modal');
  if (modal) modal.classList.add('active');
}
function closeAddSlotModal() {
  const modal = document.getElementById('add-slot-modal');
  if (modal) modal.classList.remove('active');
}

document.addEventListener('DOMContentLoaded', () => {
  const addSlotForm = document.getElementById('add-slot-form');
  if (addSlotForm) {
    addSlotForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const num = document.getElementById('new-slot-num').value.trim().toUpperCase();
      const floor = document.getElementById('new-slot-floor').value.trim();
      const type = document.getElementById('new-slot-type').value;
      const status = document.getElementById('new-slot-status').value;
      const rate = parseFloat(document.getElementById('new-slot-rate').value);

      try {
        await API.post('/api/slots', {
          slot_number: num,
          floor: floor,
          slot_type: type,
          status: status,
          hourly_rate: rate,
          is_active: true
        });
        showToast(`Slot ${num} created successfully!`, 'success');
        addSlotForm.reset();
        closeAddSlotModal();
        await loadSlotManagement();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }

  // Edit Slot Form
  const editSlotForm = document.getElementById('edit-slot-form');
  if (editSlotForm) {
    editSlotForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const slotId = parseInt(document.getElementById('edit-slot-id').value);
      const floor = document.getElementById('edit-slot-floor').value.trim();
      const type = document.getElementById('edit-slot-type').value;
      const status = document.getElementById('edit-slot-status').value;
      const rate = parseFloat(document.getElementById('edit-slot-rate').value);
      const active = document.getElementById('edit-slot-active').checked;

      try {
        await API.put(`/api/slots/${slotId}`, {
          floor: floor,
          slot_type: type,
          status: status,
          hourly_rate: rate,
          is_active: active
        });
        showToast('Slot updated successfully!', 'success');
        closeEditSlotModal();
        await loadSlotManagement();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }
});

function openEditSlotModal(id, num, floor, type, status, rate, active) {
  const modal = document.getElementById('edit-slot-modal');
  if (!modal) return;
  document.getElementById('edit-slot-id').value = id;
  document.getElementById('edit-slot-num-display').innerText = num;
  document.getElementById('edit-slot-floor').value = floor;
  document.getElementById('edit-slot-type').value = type;
  document.getElementById('edit-slot-status').value = status;
  document.getElementById('edit-slot-rate').value = rate;
  document.getElementById('edit-slot-active').checked = active;
  modal.classList.add('active');
}

function closeEditSlotModal() {
  const modal = document.getElementById('edit-slot-modal');
  if (modal) modal.classList.remove('active');
}

async function deleteSlot(id, num) {
  if (!confirm(`Are you sure you want to permanently delete slot ${num}?`)) return;
  try {
    await API.delete(`/api/slots/${id}`);
    showToast(`Slot ${num} deleted.`, 'success');
    await loadSlotManagement();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

// ----------------- Advance Bookings -----------------
async function loadAdminBookings() {
  const table = document.getElementById('admin-bookings-table');
  const status = document.getElementById('admin-booking-status-filter')?.value || '';
  const search = document.getElementById('admin-booking-search')?.value || '';

  try {
    let url = '/api/bookings/all?';
    if (status) url += `&status=${encodeURIComponent(status)}`;
    if (search) url += `&search=${encodeURIComponent(search)}`;

    const bookings = await API.get(url);
    if (table) {
      if (bookings.length === 0) {
        table.innerHTML = '<tr><td colspan="8" class="text-muted" style="text-align:center;">No advance bookings found.</td></tr>';
      } else {
        table.innerHTML = bookings.map(b => `
          <tr>
            <td><strong>${b.booking_code}</strong></td>
            <td>${b.user_full_name}</td>
            <td>${b.slot_number} (${b.slot_floor})</td>
            <td>${b.plate_number}</td>
            <td>${formatDateTime(b.start_time)}</td>
            <td>${formatDateTime(b.end_time)}</td>
            <td><span class="status-pill ${b.status.toLowerCase()}">${b.status}</span></td>
            <td>
              ${b.status === 'Pending' || b.status === 'Confirmed' ? `
                <button class="btn btn-danger btn-sm" onclick="adminCancelBooking(${b.id})">Cancel</button>
                <button class="btn btn-success btn-sm" onclick="adminCompleteBooking(${b.id})">Complete</button>
              ` : '-'}
            </td>
          </tr>
        `).join('');
      }
    }
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function adminCancelBooking(id) {
  if (!confirm('Cancel this booking as administrator?')) return;
  try {
    await API.put(`/api/bookings/${id}/status`, { status: 'Cancelled' });
    showToast('Booking cancelled by admin', 'info');
    await loadAdminBookings();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function adminCompleteBooking(id) {
  try {
    await API.put(`/api/bookings/${id}/status`, { status: 'Completed' });
    showToast('Booking marked completed', 'success');
    await loadAdminBookings();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

// ----------------- User Management -----------------
async function loadAdminUsers() {
  const table = document.getElementById('admin-users-table');
  const search = document.getElementById('admin-user-search')?.value || '';
  const role = document.getElementById('admin-user-role-filter')?.value || '';

  try {
    let url = '/api/users?';
    if (search) url += `&search=${encodeURIComponent(search)}`;
    if (role) url += `&role=${encodeURIComponent(role)}`;

    const users = await API.get(url);
    if (table) {
      table.innerHTML = users.map(u => `
        <tr>
          <td>${u.id}</td>
          <td><strong>${u.username}</strong></td>
          <td>${u.full_name}</td>
          <td>${u.email}</td>
          <td>${u.phone || '-'}</td>
          <td><span class="role-tag ${u.role.toLowerCase()}">${u.role}</span></td>
          <td>${u.is_active ? '<span class="status-pill available">Active</span>' : '<span class="status-pill offline">Deactivated</span>'}</td>
          <td>
            ${u.id !== currentAdmin.id ? `
              <button class="btn btn-outline btn-sm" onclick="toggleUserStatus(${u.id}, ${!u.is_active})">
                ${u.is_active ? 'Deactivate' : 'Activate'}
              </button>
            ` : '<em>Current Account</em>'}
          </td>
        </tr>
      `).join('');
    }
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function toggleUserStatus(userId, newStatus) {
  try {
    await API.put(`/api/users/${userId}/status`, { is_active: newStatus });
    showToast(`User account status updated.`, 'success');
    await loadAdminUsers();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

// ----------------- Parking History & Payments -----------------
async function loadAdminHistory() {
  const sessionsTable = document.getElementById('admin-sessions-table');
  const paymentsTable = document.getElementById('admin-payments-table');

  try {
    // Sessions
    const sessions = await API.get('/api/sessions/all');
    sessions.forEach(s => { gateSessionsMap[s.id] = s; });
    if (sessionsTable) {
      if (sessions.length === 0) {
        sessionsTable.innerHTML = '<tr><td colspan="12" class="text-muted" style="text-align:center;">No parking history found.</td></tr>';
      } else {
        sessionsTable.innerHTML = sessions.map(s => {
          const verStatus = s.verification_status || (s.in_side_verification ? 'Verification Required' : 'Pending');
          const fee = Number(s.total_amount || 0).toFixed(2);
          const mins = s.duration_minutes || 0;
          const st = s.status || 'Active';
          const paySt = s.payment_status || 'Unpaid';
          return `
          <tr>
            <td><strong>${escapeHtml(s.session_code)}</strong></td>
            <td><strong>${escapeHtml(s.coupon_id || '-')}</strong></td>
            <td>${escapeHtml(s.slot_number)}</td>
            <td>${escapeHtml(s.plate_number)} (${escapeHtml(s.vehicle_type)})</td>
            <td>${formatDateTime(s.entry_time)}</td>
            <td>${s.exit_time ? formatDateTime(s.exit_time) : (st === 'Active' ? 'Parked' : '-')}</td>
            <td>${mins} mins</td>
            <td>₹${fee}</td>
            <td><span class="status-pill ${statusPillClass(st)}">${escapeHtml(st)}</span></td>
            <td><span class="status-pill ${statusPillClass(verStatus)}">${escapeHtml(verStatus)}</span>${s.verified_by ? `<div style="font-size:0.72rem; color:var(--gray-500);">by ${escapeHtml(s.verified_by)}</div>` : ''}</td>
            <td><span class="status-pill ${statusPillClass(paySt)}">${escapeHtml(paySt)}</span></td>
            <td><button class="btn btn-outline btn-sm" onclick="openCouponModal(${s.id})">View / Print</button></td>
          </tr>
        `;
        }).join('');
      }
    }

    // Payments
    const payments = await API.get('/api/payments/all');
    if (paymentsTable) {
      if (payments.length === 0) {
        paymentsTable.innerHTML = '<tr><td colspan="7" class="text-muted" style="text-align:center;">No payment records found.</td></tr>';
      } else {
        paymentsTable.innerHTML = payments.map(p => `
          <tr>
            <td><strong>${escapeHtml(p.transaction_id)}</strong></td>
            <td>${escapeHtml(p.user_name || 'Guest')}</td>
            <td>${escapeHtml(p.payment_type)}</td>
            <td>${escapeHtml(p.payment_method)}</td>
            <td>₹${Number(p.amount || 0).toFixed(2)}</td>
            <td><span class="status-pill paid">${escapeHtml(p.payment_status || 'Paid')}</span></td>
            <td>${formatDateTime(p.paid_at)}</td>
          </tr>
        `).join('');
      }
    }
  } catch (err) {
    showToast(err.message, 'error');
  }
}

// ----------------- EV Charging Stations -----------------
async function loadAdminEV() {
  const stationsTable = document.getElementById('admin-ev-stations-table');
  const sessionsTable = document.getElementById('admin-ev-sessions-table');

  try {
    const stations = await API.get('/api/ev/stations');
    if (stationsTable) {
      stationsTable.innerHTML = stations.map(st => `
        <tr>
          <td><strong>${st.station_code}</strong></td>
          <td>${st.name}</td>
          <td>${st.floor}</td>
          <td>${st.connector_type} (${st.power_output_kw} kW)</td>
          <td>₹${st.hourly_rate.toFixed(2)}/hr</td>
          <td><span class="status-pill ${st.status.toLowerCase()}">${st.status}</span></td>
          <td>
            <button class="btn btn-outline btn-sm" onclick="toggleEVStatus(${st.id}, '${st.status === 'Available' ? 'Maintenance' : 'Available'}')">
              Set ${st.status === 'Available' ? 'Maintenance' : 'Available'}
            </button>
            <button class="btn btn-danger btn-sm" onclick="deleteEVStation(${st.id})">Delete</button>
          </td>
        </tr>
      `).join('');
    }

    const sessions = await API.get('/api/ev/sessions/all');
    if (sessionsTable) {
      sessionsTable.innerHTML = sessions.map(s => `
        <tr>
          <td><strong>${s.session_code}</strong></td>
          <td>${s.station_name}</td>
          <td>${s.user_name} (${s.plate_number})</td>
          <td>${formatDateTime(s.start_time)}</td>
          <td>${s.duration_minutes ? `${s.duration_minutes} mins` : 'Active'}</td>
          <td>${s.energy_consumed_kwh ? `${s.energy_consumed_kwh} kWh` : '-'}</td>
          <td>₹${s.total_amount.toFixed(2)}</td>
          <td><span class="status-pill ${s.status.toLowerCase()}">${s.status}</span></td>
        </tr>
      `).join('');
    }
  } catch (err) {
    showToast(err.message, 'error');
  }
}

document.addEventListener('DOMContentLoaded', () => {
  const addEVForm = document.getElementById('add-ev-station-form');
  if (addEVForm) {
    addEVForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const code = document.getElementById('ev-new-code').value.trim().toUpperCase();
      const name = document.getElementById('ev-new-name').value.trim();
      const conn = document.getElementById('ev-new-conn').value;
      const power = parseFloat(document.getElementById('ev-new-power').value);
      const floor = document.getElementById('ev-new-floor').value.trim();
      const rate = parseFloat(document.getElementById('ev-new-rate').value);

      try {
        await API.post('/api/ev/stations', {
          station_code: code,
          name: name,
          connector_type: conn,
          power_output_kw: power,
          floor: floor,
          hourly_rate: rate,
          status: 'Available'
        });
        showToast('EV Station added successfully!', 'success');
        addEVForm.reset();
        await loadAdminEV();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }
});

async function toggleEVStatus(id, newStatus) {
  try {
    await API.put(`/api/ev/stations/${id}`, { status: newStatus });
    showToast(`EV Station status changed to ${newStatus}`, 'success');
    await loadAdminEV();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function deleteEVStation(id) {
  if (!confirm('Delete this EV station?')) return;
  try {
    await API.delete(`/api/ev/stations/${id}`);
    showToast('EV Station deleted', 'success');
    await loadAdminEV();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

// ----------------- Helmet Inventory -----------------
async function loadAdminHelmets() {
  const table = document.getElementById('admin-helmets-table');
  const rentalsTable = document.getElementById('admin-rentals-table');

  try {
    const helmets = await API.get('/api/helmets');
    if (table) {
      table.innerHTML = helmets.map(h => `
        <tr>
          <td><strong>${h.helmet_code}</strong></td>
          <td>${h.size}</td>
          <td>${h.condition}</td>
          <td>₹${h.rental_price.toFixed(2)}</td>
          <td><span class="status-pill ${h.status.toLowerCase()}">${h.status}</span></td>
          <td>
            <button class="btn btn-outline btn-sm" onclick="toggleHelmetStatus(${h.id}, '${h.status === 'Available' ? 'Maintenance' : 'Available'}')">
              Set ${h.status === 'Available' ? 'Maintenance' : 'Available'}
            </button>
            <button class="btn btn-danger btn-sm" onclick="deleteHelmet(${h.id})">Delete</button>
          </td>
        </tr>
      `).join('');
    }

    const rentals = await API.get('/api/helmets/rentals/all');
    if (rentalsTable) {
      rentalsTable.innerHTML = rentals.map(r => `
        <tr>
          <td><strong>${r.rental_code}</strong></td>
          <td>${r.helmet_code} (${r.helmet_size})</td>
          <td>${r.user_name}</td>
          <td>${formatDateTime(r.request_time)}</td>
          <td>${r.rental_end ? formatDateTime(r.rental_end) : 'In Use'}</td>
          <td>₹${r.fee.toFixed(2)}</td>
          <td><span class="status-pill ${r.status.toLowerCase()}">${r.status}</span></td>
          <td>
            ${r.status === 'Active' ? `
              <button class="btn btn-success btn-sm" onclick="adminReturnHelmet(${r.id})">Process Return</button>
            ` : '-'}
          </td>
        </tr>
      `).join('');
    }
  } catch (err) {
    showToast(err.message, 'error');
  }
}

document.addEventListener('DOMContentLoaded', () => {
  const addHelmetForm = document.getElementById('add-helmet-form');
  if (addHelmetForm) {
    addHelmetForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const code = document.getElementById('hlm-new-code').value.trim().toUpperCase();
      const size = document.getElementById('hlm-new-size').value;
      const cond = document.getElementById('hlm-new-cond').value;
      const price = parseFloat(document.getElementById('hlm-new-price').value);

      try {
        await API.post('/api/helmets', {
          helmet_code: code,
          size: size,
          condition: cond,
          rental_price: price,
          status: 'Available'
        });
        showToast('Helmet added to inventory', 'success');
        addHelmetForm.reset();
        await loadAdminHelmets();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }
});

async function toggleHelmetStatus(id, newStatus) {
  try {
    await API.put(`/api/helmets/${id}`, { status: newStatus });
    showToast(`Helmet status set to ${newStatus}`, 'success');
    await loadAdminHelmets();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function deleteHelmet(id) {
  if (!confirm('Delete this helmet from inventory?')) return;
  try {
    await API.delete(`/api/helmets/${id}`);
    showToast('Helmet deleted', 'success');
    await loadAdminHelmets();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function adminReturnHelmet(id) {
  try {
    await API.post(`/api/helmets/rentals/${id}/return`, {});
    showToast('Helmet returned and inventory restored!', 'success');
    await loadAdminHelmets();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

// ----------------- CCTV & Security -----------------
async function loadAdminCCTV() {
  const camsGrid = document.getElementById('admin-cctv-grid');
  const logsTable = document.getElementById('admin-security-logs-table');

  try {
    const cams = await API.get('/api/security/cameras');
    if (camsGrid) {
      camsGrid.innerHTML = cams.map(c => `
        <div class="stat-card" style="border-left: 4px solid ${c.status === 'Active' ? 'var(--success)' : 'var(--danger)'};">
          <div style="display:flex; justify-content:space-between; align-items:center;">
            <strong>${c.camera_code}</strong>
            <span class="status-pill ${c.status.toLowerCase()}">${c.status}</span>
          </div>
          <div style="font-size:0.85rem; color:var(--gray-600); margin:0.5rem 0;">
            <strong>Location:</strong> ${c.location} (${c.floor})<br>
            <strong>Coverage:</strong> ${c.coverage_area}<br>
            <strong>IP:</strong> ${c.ip_address}
          </div>
          <div style="display:flex; gap:0.5rem; margin-top:0.5rem;">
            <button class="btn btn-outline btn-sm" onclick="toggleCameraStatus(${c.id}, '${c.status === 'Active' ? 'Offline' : 'Active'}')">
              Toggle ${c.status === 'Active' ? 'Offline' : 'Active'}
            </button>
            <button class="btn btn-danger btn-sm" onclick="deleteCamera(${c.id})">Delete</button>
          </div>
        </div>
      `).join('');
    }

    const logs = await API.get('/api/security/logs');
    if (logsTable) {
      logsTable.innerHTML = logs.map(l => `
        <tr>
          <td>${new Date(l.timestamp).toLocaleTimeString()}</td>
          <td>${l.camera_code || 'Facility'}</td>
          <td><strong>${l.event_type}</strong></td>
          <td>${l.details}</td>
          <td><span class="status-pill ${l.severity === 'Critical' ? 'occupied' : l.severity === 'Warning' ? 'reserved' : 'available'}">${l.severity}</span></td>
        </tr>
      `).join('');
    }
  } catch (err) {
    showToast(err.message, 'error');
  }
}

document.addEventListener('DOMContentLoaded', () => {
  const addCamForm = document.getElementById('add-camera-form');
  if (addCamForm) {
    addCamForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const code = document.getElementById('cam-new-code').value.trim().toUpperCase();
      const loc = document.getElementById('cam-new-loc').value.trim();
      const floor = document.getElementById('cam-new-floor').value.trim();
      const cov = document.getElementById('cam-new-cov').value.trim();
      const ip = document.getElementById('cam-new-ip').value.trim();

      try {
        await API.post('/api/security/cameras', {
          camera_code: code,
          location: loc,
          floor: floor,
          coverage_area: cov,
          ip_address: ip,
          status: 'Active'
        });
        showToast('Camera added successfully', 'success');
        addCamForm.reset();
        await loadAdminCCTV();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }

  const addSecLogForm = document.getElementById('add-security-log-form');
  if (addSecLogForm) {
    addSecLogForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const type = document.getElementById('log-new-type').value;
      const severity = document.getElementById('log-new-sev').value;
      const details = document.getElementById('log-new-details').value.trim();

      try {
        await API.post('/api/security/logs', {
          event_type: type,
          severity: severity,
          details: details
        });
        showToast('Security incident log recorded', 'success');
        addSecLogForm.reset();
        await loadAdminCCTV();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }
});

async function toggleCameraStatus(id, newStatus) {
  try {
    await API.put(`/api/security/cameras/${id}`, { status: newStatus });
    showToast(`Camera status updated to ${newStatus}`, 'success');
    await loadAdminCCTV();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function deleteCamera(id) {
  if (!confirm('Delete this camera entry?')) return;
  try {
    await API.delete(`/api/security/cameras/${id}`);
    showToast('Camera removed', 'success');
    await loadAdminCCTV();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

// ----------------- Guard & Staff Duty -----------------
async function loadAdminStaff() {
  const staffTable = document.getElementById('admin-staff-table');
  const dutySelect = document.getElementById('duty-staff-select');
  const logsTable = document.getElementById('admin-duty-logs-table');

  try {
    const staff = await API.get('/api/staff');
    if (staffTable) {
      staffTable.innerHTML = staff.map(s => `
        <tr>
          <td><strong>${s.badge_number}</strong></td>
          <td>${s.name}</td>
          <td>${s.role}</td>
          <td>${s.contact_number}</td>
          <td>${s.assigned_zone}</td>
          <td><span class="status-pill ${s.status === 'On Duty' ? 'onduty' : 'offduty'}">${s.status}</span></td>
          <td>
            <button class="btn btn-outline btn-sm" onclick="toggleStaffDutyQuick(${s.id}, '${s.status}')">
              ${s.status === 'On Duty' ? 'Set Off Duty' : 'Set On Duty'}
            </button>
            <button class="btn btn-danger btn-sm" onclick="deleteStaffMember(${s.id})">Delete</button>
          </td>
        </tr>
      `).join('');
    }

    if (dutySelect) {
      dutySelect.innerHTML = '<option value="">-- Select Staff Member --</option>' +
        staff.map(s => `<option value="${s.id}">${s.name} (${s.badge_number} - ${s.role})</option>`).join('');
    }

    const dutyLogs = await API.get('/api/staff/duty-logs');
    if (logsTable) {
      logsTable.innerHTML = dutyLogs.map(dl => `
        <tr>
          <td><strong>${dl.staff_name}</strong></td>
          <td>${dl.shift_name}</td>
          <td>${formatDateTime(dl.duty_start)}</td>
          <td>${dl.duty_end ? formatDateTime(dl.duty_end) : '<span class="status-pill onduty">Active Shift</span>'}</td>
          <td>${dl.notes || '-'}</td>
          <td>
            ${!dl.duty_end ? `
              <button class="btn btn-primary btn-sm" onclick="checkOutStaffDuty(${dl.id})">Check Out Shift</button>
            ` : '-'}
          </td>
        </tr>
      `).join('');
    }
  } catch (err) {
    showToast(err.message, 'error');
  }
}

document.addEventListener('DOMContentLoaded', () => {
  const addStaffForm = document.getElementById('add-staff-form');
  if (addStaffForm) {
    addStaffForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const name = document.getElementById('staff-new-name').value.trim();
      const badge = document.getElementById('staff-new-badge').value.trim().toUpperCase();
      const role = document.getElementById('staff-new-role').value;
      const contact = document.getElementById('staff-new-contact').value.trim();
      const zone = document.getElementById('staff-new-zone').value.trim();

      try {
        await API.post('/api/staff', {
          name: name,
          badge_number: badge,
          role: role,
          contact_number: contact,
          assigned_zone: zone,
          status: 'On Duty'
        });
        showToast(`Staff member ${name} added!`, 'success');
        addStaffForm.reset();
        await loadAdminStaff();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }

  const checkInDutyForm = document.getElementById('checkin-duty-form');
  if (checkInDutyForm) {
    checkInDutyForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const staffId = parseInt(document.getElementById('duty-staff-select').value);
      const shift = document.getElementById('duty-shift-name').value;
      const notes = document.getElementById('duty-notes').value.trim();

      if (!staffId) {
        showToast('Please select a staff member', 'error');
        return;
      }

      try {
        await API.post('/api/staff/check-in', {
          staff_id: staffId,
          shift_name: shift,
          notes: notes
        });
        showToast('Guard checked in for duty shift!', 'success');
        checkInDutyForm.reset();
        await loadAdminStaff();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }
});

async function checkOutStaffDuty(dutyLogId) {
  try {
    await API.post(`/api/staff/duty-logs/${dutyLogId}/check-out`, { notes: 'Shift concluded' });
    showToast('Guard duty checked out successfully.', 'info');
    await loadAdminStaff();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function toggleStaffDutyQuick(staffId, curStatus) {
  const newSt = curStatus === 'On Duty' ? 'Off Duty' : 'On Duty';
  try {
    await API.put(`/api/staff/${staffId}`, { status: newSt });
    showToast(`Staff status updated to ${newSt}`, 'success');
    await loadAdminStaff();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function deleteStaffMember(staffId) {
  if (!confirm('Remove this staff member?')) return;
  try {
    await API.delete(`/api/staff/${staffId}`);
    showToast('Staff member deleted', 'success');
    await loadAdminStaff();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

// ----------------- Emergency Desk -----------------
async function loadAdminEmergency() {
  const table = document.getElementById('admin-emergencies-table');
  const emSlotsTable = document.getElementById('admin-emergency-slots-table');
  try {
    const [list, emSlots] = await Promise.all([
      API.get('/api/emergency/all'),
      API.get('/api/emergency/reserved-slots').catch(() => [])
    ]);

    if (emSlotsTable) {
      emSlotsTable.innerHTML = emSlots.length === 0
        ? '<tr><td colspan="5" class="text-muted" style="text-align:center;">No dedicated emergency slots configured.</td></tr>'
        : emSlots.map(sl => {
            const detail = sl.active_vehicle_plate
              ? `Parked: <strong>${escapeHtml(sl.active_vehicle_plate)}</strong> (${escapeHtml(sl.active_service || sl.emergency_service_type)}) &bull; Coupon: ${escapeHtml(sl.active_coupon_id || '-')}`
              : sl.active_booking_plate
                ? `Reserved Booking: <strong>${escapeHtml(sl.active_booking_plate)}</strong> (${escapeHtml(sl.active_booking_code)}) &bull; Auth: ${escapeHtml(sl.active_booking_auth || '-')}`
                : 'Ready for Priority Emergency Dispatch';
            return `
              <tr>
                <td><strong>${escapeHtml(sl.slot_number)}</strong></td>
                <td>${escapeHtml(sl.floor)}</td>
                <td>${escapeHtml(sl.emergency_service_type)}</td>
                <td><span class="status-pill ${statusPillClass(sl.status)}">${escapeHtml(sl.status)}</span></td>
                <td style="font-size:0.85rem;">${detail}</td>
              </tr>
            `;
          }).join('');
    }

    if (table) {
      if (list.length === 0) {
        table.innerHTML = '<tr><td colspan="7" class="text-muted" style="text-align:center;">No emergency reports logged.</td></tr>';
      } else {
        table.innerHTML = list.map(r => `
          <tr>
            <td><strong>${r.report_type}</strong></td>
            <td>${r.reporter_name} (${r.reporter_phone})</td>
            <td>${r.location}</td>
            <td>${r.vehicle_plate || '-'}</td>
            <td>${r.description}</td>
            <td><span class="status-pill ${r.status.toLowerCase()}">${r.status}</span></td>
            <td>
              <button class="btn btn-outline btn-sm" onclick="openEmergencyResponseModal(${r.id}, '${r.status}', '${r.response_notes ? r.response_notes.replace(/'/g, "\\'") : ''}')">
                Manage
              </button>
            </td>
          </tr>
        `).join('');
      }
    }
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function openEmergencyResponseModal(id, curStatus, existingNotes) {
  const modal = document.getElementById('emergency-update-modal');
  if (!modal) return;
  document.getElementById('em-update-id').value = id;
  document.getElementById('em-update-status').value = curStatus;
  document.getElementById('em-update-notes').value = '';
  document.getElementById('em-existing-notes').innerText = existingNotes || 'No notes logged yet.';
  modal.classList.add('active');
}

function closeEmergencyResponseModal() {
  const modal = document.getElementById('emergency-update-modal');
  if (modal) modal.classList.remove('active');
}

document.addEventListener('DOMContentLoaded', () => {
  const emUpdateForm = document.getElementById('emergency-update-form');
  if (emUpdateForm) {
    emUpdateForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const id = parseInt(document.getElementById('em-update-id').value);
      const status = document.getElementById('em-update-status').value;
      const notes = document.getElementById('em-update-notes').value.trim();

      try {
        await API.put(`/api/emergency/${id}`, {
          status: status,
          response_notes: notes
        });
        showToast('Emergency record updated!', 'success');
        closeEmergencyResponseModal();
        await loadAdminEmergency();
        await loadOverviewStats();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }
});

// ----------------- System Rates & Settings -----------------
async function loadAdminSettings() {
  try {
    const settings = await API.get('/api/settings');
    settings.forEach(s => {
      const el = document.getElementById(`setting-${s.key}`);
      if (el) el.value = s.value;
    });
  } catch (err) {
    showToast(err.message, 'error');
  }
}

document.addEventListener('DOMContentLoaded', () => {
  const settingsForm = document.getElementById('admin-settings-form');
  if (settingsForm) {
    settingsForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const payload = {
        rate_car_hourly: document.getElementById('setting-rate_car_hourly').value,
        rate_bike_hourly: document.getElementById('setting-rate_bike_hourly').value,
        rate_ev_hourly: document.getElementById('setting-rate_ev_hourly').value,
        rate_truck_hourly: document.getElementById('setting-rate_truck_hourly').value,
        rate_grace_period_mins: document.getElementById('setting-rate_grace_period_mins').value,
        rate_helmet_flat: document.getElementById('setting-rate_helmet_flat').value,
        facility_name: document.getElementById('setting-facility_name').value,
        emergency_helpline: document.getElementById('setting-emergency_helpline').value,
        medical_first_aid_contact: document.getElementById('setting-medical_first_aid_contact').value,
        emergency_national_erss: document.getElementById('setting-emergency_national_erss').value,
        emergency_police_number: document.getElementById('setting-emergency_police_number').value,
        emergency_ambulance_number: document.getElementById('setting-emergency_ambulance_number').value,
        emergency_fire_number: document.getElementById('setting-emergency_fire_number').value,
        emergency_highway_helpline: document.getElementById('setting-emergency_highway_helpline').value,
        announcement: document.getElementById('setting-announcement').value
      };

      try {
        await API.put('/api/settings', { settings: payload });
        showToast('System configuration & parking rates saved!', 'success');
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }
});

// ----------------- Reports & Analytics -----------------
async function loadAdminReports() {
  try {
    const summary = await API.get('/api/reports/summary');
    const floorTable = document.getElementById('report-floor-table');
    const revTable = document.getElementById('report-revenue-table');
    const methodTable = document.getElementById('report-method-table');

    if (floorTable) {
      floorTable.innerHTML = summary.floor_occupancy.map(f => `
        <tr>
          <td><strong>${f.floor}</strong></td>
          <td>${f.total}</td>
          <td>${f.available}</td>
          <td>${f.occupied}</td>
          <td><strong>${f.occupancy_rate}%</strong></td>
        </tr>
      `).join('');
    }

    if (revTable) {
      revTable.innerHTML = summary.revenue_breakdown.map(r => `
        <tr>
          <td><strong>${r.type}</strong></td>
          <td>${r.count}</td>
          <td>₹${r.amount.toFixed(2)}</td>
        </tr>
      `).join('');
    }

    if (methodTable) {
      methodTable.innerHTML = summary.payment_methods.map(m => `
        <tr>
          <td><strong>${m.method}</strong></td>
          <td>${m.count}</td>
          <td>₹${m.amount.toFixed(2)}</td>
        </tr>
      `).join('');
    }
  } catch (err) {
    showToast(err.message, 'error');
  }
}

// ----------------- Guard Activities & Traffic Monitor -----------------
async function loadAdminTraffic() {
  try {
    const [traffic, logs] = await Promise.all([
      API.get('/api/traffic/status'),
      API.get('/api/traffic/guard-activities?limit=60')
    ]);

    document.getElementById('adm-tr-congestion').innerText = traffic.congestion_level;
    document.getElementById('adm-tr-mode').innerText = `Mode: ${traffic.flow_mode}`;
    document.getElementById('adm-tr-entry-q').innerText = traffic.entry_queue_count;
    document.getElementById('adm-tr-entry-lane').innerText = traffic.entry_lane_status;
    document.getElementById('adm-tr-exit-q').innerText = traffic.exit_queue_count;
    document.getElementById('adm-tr-exit-lane').innerText = traffic.exit_lane_status;
    document.getElementById('adm-tr-slots').innerText = `${traffic.available_slots} / ${traffic.occupied_slots}`;
    document.getElementById('adm-tr-side').innerText = `Side Area: ${traffic.side_verification_count} waiting`;

    const alertsBox = document.getElementById('admin-traffic-alerts');
    if (alertsBox) {
      if (traffic.alerts && traffic.alerts.length > 0) {
        alertsBox.innerHTML = traffic.alerts.map(a => `<div class="alert alert-warning" style="margin-bottom:0.5rem;">&#9888; ${escapeHtml(a)}</div>`).join('');
      } else {
        alertsBox.innerHTML = '<div class="alert alert-success" style="margin-bottom:0;">&#10003; All lanes clear. No traffic congestion alerts.</div>';
      }
    }

    const table = document.getElementById('admin-guard-activities-table');
    if (table) {
      table.innerHTML = logs.length === 0
        ? '<tr><td colspan="9" class="text-muted" style="text-align:center;">No guard activities logged yet.</td></tr>'
        : logs.map(l => `
            <tr>
              <td>${formatDateTime(l.created_at)}</td>
              <td>${escapeHtml(l.guard_name)}</td>
              <td><strong>${escapeHtml(l.action_type)}</strong></td>
              <td>${escapeHtml(l.lane)}</td>
              <td>${escapeHtml(l.plate_number || '-')}</td>
              <td>${escapeHtml(l.coupon_id || '-')}</td>
              <td>${escapeHtml(l.slot_number || '-')}</td>
              <td><span class="status-pill ${statusPillClass(l.traffic_status)}">${escapeHtml(l.traffic_status)}</span></td>
              <td style="font-size:0.8rem;">${escapeHtml(l.details)}</td>
            </tr>
          `).join('');
    }
  } catch (err) {
    showToast(err.message, 'error');
  }
}

