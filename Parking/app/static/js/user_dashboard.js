// User Dashboard JavaScript Interactivity
let currentUser = null;
let userVehicles = [];
let allSlots = [];
const userSessionsMap = {};

document.addEventListener('DOMContentLoaded', async () => {
  // 1. Verify User Session
  try {
    currentUser = await API.get('/api/auth/me');
    document.getElementById('user-display-name').innerText = currentUser.full_name;
    document.getElementById('profile-name').innerText = currentUser.full_name;
    document.getElementById('profile-username').innerText = currentUser.username;
    document.getElementById('profile-email').innerText = currentUser.email;
    document.getElementById('profile-phone').innerText = currentUser.phone || 'Not provided';
    document.getElementById('profile-created').innerText = formatDate(currentUser.created_at);
  } catch (e) {
    API.clearAuth();
    window.location.href = '/login';
    return;
  }

  // 2. Setup Navigation Tabs
  const navLinks = document.querySelectorAll('.sidebar-menu .nav-link');
  navLinks.forEach(link => {
    link.addEventListener('click', async () => {
      navLinks.forEach(l => l.classList.remove('active'));
      link.classList.add('active');

      const targetTab = link.getAttribute('data-tab');
      document.querySelectorAll('.tab-panel').forEach(panel => {
        panel.classList.remove('active');
      });
      const activePanel = document.getElementById(targetTab);
      if (activePanel) activePanel.classList.add('active');

      // Refresh specific tab data
      if (targetTab === 'tab-slots') loadSlots();
      if (targetTab === 'tab-vehicles') loadVehicles();
      if (targetTab === 'tab-booking') await prepareBookingTab();
      if (targetTab === 'tab-my-bookings') loadMyBookings();
      if (targetTab === 'tab-sessions') loadMySessions();
      if (targetTab === 'tab-ev') loadEVBay();
      if (targetTab === 'tab-helmets') loadHelmets();
      if (targetTab === 'tab-emergency') loadEmergencyTab();
    });
  });

  // Logout button
  document.getElementById('btn-logout').addEventListener('click', () => {
    API.logout();
  });

  // Initial loads
  await loadVehicles();
  await loadSlots();
  await prepareBookingTab();
  await loadMySessions();
  loadEmergencyInfo();

  // Set default datetime inputs to now + 1 hour
  setupDateTimePickers();
});

// Setup DateTime pickers
function setupDateTimePickers() {
  const startInput = document.getElementById('book-start');
  const endInput = document.getElementById('book-end');
  if (startInput && endInput) {
    const now = new Date();
    now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
    startInput.min = now.toISOString().slice(0, 16);
    startInput.value = now.toISOString().slice(0, 16);

    const later = new Date(Date.now() + 2 * 3600 * 1000);
    later.setMinutes(later.getMinutes() - later.getTimezoneOffset());
    endInput.min = now.toISOString().slice(0, 16);
    endInput.value = later.toISOString().slice(0, 16);

    startInput.addEventListener('change', calculateBookingEstimate);
    endInput.addEventListener('change', calculateBookingEstimate);
  }
}

// ----------------- Slots Explorer -----------------
async function loadSlots() {
  const floor = document.getElementById('slot-floor-filter')?.value || '';
  const type = document.getElementById('slot-type-filter')?.value || '';
  const status = document.getElementById('slot-status-filter')?.value || '';
  const search = document.getElementById('slot-search-input')?.value || '';

  const container = document.getElementById('slots-grid');
  if (!container) return;
  container.innerHTML = '<p class="text-muted">Loading parking slots...</p>';

  try {
    let url = `/api/slots?is_active=true`;
    if (floor) url += `&floor=${encodeURIComponent(floor)}`;
    if (type) url += `&slot_type=${encodeURIComponent(type)}`;
    if (status) url += `&status=${encodeURIComponent(status)}`;
    if (search) url += `&search=${encodeURIComponent(search)}`;

    allSlots = await API.get(url);
    if (allSlots.length === 0) {
      container.innerHTML = '<p class="text-muted">No parking slots found matching criteria.</p>';
      return;
    }

    container.innerHTML = allSlots.map(s => {
      const stClass = s.status.toLowerCase();
      const isAvailable = s.status === 'Available';
      const emBadge = s.is_emergency_only ? `<div style="font-size:0.72rem; color:#b91c1c; font-weight:700; margin-top:0.2rem;">&#128680; Emergency Only (${s.emergency_service_type || 'Authorized'})</div>` : '';
      return `
        <div class="slot-card ${stClass}">
          <div>
            <div style="display:flex; justify-content:space-between; align-items:center;">
              <span class="slot-number">${s.slot_number}</span>
              <span class="status-pill ${stClass}">${s.status}</span>
            </div>
            <div class="slot-meta">
              <strong>${s.floor}</strong> &bull; ${s.slot_type}<br>
              Rate: ₹${s.hourly_rate ? s.hourly_rate.toFixed(2) : '20.00'}/hr
              ${emBadge}
            </div>
          </div>
          <div>
            ${isAvailable && !s.is_emergency_only ? `
              <button class="btn btn-primary btn-sm btn-block" onclick="selectSlotForBooking(${s.id})">
                Book Slot
              </button>
            ` : isAvailable && s.is_emergency_only ? `
              <button class="btn btn-outline btn-sm btn-block" disabled>
                Emergency Reserved
              </button>
            ` : `
              <button class="btn btn-outline btn-sm btn-block" disabled>
                Unavailable
              </button>
            `}
          </div>
        </div>
      `;
    }).join('');
  } catch (err) {
    container.innerHTML = `<p class="alert alert-danger">${err.message}</p>`;
  }
}

async function selectSlotForBooking(slotId) {
  const navLinks = document.querySelectorAll('.sidebar-menu .nav-link');
  const bookingLink = document.querySelector('.sidebar-menu button[data-tab="tab-booking"]');
  if (bookingLink) {
    navLinks.forEach(l => l.classList.remove('active'));
    bookingLink.classList.add('active');
  }
  document.querySelectorAll('.tab-panel').forEach(panel => {
    panel.classList.remove('active');
  });
  const activePanel = document.getElementById('tab-booking');
  if (activePanel) activePanel.classList.add('active');

  await prepareBookingTab(slotId);
}

// ----------------- My Vehicles -----------------
async function loadVehicles() {
  const container = document.getElementById('vehicles-list');
  const bookVehicleSelect = document.getElementById('book-vehicle-id');
  const evVehicleSelect = document.getElementById('ev-vehicle-id');

  try {
    userVehicles = await API.get('/api/vehicles/my');

    if (container) {
      if (userVehicles.length === 0) {
        container.innerHTML = '<p class="text-muted">No vehicles registered yet. Register your vehicle below.</p>';
      } else {
        container.innerHTML = `
          <div class="table-responsive">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Plate Number</th>
                  <th>Type</th>
                  <th>Make / Model</th>
                  <th>Color</th>
                  <th>Registered On</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                ${userVehicles.map(v => `
                  <tr>
                    <td><strong>${v.plate_number}</strong></td>
                    <td>${v.vehicle_type}</td>
                    <td>${v.make_model || '-'}</td>
                    <td>${v.color || '-'}</td>
                    <td>${formatDate(v.created_at)}</td>
                    <td>
                      <button class="btn btn-danger btn-sm" onclick="removeVehicle(${v.id})">Remove</button>
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        `;
      }
    }

    refreshVehicleSelects();
  } catch (err) {
    if (container) container.innerHTML = `<p class="alert alert-danger">${err.message}</p>`;
  }
}

function refreshVehicleSelects() {
  const bookVehicleSelect = document.getElementById('book-vehicle-id');
  const evVehicleSelect = document.getElementById('ev-vehicle-id');
  const plateInput = document.getElementById('book-plate');

  const options = `
    <option value="">-- Select a registered vehicle (or type plate below) --</option>
    ${userVehicles.map(v => `<option value="${v.id}" data-plate="${v.plate_number}" data-type="${v.vehicle_type}">${v.plate_number} (${v.make_model ? v.make_model + ' - ' : ''}${v.vehicle_type})</option>`).join('')}
  `;

  if (bookVehicleSelect) {
    const curVal = bookVehicleSelect.value;
    bookVehicleSelect.innerHTML = options;
    if (curVal && userVehicles.some(v => v.id == curVal)) {
      bookVehicleSelect.value = curVal;
    } else if (userVehicles.length === 1 && plateInput && !plateInput.value) {
      bookVehicleSelect.value = userVehicles[0].id;
      plateInput.value = userVehicles[0].plate_number;
    }
  }

  if (evVehicleSelect) {
    const curVal = evVehicleSelect.value;
    evVehicleSelect.innerHTML = options;
    if (curVal && userVehicles.some(v => v.id == curVal)) {
      evVehicleSelect.value = curVal;
    }
  }
}

// Register Vehicle form handler
document.addEventListener('DOMContentLoaded', () => {
  const regVehForm = document.getElementById('register-vehicle-form');
  if (regVehForm) {
    regVehForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const plate = document.getElementById('veh-plate').value.trim();
      const type = document.getElementById('veh-type').value;
      const make = document.getElementById('veh-make').value.trim();
      const color = document.getElementById('veh-color').value.trim();

      try {
        await API.post('/api/vehicles', {
          plate_number: plate,
          vehicle_type: type,
          make_model: make,
          color: color
        });
        showToast('Vehicle registered successfully!', 'success');
        regVehForm.reset();
        await loadVehicles();
        await prepareBookingTab();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }
});

async function removeVehicle(id) {
  if (!confirm('Are you sure you want to remove this vehicle?')) return;
  try {
    await API.delete(`/api/vehicles/${id}`);
    showToast('Vehicle removed successfully', 'success');
    await loadVehicles();
    await prepareBookingTab();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

// ----------------- Advance Slot Booking -----------------
async function prepareBookingTab(selectedSlotId = null) {
  const slotSelect = document.getElementById('book-slot-id');
  const vehicleSelect = document.getElementById('book-vehicle-id');
  if (!slotSelect) return;

  try {
    const [slots, vehicles] = await Promise.all([
      API.get('/api/slots?is_active=true'),
      API.get('/api/vehicles/my').catch(() => [])
    ]);

    userVehicles = vehicles || [];

    const currentSelected = selectedSlotId || slotSelect.value;
    const isEmergencyBooking = document.getElementById('book-is-emergency')?.checked || false;
    slotSelect.innerHTML = '<option value="">-- Choose an available slot --</option>' +
      slots.map(s => {
        const isMaint = s.status === 'Maintenance';
        const emBlocked = s.is_emergency_only && !isEmergencyBooking;
        const labelSuffix = isMaint
          ? '[Under Maintenance - Unavailable]'
          : s.is_emergency_only
            ? `[Emergency Only: ${s.emergency_service_type || 'Authorized'}]`
            : `[₹${(s.hourly_rate || 20.0).toFixed(2)}/hr]`;
        return `
          <option value="${s.id}" data-rate="${s.is_emergency_only ? 0 : (s.hourly_rate || 20.0)}" ${isMaint || emBlocked ? 'disabled' : ''}>
            ${s.slot_number} (${s.floor} - ${s.slot_type}) ${labelSuffix}
          </option>
        `;
      }).join('');

    if (currentSelected && slots.some(s => s.id == currentSelected)) {
      slotSelect.value = currentSelected;
    }

    refreshVehicleSelects();
    calculateBookingEstimate();
  } catch (e) {
    showToast(e.message || 'Could not load slots or vehicles for booking', 'error');
  }
}

// Auto-fill plate when vehicle selected
document.addEventListener('DOMContentLoaded', () => {
  const vSelect = document.getElementById('book-vehicle-id');
  if (vSelect) {
    vSelect.addEventListener('change', () => {
      const opt = vSelect.options[vSelect.selectedIndex];
      const plate = opt ? opt.getAttribute('data-plate') : '';
      if (plate) {
        document.getElementById('book-plate').value = plate;
      }
    });
  }

  const slotSelect = document.getElementById('book-slot-id');
  if (slotSelect) {
    slotSelect.addEventListener('change', calculateBookingEstimate);
  }

  // Booking Form Submit
  const bookingForm = document.getElementById('advance-booking-form');
  if (bookingForm) {
    bookingForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const slotSelectEl = document.getElementById('book-slot-id');
      const slotIdVal = slotSelectEl ? slotSelectEl.value : '';
      const slotId = slotIdVal ? parseInt(slotIdVal) : null;
      const vehicleIdVal = document.getElementById('book-vehicle-id')?.value;
      const vehicleId = vehicleIdVal ? parseInt(vehicleIdVal) : null;
      const plate = document.getElementById('book-plate').value.trim().toUpperCase();
      const start = document.getElementById('book-start').value;
      const end = document.getElementById('book-end').value;
      const notes = document.getElementById('book-notes').value.trim();

      if (!slotId || isNaN(slotId)) {
        showToast('Please select a parking slot from the dropdown', 'error');
        return;
      }
      if (!plate) {
        showToast('Please enter the vehicle registration / license plate number', 'error');
        return;
      }
      if (!start) {
        showToast('Please choose a reservation start date and time', 'error');
        return;
      }
      if (!end) {
        showToast('Please choose a reservation end date and time', 'error');
        return;
      }

      const startDate = new Date(start);
      const endDate = new Date(end);
      if (isNaN(startDate.getTime()) || isNaN(endDate.getTime())) {
        showToast('Please select valid start and end dates and times', 'error');
        return;
      }
      if (endDate <= startDate) {
        showToast('Reservation end time must be after the start time', 'error');
        return;
      }
      if ((endDate - startDate) < 15 * 60 * 1000) {
        showToast('Reservation duration must be at least 15 minutes', 'error');
        return;
      }

      try {
        const isEm = document.getElementById('book-is-emergency')?.checked || false;
        const emService = document.getElementById('book-em-service')?.value || null;
        const emAuth = document.getElementById('book-em-auth')?.value.trim() || null;

        const res = await API.post('/api/bookings', {
          slot_id: slotId,
          vehicle_id: vehicleId,
          plate_number: plate,
          start_time: startDate.toISOString(),
          end_time: endDate.toISOString(),
          is_emergency: isEm,
          emergency_service_type: isEm ? emService : null,
          authorization_code: isEm ? emAuth : null,
          notes: notes
        });
        showToast(`Reservation confirmed successfully! Code: ${res.booking_code}`, 'success');
        bookingForm.reset();
        toggleBookingEmergencyFields();
        setupDateTimePickers();

        // Switch to My Reservations tab
        const myBookingsLink = document.querySelector('.sidebar-menu button[data-tab="tab-my-bookings"]');
        if (myBookingsLink) myBookingsLink.click();
      } catch (err) {
        showToast(err.message || 'Could not complete reservation. Please try again.', 'error');
      }
    });
  }
});

function calculateBookingEstimate() {
  const slotSelect = document.getElementById('book-slot-id');
  const startInput = document.getElementById('book-start');
  const endInput = document.getElementById('book-end');
  const estimateBox = document.getElementById('booking-estimate-box');

  if (!slotSelect || !startInput || !endInput || !estimateBox) return;

  const opt = slotSelect.options[slotSelect.selectedIndex];
  const rate = opt && opt.getAttribute('data-rate') ? parseFloat(opt.getAttribute('data-rate')) : 20.0;

  const start = new Date(startInput.value);
  const end = new Date(endInput.value);

  if (start && end && end > start) {
    const hours = (end - start) / (1000 * 3600);
    const est = (hours * rate).toFixed(2);
    estimateBox.innerHTML = `<strong>Estimated Duration:</strong> ${hours.toFixed(1)} hrs &nbsp;|&nbsp; <strong>Estimated Fee:</strong> ₹${est}`;
  } else {
    estimateBox.innerHTML = `Please select valid future start and end times.`;
  }
}

// ----------------- My Bookings -----------------
async function loadMyBookings() {
  const container = document.getElementById('my-bookings-list');
  if (!container) return;
  container.innerHTML = '<p class="text-muted">Loading bookings...</p>';

  try {
    const bookings = await API.get('/api/bookings/my');
    if (bookings.length === 0) {
      container.innerHTML = '<p class="text-muted">You have no upcoming or past advance bookings.</p>';
      return;
    }

    container.innerHTML = `
      <div class="table-responsive">
        <table class="data-table">
          <thead>
            <tr>
              <th>Booking Code</th>
              <th>Slot</th>
              <th>Vehicle Plate</th>
              <th>Start Time</th>
              <th>End Time</th>
              <th>Est. Fee</th>
              <th>Status</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            ${bookings.map(b => {
      const stClass = b.status.toLowerCase();
      const canCancel = b.status === 'Confirmed' || b.status === 'Pending';
      return `
                <tr>
                  <td><strong>${b.booking_code}</strong></td>
                  <td>${b.slot_number} (${b.slot_floor})</td>
                  <td>${b.plate_number}</td>
                  <td>${formatDateTime(b.start_time)}</td>
                  <td>${formatDateTime(b.end_time)}</td>
                  <td>₹${b.estimated_amount.toFixed(2)}</td>
                  <td><span class="status-pill ${stClass}">${b.status}</span></td>
                  <td>
                    ${canCancel ? `
                      <button class="btn btn-danger btn-sm" onclick="cancelBooking(${b.id})">Cancel</button>
                    ` : '-'}
                  </td>
                </tr>
              `;
    }).join('')}
          </tbody>
        </table>
      </div>
    `;
  } catch (err) {
    container.innerHTML = `<p class="alert alert-danger">${err.message}</p>`;
  }
}

async function cancelBooking(id) {
  if (!confirm('Are you sure you want to cancel this booking reservation?')) return;
  try {
    await API.post(`/api/bookings/${id}/cancel`, {});
    showToast('Booking cancelled successfully', 'info');
    await loadMyBookings();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function toggleBookingEmergencyFields() {
  const checked = document.getElementById('book-is-emergency')?.checked || false;
  const box = document.getElementById('book-emergency-fields');
  if (box) box.style.display = checked ? 'flex' : 'none';
  prepareBookingTab();
}

// ----------------- Parking Sessions & Payments -----------------
async function loadMySessions() {
  const container = document.getElementById('my-sessions-list');
  const couponCard = document.getElementById('my-active-coupon-card');
  if (!container) return;
  container.innerHTML = '<p class="text-muted">Loading parking history...</p>';

  try {
    const sessions = await API.get('/api/sessions/my');
    sessions.forEach(s => { userSessionsMap[s.id] = s; });

    if (couponCard) {
      const latest = sessions.find(s => s.status === 'Active') || sessions[0];
      if (latest) {
        const cpnId = latest.coupon_id || latest.session_code;
        couponCard.innerHTML = `
          <div class="stat-card" style="border-left:4px solid var(--primary); display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:1rem;">
            <div>
              <div class="stat-label">${latest.status === 'Active' ? 'Active Parking Coupon' : 'Latest Parking Coupon'}</div>
              <div style="font-size:1.25rem; font-weight:800; color:var(--primary);">${cpnId}</div>
              <div style="font-size:0.875rem; color:var(--gray-600);">
                Vehicle: <strong>${latest.plate_number}</strong> &bull; Slot: <strong>${latest.slot_number} (${latest.slot_floor})</strong> &bull; Entry: ${formatDateTime(latest.entry_time)}
              </div>
            </div>
            <div>
              <button class="btn btn-primary btn-sm" onclick="openUserCouponModal(${latest.id})">View / Print Coupon</button>
            </div>
          </div>
        `;
      } else {
        couponCard.innerHTML = '';
      }
    }

    if (sessions.length === 0) {
      container.innerHTML = '<p class="text-muted">No parking history found.</p>';
      return;
    }

    container.innerHTML = `
      <div class="table-responsive">
        <table class="data-table">
          <thead>
            <tr>
              <th>Coupon ID</th>
              <th>Slot</th>
              <th>Vehicle Plate</th>
              <th>Entry Time</th>
              <th>Exit Time</th>
              <th>Duration</th>
              <th>Total Fee</th>
              <th>Session Status</th>
              <th>Payment Status</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            ${sessions.map(s => {
      const feeNum = Number(s.total_amount || 0);
      const paySt = s.payment_status || 'Unpaid';
      const st = s.status || 'Active';
      const isUnpaid = paySt === 'Unpaid' && feeNum > 0;
      const cpnId = s.coupon_id || s.session_code;
      return `
                <tr>
                  <td><strong>${cpnId}</strong><div style="font-size:0.72rem; color:var(--gray-500);">${s.session_code}</div></td>
                  <td>${s.slot_number} (${s.slot_floor})</td>
                  <td>${s.plate_number} (${s.vehicle_type})</td>
                  <td>${formatDateTime(s.entry_time)}</td>
                  <td>${s.exit_time ? formatDateTime(s.exit_time) : (st === 'Active' ? 'Currently Parked' : '-')}</td>
                  <td>${(s.duration_minutes || 0) > 0 ? `${s.duration_minutes} mins` : '-'}</td>
                  <td>₹${feeNum.toFixed(2)}</td>
                  <td><span class="status-pill ${st.toLowerCase().replace(/\s+/g, '-')}">${st}</span></td>
                  <td><span class="status-pill ${paySt.toLowerCase()}">${paySt}</span></td>
                  <td style="white-space:nowrap;">
                    <button class="btn btn-outline btn-sm" onclick="openUserCouponModal(${s.id})">Coupon</button>
                    ${isUnpaid ? `
                      <button class="btn btn-success btn-sm" onclick="openPaymentModal(${s.id}, ${feeNum}, '${s.plate_number}')">
                        Pay Fee
                      </button>
                    ` : ''}
                  </td>
                </tr>
              `;
    }).join('')}
          </tbody>
        </table>
      </div>
    `;
  } catch (err) {
    container.innerHTML = `<p class="alert alert-danger">${err.message}</p>`;
  }
}

function openUserCouponModal(sessionId) {
  const s = userSessionsMap[sessionId];
  const modal = document.getElementById('user-coupon-modal');
  if (!s || !modal) return;
  document.getElementById('u-cpn-id').innerText = s.coupon_id || s.session_code;
  document.getElementById('u-cpn-plate').innerText = s.plate_number;
  document.getElementById('u-cpn-slot').innerText = `${s.slot_number} (${s.slot_floor || ''})`;
  document.getElementById('u-cpn-entry').innerText = formatDateTime(s.entry_time);
  document.getElementById('u-cpn-exit').innerText = s.exit_time ? formatDateTime(s.exit_time) : 'Active / Parked';
  document.getElementById('u-cpn-ver').innerText = s.verification_status || (s.in_side_verification ? 'Verification Required' : 'Pending');
  document.getElementById('u-cpn-fee').innerText = `₹${s.total_amount.toFixed(2)} (${s.payment_status})`;
  modal.classList.add('active');
}

function closeUserCouponModal() {
  const modal = document.getElementById('user-coupon-modal');
  if (modal) modal.classList.remove('active');
}

function printUserCoupon() {
  const area = document.getElementById('user-coupon-printable');
  if (!area) return;
  const win = window.open('', '_blank', 'width=460,height=520');
  if (!win) { window.print(); return; }
  win.document.write(`<!DOCTYPE html><html><head><title>Parking Coupon</title></head><body style="font-family:Arial,sans-serif;padding:20px;">${area.innerHTML}</body></html>`);
  win.document.close();
  win.focus();
  win.print();
}

// Payment Modal handler
function openPaymentModal(sessionId, amount, plate) {
  const modal = document.getElementById('payment-modal');
  if (!modal) return;
  document.getElementById('pay-session-id').value = sessionId;
  document.getElementById('pay-amount').value = amount.toFixed(2);
  document.getElementById('pay-amount-display').innerText = `₹${amount.toFixed(2)}`;
  document.getElementById('pay-plate-display').innerText = plate;
  modal.classList.add('active');
}

function closePaymentModal() {
  const modal = document.getElementById('payment-modal');
  if (modal) modal.classList.remove('active');
}

document.addEventListener('DOMContentLoaded', () => {
  const payForm = document.getElementById('payment-process-form');
  if (payForm) {
    payForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const sessionId = parseInt(document.getElementById('pay-session-id').value);
      const amount = parseFloat(document.getElementById('pay-amount').value);
      const method = document.getElementById('pay-method').value;

      try {
        const res = await API.post('/api/payments', {
          session_id: sessionId,
          amount: amount,
          payment_method: method,
          payment_type: 'Parking'
        });
        showToast(`Payment successful! Transaction: ${res.transaction_id}`, 'success');
        closePaymentModal();
        await loadMySessions();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }
});

// ----------------- EV Charging Bay -----------------
async function loadEVBay() {
  const stationsContainer = document.getElementById('ev-stations-grid');
  const myEVSessions = document.getElementById('my-ev-sessions');

  try {
    const stations = await API.get('/api/ev/stations');
    if (stationsContainer) {
      stationsContainer.innerHTML = stations.map(st => `
        <div class="slot-card ${st.status.toLowerCase()}">
          <div>
            <div style="display:flex; justify-content:space-between; align-items:center;">
              <span class="slot-number">${st.station_code}</span>
              <span class="status-pill ${st.status.toLowerCase()}">${st.status}</span>
            </div>
            <div class="slot-meta">
              <strong>${st.name}</strong><br>
              ${st.floor} &bull; ${st.connector_type} (${st.power_output_kw} kW)<br>
              Rate: ₹${st.hourly_rate.toFixed(2)}/hr
            </div>
          </div>
          <div>
            ${st.status === 'Available' ? `
              <button class="btn btn-primary btn-sm btn-block" onclick="openEVReserveModal(${st.id}, '${st.station_code}')">
                Plug In & Charge
              </button>
            ` : `
              <button class="btn btn-outline btn-sm btn-block" disabled>Station ${st.status}</button>
            `}
          </div>
        </div>
      `).join('');
    }

    // Load active & past user sessions
    const sessions = await API.get('/api/ev/sessions/my');
    if (myEVSessions) {
      if (sessions.length === 0) {
        myEVSessions.innerHTML = '<p class="text-muted">No EV charging sessions found.</p>';
      } else {
        myEVSessions.innerHTML = `
          <div class="table-responsive">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Session Code</th>
                  <th>Station</th>
                  <th>Plate Number</th>
                  <th>Started At</th>
                  <th>Duration</th>
                  <th>Energy (kWh)</th>
                  <th>Fee</th>
                  <th>Status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                ${sessions.map(s => `
                  <tr>
                    <td><strong>${s.session_code}</strong></td>
                    <td>${s.station_name}</td>
                    <td>${s.plate_number}</td>
                    <td>${formatDateTime(s.start_time)}</td>
                    <td>${s.duration_minutes ? `${s.duration_minutes} mins` : 'Charging now'}</td>
                    <td>${s.energy_consumed_kwh ? `${s.energy_consumed_kwh} kWh` : '-'}</td>
                    <td>₹${s.total_amount.toFixed(2)}</td>
                    <td><span class="status-pill ${s.status.toLowerCase()}">${s.status}</span></td>
                    <td>
                      ${s.status === 'Charging' ? `
                        <button class="btn btn-success btn-sm" onclick="completeEVCharging(${s.id})">
                          Stop & Complete
                        </button>
                      ` : '-'}
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        `;
      }
    }
  } catch (err) {
    showToast(err.message, 'error');
  }
}

function openEVReserveModal(stationId, code) {
  const modal = document.getElementById('ev-reserve-modal');
  if (!modal) return;
  document.getElementById('ev-station-id').value = stationId;
  document.getElementById('ev-station-display').innerText = code;
  modal.classList.add('active');
}

function closeEVReserveModal() {
  const modal = document.getElementById('ev-reserve-modal');
  if (modal) modal.classList.remove('active');
}

document.addEventListener('DOMContentLoaded', () => {
  const evForm = document.getElementById('ev-reserve-form');
  if (evForm) {
    evForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const stationId = parseInt(document.getElementById('ev-station-id').value);
      const vehicleIdVal = document.getElementById('ev-vehicle-id').value;
      const vehicleId = vehicleIdVal ? parseInt(vehicleIdVal) : null;
      const plate = document.getElementById('ev-plate-input').value.trim().toUpperCase();

      if (!plate) {
        showToast('Please enter vehicle plate number', 'error');
        return;
      }

      try {
        await API.post('/api/ev/reserve', {
          station_id: stationId,
          vehicle_id: vehicleId,
          plate_number: plate
        });
        showToast('Charging session started!', 'success');
        closeEVReserveModal();
        await loadEVBay();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }

  // Auto-fill EV plate when select changes
  const evVehSel = document.getElementById('ev-vehicle-id');
  if (evVehSel) {
    evVehSel.addEventListener('change', () => {
      const opt = evVehSel.options[evVehSel.selectedIndex];
      const plate = opt ? opt.getAttribute('data-plate') : '';
      if (plate) {
        document.getElementById('ev-plate-input').value = plate;
      }
    });
  }
});

async function completeEVCharging(sessionId) {
  if (!confirm('Are you ready to unplug, stop charging, and finalize payment?')) return;
  try {
    const res = await API.post(`/api/ev/sessions/${sessionId}/complete`, {});
    showToast(`Charging complete! Total: ₹${res.total_amount.toFixed(2)} (${res.energy_consumed_kwh} kWh)`, 'success');
    await loadEVBay();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

// ----------------- Helmet Rentals -----------------
async function loadHelmets() {
  const inventoryGrid = document.getElementById('helmets-grid');
  const myRentalsContainer = document.getElementById('my-helmet-rentals');

  try {
    const helmets = await API.get('/api/helmets');
    if (inventoryGrid) {
      inventoryGrid.innerHTML = helmets.map(h => `
        <div class="slot-card ${h.status.toLowerCase()}">
          <div>
            <div style="display:flex; justify-content:space-between; align-items:center;">
              <span class="slot-number">${h.helmet_code}</span>
              <span class="status-pill ${h.status.toLowerCase()}">${h.status}</span>
            </div>
            <div class="slot-meta">
              Size: <strong>${h.size}</strong> &bull; Condition: ${h.condition}<br>
              Rental Price: ₹${h.rental_price.toFixed(2)}
            </div>
          </div>
          <div>
            ${h.status === 'Available' ? `
              <button class="btn btn-primary btn-sm btn-block" onclick="requestHelmet(${h.id})">
                Rent Helmet
              </button>
            ` : `
              <button class="btn btn-outline btn-sm btn-block" disabled>${h.status}</button>
            `}
          </div>
        </div>
      `).join('');
    }

    const rentals = await API.get('/api/helmets/rentals/my');
    if (myRentalsContainer) {
      if (rentals.length === 0) {
        myRentalsContainer.innerHTML = '<p class="text-muted">No helmet rental history.</p>';
      } else {
        myRentalsContainer.innerHTML = `
          <div class="table-responsive">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Rental Code</th>
                  <th>Helmet</th>
                  <th>Size</th>
                  <th>Rental Time</th>
                  <th>Fee</th>
                  <th>Status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                ${rentals.map(r => `
                  <tr>
                    <td><strong>${r.rental_code}</strong></td>
                    <td>${r.helmet_code}</td>
                    <td>${r.helmet_size}</td>
                    <td>${formatDateTime(r.request_time)}</td>
                    <td>₹${r.fee.toFixed(2)}</td>
                    <td><span class="status-pill ${r.status.toLowerCase()}">${r.status}</span></td>
                    <td>
                      ${r.status === 'Active' ? `
                        <button class="btn btn-success btn-sm" onclick="returnHelmet(${r.id})">
                          Return Helmet
                        </button>
                      ` : '-'}
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        `;
      }
    }
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function requestHelmet(helmetId) {
  if (!confirm('Would you like to rent this safety helmet for the facility flat rate?')) return;
  try {
    await API.post('/api/helmets/rent', { helmet_id: helmetId, notes: 'Self-checkout' });
    showToast('Helmet rental approved and activated!', 'success');
    await loadHelmets();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

async function returnHelmet(rentalId) {
  if (!confirm('Return helmet to the front desk / locker?')) return;
  try {
    await API.post(`/api/helmets/rentals/${rentalId}/return`, {});
    showToast('Helmet returned and rental fee settled!', 'success');
    await loadHelmets();
  } catch (err) {
    showToast(err.message, 'error');
  }
}

// ----------------- Emergency & Safety -----------------
async function loadEmergencyInfo() {
  try {
    const data = await API.get('/api/emergency/info');
    document.querySelectorAll('.emergency-helpline-display').forEach(el => el.innerText = data.facility_helpline);
    document.querySelectorAll('.first-aid-display').forEach(el => el.innerText = data.first_aid_post);
    document.querySelectorAll('.announcement-display').forEach(el => el.innerText = data.facility_announcement);
    const contactsEl = document.getElementById('official-indian-emergency-contacts');
    if (contactsEl && data.official_indian_contacts) {
      const c = data.official_indian_contacts;
      contactsEl.innerText = `National ERSS: ${c.national_erss} • Police: ${c.police} • Ambulance: ${c.ambulance} • Fire: ${c.fire_brigade} • Highway: ${c.highway_helpline}`;
    }
  } catch (e) { }
}

async function loadEmergencyTab() {
  loadEmergencyInfo();
  const list = document.getElementById('my-emergency-requests');
  if (!list) return;

  try {
    const requests = await API.get('/api/emergency/my');
    if (requests.length === 0) {
      list.innerHTML = '<p class="text-muted">No emergency or incident reports submitted by you.</p>';
      return;
    }

    list.innerHTML = `
      <div class="table-responsive">
        <table class="data-table">
          <thead>
            <tr>
              <th>Type</th>
              <th>Location</th>
              <th>Plate</th>
              <th>Submitted At</th>
              <th>Status</th>
              <th>Security Response / Notes</th>
            </tr>
          </thead>
          <tbody>
            ${requests.map(r => `
              <tr>
                <td><strong>${r.report_type}</strong></td>
                <td>${r.location}</td>
                <td>${r.vehicle_plate || '-'}</td>
                <td>${formatDateTime(r.created_at)}</td>
                <td><span class="status-pill ${r.status.toLowerCase()}">${r.status}</span></td>
                <td>${r.response_notes ? `<span style="font-size:0.85rem; color:#1e40af;">${r.response_notes}</span>` : '<em>Awaiting responder update</em>'}</td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>
    `;
  } catch (err) {
    list.innerHTML = `<p class="alert alert-danger">${err.message}</p>`;
  }
}

document.addEventListener('DOMContentLoaded', () => {
  const emForm = document.getElementById('emergency-request-form');
  if (emForm) {
    emForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const repName = document.getElementById('em-name').value.trim();
      const repPhone = document.getElementById('em-phone').value.trim();
      const repType = document.getElementById('em-type').value;
      const repLoc = document.getElementById('em-location').value.trim();
      const repPlate = document.getElementById('em-plate').value.trim();
      const repDesc = document.getElementById('em-desc').value.trim();

      try {
        await API.post('/api/emergency/request', {
          reporter_name: repName,
          reporter_phone: repPhone,
          report_type: repType,
          location: repLoc,
          vehicle_plate: repPlate,
          description: repDesc
        });
        showToast('Emergency request submitted! Security desk notified.', 'success');
        emForm.reset();
        await loadEmergencyTab();
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  }
});

