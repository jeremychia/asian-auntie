// the settings page: cooking days, notifications, cuisines, locations, expired items
const { csrfHeaders, subscribeToPush } = window.Auntie;

function selectedDays() {
  return [...document.querySelectorAll('.day-chip input:checked')].map(el => +el.value);
}

// Day chip toggle
document.querySelectorAll('.day-chip').forEach(chip => {
  chip.addEventListener('click', () => {
    const cb = chip.querySelector('input');
    cb.checked = !cb.checked;
    chip.classList.toggle('day-chip--active', cb.checked);
  });
});

// Cuisine chip toggle
document.querySelectorAll('#cuisine-chips .cuisine-chip').forEach(chip => {
  chip.addEventListener('click', () => {
    const cb = chip.querySelector('input[type="checkbox"]');
    cb.checked = !cb.checked;
    chip.classList.toggle('cuisine-chip--active', cb.checked);

    // Toggle checkmark SVG
    const existingCheck = chip.querySelector('.cuisine-chip__check');
    if (cb.checked && !existingCheck) {
      const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svg.setAttribute('class', 'cuisine-chip__check');
      svg.setAttribute('viewBox', '0 0 24 24');
      svg.setAttribute('fill', 'none');
      svg.setAttribute('stroke', 'currentColor');
      svg.setAttribute('stroke-width', '2.5');
      svg.setAttribute('stroke-linecap', 'round');
      svg.setAttribute('stroke-linejoin', 'round');
      svg.setAttribute('aria-hidden', 'true');
      const poly = document.createElementNS('http://www.w3.org/2000/svg', 'polyline');
      poly.setAttribute('points', '20 6 9 17 4 12');
      svg.appendChild(poly);
      // Insert after the hidden checkbox
      cb.insertAdjacentElement('afterend', svg);
    } else if (!cb.checked && existingCheck) {
      existingCheck.remove();
    }
  });
});

// Locations
(function() {
  function getLocations() {
    return [...document.querySelectorAll('#loc-list .loc-item')].map(el => el.dataset.loc);
  }

  function addLocItem(name) {
    const list = document.getElementById('loc-list');
    const div = document.createElement('div');
    div.className = 'loc-item';
    div.dataset.loc = name;
    const nameSpan = document.createElement('span');
    nameSpan.className = 'loc-item__name';
    nameSpan.textContent = name;
    const removeSpan = document.createElement('span');
    removeSpan.className = 'loc-item__remove';
    removeSpan.setAttribute('tabindex', '0');
    removeSpan.setAttribute('aria-label', 'Remove ' + name);
    removeSpan.innerHTML = '<svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><line x1="1" y1="1" x2="9" y2="9"/><line x1="9" y1="1" x2="1" y2="9"/></svg>';
    div.appendChild(nameSpan);
    div.appendChild(removeSpan);
    bindRemove(div.querySelector('.loc-item__remove'));
    list.appendChild(div);
  }

  function bindRemove(el) {
    el.addEventListener('click', () => el.closest('.loc-item').remove());
    el.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); el.closest('.loc-item').remove(); } });
  }
  document.querySelectorAll('#loc-list .loc-item__remove').forEach(bindRemove);

  document.getElementById('loc-add-btn').addEventListener('click', () => {
    const input = document.getElementById('loc-new-input');
    const val = input.value.trim();
    if (!val) return;
    const existing = getLocations().map(l => l.toLowerCase());
    if (existing.includes(val.toLowerCase())) { input.value = ''; return; }
    addLocItem(val);
    input.value = '';
  });

  document.getElementById('loc-new-input').addEventListener('keydown', e => {
    if (e.key === 'Enter') { e.preventDefault(); document.getElementById('loc-add-btn').click(); }
  });

  document.getElementById('save-locations-btn').addEventListener('click', async () => {
    const locs = getLocations();
    const res = await fetch('/settings/locations', {
      method: 'POST',
      headers: csrfHeaders(),
      body: JSON.stringify({ locations: locs }),
    });
    if (res.ok) {
      const savedEl = document.getElementById('locations-saved');
      savedEl.hidden = false;
      setTimeout(() => { savedEl.hidden = true; }, 2500);
    }
  });
})();

document.getElementById('save-cuisines-btn').addEventListener('click', async () => {
  const selected = [...document.querySelectorAll('#cuisine-chips input:checked')].map(el => el.value);
  const res = await fetch('/settings/cuisine-prefs', {
    method: 'POST',
    headers: csrfHeaders(),
    body: JSON.stringify({ cuisine_prefs: selected }),
  });
  if (res.ok) {
    const savedEl = document.getElementById('cuisine-saved');
    savedEl.hidden = false;
    setTimeout(() => { savedEl.hidden = true; }, 2500);
  }
});

document.getElementById('save-expired-items-btn').addEventListener('click', async () => {
  const days = parseInt(document.getElementById('expired-items-select-settings').value);
  const res = await fetch('/settings/expired-items', {
    method: 'POST',
    headers: csrfHeaders(),
    body: JSON.stringify({ days }),
  });
  if (res.ok) {
    const savedEl = document.getElementById('expired-items-saved');
    savedEl.hidden = false;
    setTimeout(() => { savedEl.hidden = true; }, 2500);
  }
});

document.getElementById('save-btn').addEventListener('click', async () => {
  const days = selectedDays();

  await fetch('/settings/cooking-days', {
    method: 'POST',
    headers: csrfHeaders(),
    body: JSON.stringify({ cooking_days: days }),
  });

  if (!('Notification' in window)) {
    updateStatus(false);
    return;
  }
  const permission = await Notification.requestPermission();
  if (permission !== 'granted') {
    updateStatus(false);
    return;
  }

  try {
    await subscribeToPush(await navigator.serviceWorker.ready);
    updateStatus(true);
  } catch {
    updateStatus(false);
  }
});

document.getElementById('disable-btn').addEventListener('click', async () => {
  const reg = await navigator.serviceWorker.ready;
  const sub = await reg.pushManager.getSubscription();
  if (sub) await sub.unsubscribe();
  await fetch('/notifications/subscribe', { method: 'DELETE', headers: csrfHeaders() });
  updateStatus(false);
});

function updateStatus(enabled) {
  const statusEl = document.getElementById('notif-status');
  const disableBtn = document.getElementById('disable-btn');
  statusEl.innerHTML = enabled
    ? '<span class="notif-badge notif-badge--on">Notifications on</span>'
    : '<span class="notif-badge notif-badge--off">Notifications off</span>';
  disableBtn.style.display = enabled ? '' : 'none';
}
