// Security Guard & Attendant Dashboard Script
let currentGuard = null;
const guardSessionsMap = {};

function gEscape(val) {
  if (val === null || val === undefined) return '';
  return String(val)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

document.addEventListener('DOMContentLoaded', async () => {
  try {
    currentGuard = await API.get('/api/auth/me');
    if (currentGuard.role !== 'GUARD' && currentGuard.role !== 'ADMIN') {
      API.clearAuth();
      window.location.href = '/guard-login';
      return;
    }
    document.getElementById('guard-display-name').innerText = currentGuard.full_name;
  } catch (e) {
    API.clearAuth();
    window.location.href = '/guard-login';
    return;
  }

  const navLinks = document.querySelectorAll('.sidebar-menu .nav-link');
  navLinks.forEach(link => {
    link.addEventListener('click', () => {
      navLinks.forEach(l => l.classList.remove('active'));
      link.classList.add('active');
      const targetTab = link.getAttribute('data-tab');
      document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
      const panel = document.getElementById(targetTab);
      if (panel) panel.classList.add('active');

      if (targetTab === 'guard-tab-gate') loadGuardGate();
      if (targetTab === 'guard-tab-traffic') loadGuardTraffic();
      if (targetTab === 'guard-tab-activity') loadGuardActivities();
    });
  });

  document.getElementById('btn-guard-logout').addEventListener('click', () => API.logout());

  await loadGuardGate();
  await loadGuardTraffic();
});

async function loadGuardGate() {
  const slotSelect = document.getElementById('g-slot-id');
  const activeTable = document.getElementById('guard-active-sessions');
  const queueTable = document.getElementById('guard-verification-queue');

  try {
    const [slots, sessions, queue, traffic] = await Promise.all([
      API.get('/api/slots?is_active=true&status=Available'),
      API.get('/api/sessions/all?status=Active'),
      API.get('/api/sessions/verification-queue'),
      API.get('/api/traffic/status').catch(() => null)
    ]);

    if (slotSelect) {
      slotSelect.innerHTML = '<option value="">-- Select Available Slot --</option>' +
        slots.map(s => `<option value="${s.id}">${gEscape(s.slot_number)} (${gEscape(s.floor)} - ${gEscape(s.slot_type)})</option>`).join('');
    }

    const banner = document.getElementById('guard-congestion-banner');
    if (banner && traffic) {
      if (traffic.alerts && traffic.alerts.length > 0) {
        banner.style.display = 'flex';
        banner.innerText = traffic.alerts[0];
      } else {
        banner.style.display = 'none';
      }
    }

    sessions.forEach(s => { guardSessionsMap[s.id] = s; });
    if (activeTable) {
      if (sessions.length === 0) {
        activeTable.innerHTML = '<tr><td colspan="6" class="text-muted" style="text-align:center;">No active parked vehicles.</td></tr>';
      } else {
        activeTable.innerHTML = sessions.map(s => `
          <tr>
            <td><strong>${gEscape(s.coupon_id || s.session_code)}</strong></td>
            <td><strong>${gEscape(s.slot_number)}</strong></td>
            <td><strong>${gEscape(s.plate_number)}</strong></td>
            <td>${gEscape(s.vehicle_type)}</td>
            <td>${formatDateTime(s.entry_time)}</td>
            <td style="white-space:nowrap;">
              <button class="btn btn-outline btn-sm" onclick="openGuardCouponModal(${s.id})">Coupon</button>
              <button class="btn btn-success btn-sm" onclick="prefillGuardExit(${s.id})">Exit</button>
            </td>
          </tr>
        `).join('');
      }
    }

    queue.forEach(s => { guardSessionsMap[s.id] = s; });
    if (queueTable) {
      if (queue.length === 0) {
        queueTable.innerHTML = '<tr><td colspan="5" class="text-muted" style="text-align:center;">Side verification area clear.</td></tr>';
      } else {
        queueTable.innerHTML = queue.map(s => `
          <tr>
            <td><strong>${gEscape(s.coupon_id || s.session_code)}</strong></td>
            <td>${gEscape(s.verification_stage || 'Gate')}</td>
            <td>Entry: <strong>${gEscape(s.plate_number)}</strong>${s.exit_plate_number ? `<br>Exit: <strong>${gEscape(s.exit_plate_number)}</strong>` : ''}</td>
            <td style="font-size:0.8rem;">${gEscape(s.verification_reason || '-')}</td>
            <td><button class="btn btn-admin btn-sm" onclick="openGuardVerifyModal(${s.id})">Verify</button></td>
          </tr>
        `).join('');
      }
    }
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function prefillGuardExit(sessionId) {
  const s = guardSessionsMap[sessionId];
  if (!s) return;
  document.getElementById('g-exit-coupon').value = s.coupon_id || '';
  document.getElementById('g-exit-slot').value = s.slot_number || '';
  document.getElementById('g-exit-plate').focus();
}

function openGuardCouponModal(sessionId) {
  const s = guardSessionsMap[sessionId];
  if (!s) return;
  document.getElementById('g-cpn-id').innerText = s.coupon_id || s.session_code;
  document.getElementById('g-cpn-plate').innerText = s.plate_number;
  document.getElementById('g-cpn-slot').innerText = `${s.slot_number} (${s.slot_floor || ''})`;
  document.getElementById('g-cpn-entry').innerText = formatDateTime(s.entry_time);
  document.getElementById('g-cpn-status').innerText = s.verification_status || 'Verified';
  document.getElementById('g-coupon-modal').classList.add('active');
}

function closeGuardCouponModal() {
  document.getElementById('g-coupon-modal').classList.remove('active');
}

function printGuardCoupon() {
  const area = document.getElementById('g-coupon-printable');
  if (!area) return;
  const win = window.open('', '_blank', 'width=460,height=520');
  if (!win) { window.print(); return; }
  win.document.write(`<!DOCTYPE html><html><head><title>Parking Coupon</title></head><body style="font-family:Arial,sans-serif;padding:20px;">${area.innerHTML}</body></html>`);
  win.document.close();
  win.focus();
  win.print();
}

document.addEventListener('DOMContentLoaded', () => {
  const entryForm = document.getElementById('guard-entry-form');
  if (entryForm) {
    entryForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const slotId = parseInt(document.getElementById('g-slot-id').value);
      const plate = document.getElementById('g-plate').value.trim().toUpperCase();
      const unreadable = document.getElementById('g-plate-unreadable').checked;
      const type = document.getElementById('g-type').value;
      const notes = document.getElementById('g-notes').value.trim();

      if (!slotId) { showToast('Select an available parking slot', 'error'); return; }
      if (!plate && !unreadable) { showToast('Enter vehicle registration number', 'error'); return; }

      try {
        const isEm = document.getElementById('g-is-emergency')?.checked || false;
        const emSvc = document.getElementById('g-em-service')?.value || null;
        const res = await API.post('/api/sessions/check-in', {
          slot_id: slotId,
          plate_number: plate,
          vehicle_type: type,
          is_emergency: isEm,
          emergency_service_type: isEm ? emSvc : null,
          notes: notes,
          plate_unreadable: unreadable
        });
        guardSessionsMap[res.id] = res;
        showToast(
          res.verification_status === 'Verification Required'
            ? `Verification Required! Routed to Side Area. Coupon: ${res.coupon_id}`
            : `Entry recorded! Coupon: ${res.coupon_id}`,
          res.verification_status === 'Verification Required' ? 'info' : 'success'
        );
        entryForm.reset();
        const gEmWrap = document.getElementById('g-em-svc-wrap');
        if (gEmWrap) gEmWrap.style.display = 'none';
        openGuardCouponModal(res.id);
        await loadGuardGate();
        await loadGuardTraffic();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }

  const exitForm = document.getElementById('guard-exit-form');
  if (exitForm) {
    exitForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const couponId = document.getElementById('g-exit-coupon').value.trim().toUpperCase();
      const plate = document.getElementById('g-exit-plate').value.trim().toUpperCase();
      const slotNum = document.getElementById('g-exit-slot').value.trim().toUpperCase();
      const unreadable = document.getElementById('g-exit-unreadable').checked;
      const paymentMethod = document.getElementById('g-exit-payment').value;

      if (!couponId) { showToast('Enter Coupon ID', 'error'); return; }
      if (!plate && !unreadable) { showToast('Enter vehicle number plate', 'error'); return; }

      try {
        const res = await API.post('/api/sessions/verify-exit', {
          coupon_id: couponId,
          plate_number: plate,
          slot_number: slotNum || null,
          payment_method: paymentMethod,
          plate_unreadable: unreadable
        });
        showToast(
          res.verification_status === 'Verification Required'
            ? 'Verification Required! Routed to Side Verification Area; exit lane clear.'
            : `Exit completed! Slot ${res.slot_number} is now Available. Fee: ₹${res.total_amount.toFixed(2)}`,
          res.verification_status === 'Verification Required' ? 'info' : 'success'
        );
        exitForm.reset();
        await loadGuardGate();
        await loadGuardTraffic();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }

  const tqForm = document.getElementById('traffic-queue-form');
  if (tqForm) {
    tqForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        await API.post('/api/traffic/queue', {
          lane: document.getElementById('tq-lane').value,
          plate_number: document.getElementById('tq-plate').value.trim().toUpperCase(),
          vehicle_type: document.getElementById('tq-type').value,
          coupon_id: document.getElementById('tq-coupon').value.trim().toUpperCase() || null
        });
        showToast('Vehicle added to lane queue', 'success');
        tqForm.reset();
        await loadGuardTraffic();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }
});

async function openGuardVerifyModal(sessionId) {
  const s = guardSessionsMap[sessionId];
  if (!s) return;
  const stage = s.verification_stage || 'Entry';
  document.getElementById('gv-session-id').value = s.id;
  document.getElementById('gv-stage').value = stage;
  document.getElementById('gv-coupon').innerText = s.coupon_id || s.session_code;
  document.getElementById('gv-stage-disp').innerText = stage;
  document.getElementById('gv-entry-plate').innerText = s.plate_number;
  document.getElementById('gv-exit-plate').innerText = s.exit_plate_number || '-';
  document.getElementById('gv-reason').innerText = s.verification_reason || '-';
  document.getElementById('gv-corrected-plate').value = '';
  document.getElementById('gv-notes').value = '';

  const slotGroup = document.getElementById('gv-slot-group');
  if (stage === 'Entry') {
    slotGroup.style.display = 'block';
    const slots = await API.get('/api/slots?is_active=true&status=Available');
    document.getElementById('gv-slot-id').innerHTML = slots.map(sl =>
      `<option value="${sl.id}" ${sl.id === s.slot_id ? 'selected' : ''}>${gEscape(sl.slot_number)} (${gEscape(sl.floor)})</option>`
    ).join('');
  } else {
    slotGroup.style.display = 'none';
  }
  document.getElementById('g-verify-modal').classList.add('active');
}

function closeGuardVerifyModal() {
  document.getElementById('g-verify-modal').classList.remove('active');
}

async function submitGuardSideVerify(action) {
  const sessionId = parseInt(document.getElementById('gv-session-id').value);
  const stage = document.getElementById('gv-stage').value;
  const corrected = document.getElementById('gv-corrected-plate').value.trim().toUpperCase();
  const slotIdVal = document.getElementById('gv-slot-id').value;
  const notes = document.getElementById('gv-notes').value.trim();

  const payload = {
    action: action,
    corrected_plate_number: corrected || null,
    notes: notes || null
  };
  if (stage === 'Entry' && slotIdVal) payload.slot_id = parseInt(slotIdVal);

  try {
    await API.post(`/api/sessions/${sessionId}/verify`, payload);
    showToast(`${stage} ${action.toLowerCase()}ed!`, 'success');
    closeGuardVerifyModal();
    await loadGuardGate();
    await loadGuardTraffic();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function loadGuardTraffic() {
  try {
    const t = await API.get('/api/traffic/status');
    document.getElementById('tr-congestion-level').innerText = t.congestion_level;
    document.getElementById('tr-flow-mode').innerText = `Mode: ${t.flow_mode}`;
    document.getElementById('tr-entry-count').innerText = t.entry_queue_count;
    document.getElementById('tr-entry-lane').innerText = t.entry_lane_status;
    document.getElementById('tr-exit-count').innerText = t.exit_queue_count;
    document.getElementById('tr-exit-lane').innerText = t.exit_lane_status;
    document.getElementById('tr-slots-summary').innerText = `${t.available_slots} / ${t.occupied_slots}`;
    document.getElementById('tr-occupancy-pct').innerText = `${t.occupancy_percent}% occupied (${t.total_slots} total)`;

    const alertsBox = document.getElementById('traffic-alerts-box');
    if (alertsBox) {
      if (t.alerts && t.alerts.length > 0) {
        alertsBox.innerHTML = t.alerts.map(a => `<div class="alert alert-warning" style="margin-bottom:0.5rem;">&#9888; ${gEscape(a)}</div>`).join('');
      } else {
        alertsBox.innerHTML = '<div class="alert alert-success" style="margin-bottom:0;">&#10003; Traffic flowing smoothly. Entry &amp; exit lanes are clear.</div>';
      }
    }

    const entryTable = document.getElementById('tr-entry-queue-table');
    if (entryTable) {
      entryTable.innerHTML = t.entry_queue.length === 0
        ? '<tr><td colspan="3" class="text-muted" style="text-align:center;">Entry queue empty.</td></tr>'
        : t.entry_queue.map(q => `
            <tr>
              <td><strong>${gEscape(q.plate_number)}</strong></td>
              <td>${gEscape(q.vehicle_type)}</td>
              <td style="white-space:nowrap;">
                <button class="btn btn-success btn-sm" onclick="handleQueueAction(${q.id}, 'Clear')">Clear</button>
                <button class="btn btn-outline btn-sm" onclick="handleQueueAction(${q.id}, 'Divert to Side Area')">Side Area</button>
              </td>
            </tr>
          `).join('');
    }

    const exitTable = document.getElementById('tr-exit-queue-table');
    if (exitTable) {
      exitTable.innerHTML = t.exit_queue.length === 0
        ? '<tr><td colspan="3" class="text-muted" style="text-align:center;">Exit queue empty.</td></tr>'
        : t.exit_queue.map(q => `
            <tr>
              <td><strong>${gEscape(q.plate_number)}</strong></td>
              <td>${gEscape(q.coupon_id || '-')}</td>
              <td style="white-space:nowrap;">
                <button class="btn btn-success btn-sm" onclick="handleQueueAction(${q.id}, 'Clear')">Clear</button>
                <button class="btn btn-outline btn-sm" onclick="handleQueueAction(${q.id}, 'Divert to Side Area')">Side Area</button>
              </td>
            </tr>
          `).join('');
    }
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function handleQueueAction(itemId, action) {
  try {
    await API.post(`/api/traffic/queue/${itemId}/action`, { action: action });
    showToast(`Vehicle marked: ${action}`, 'success');
    await loadGuardTraffic();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function setTrafficFlow(mode, unblock) {
  try {
    await API.post('/api/traffic/lane-flow', { flow_mode: mode, unblock_lanes: unblock });
    showToast(unblock ? 'Stalled vehicles diverted to Side Area; lanes unblocked!' : `Flow mode updated to ${mode}`, 'success');
    await loadGuardTraffic();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function loadGuardActivities() {
  const table = document.getElementById('guard-activity-table');
  if (!table) return;
  try {
    const logs = await API.get('/api/traffic/guard-activities?limit=50');
    table.innerHTML = logs.length === 0
      ? '<tr><td colspan="8" class="text-muted" style="text-align:center;">No guard activities recorded yet.</td></tr>'
      : logs.map(l => `
          <tr>
            <td>${formatDateTime(l.created_at)}</td>
            <td>${gEscape(l.guard_name)}</td>
            <td><strong>${gEscape(l.action_type)}</strong></td>
            <td>${gEscape(l.lane)}</td>
            <td>${gEscape(l.plate_number || '-')}</td>
            <td>${gEscape(l.coupon_id || '-')}</td>
            <td>${gEscape(l.slot_number || '-')}</td>
            <td style="font-size:0.8rem;">${gEscape(l.details)}</td>
          </tr>
        `).join('');
  } catch (err) {
    showToast(err.message, 'error');
  }
}
