// the add-item page: barcode scan, photo capture, the confirm and manual forms
const PAGE_DATA = JSON.parse(document.getElementById('add-item-data').textContent);
const BARCODE_LOOKUP_URL = PAGE_DATA.barcode_lookup_url;
let html5Qrcode = null;
let photoCount = 0;
let cameraStream = null;
let currentPhotoIdx = 0;

// ── Panel switching ──────────────────────────────────────────────
function showLanding() {
  stopBarcode();
  stopCamera();
  document.getElementById('method-landing').hidden = false;
  document.getElementById('barcode-panel').hidden = true;
  document.getElementById('camera-panel').hidden = true;
  document.getElementById('photo-panel').hidden = true;
}

function _initBarcodeScanner() {
  console.log('[camera] _initBarcodeScanner called');
  console.log('[camera] isSecureContext:', window.isSecureContext);
  console.log('[camera] navigator.mediaDevices:', !!navigator.mediaDevices);
  Html5Qrcode.getCameras().then(function(cameras) {
    console.log('[camera] getCameras result:', cameras);
    if (!cameras || cameras.length === 0) {
      console.warn('[camera] no cameras found');
      document.getElementById('barcode-searching').textContent = 'Camera unavailable — try photos instead.';
      return;
    }
    const rear = cameras.find(function(c) { return /back|rear|environment/i.test(c.label); });
    const cam = rear || cameras[0];
    console.log('[camera] selected camera:', cam);
    html5Qrcode = new Html5Qrcode("barcode-reader");
    html5Qrcode.start(
      cam.id,
      { fps: 15, qrbox: { width: 300, height: 200 } },
      onBarcodeDetected,
      null
    ).then(function() {
      console.log('[camera] scanner started successfully');
      document.getElementById('barcode-scan-line').style.display = 'block';
    }).catch(function(err) {
      console.error('[camera] start() failed:', err);
      document.getElementById('barcode-searching').textContent = 'Camera unavailable — try photos instead.';
    });
  }).catch(function(err) {
    console.error('[camera] getCameras() failed:', err);
    document.getElementById('barcode-searching').textContent = 'Camera unavailable — try photos instead.';
  });
}

function startBarcode() {
  document.getElementById('method-landing').hidden = true;
  document.getElementById('barcode-panel').hidden = false;
  document.getElementById('barcode-not-found').hidden = true;
  document.getElementById('barcode-searching').hidden = false;
  document.getElementById('barcode-looking-up').hidden = true;

  if (typeof Html5Qrcode !== 'undefined') {
    _initBarcodeScanner();
    return;
  }
  console.log('[camera] loading html5-qrcode from CDN');
  const s = document.createElement('script');
  s.src = 'https://unpkg.com/html5-qrcode@2.3.8/html5-qrcode.min.js';
  s.onload = function() { console.log('[camera] html5-qrcode loaded'); _initBarcodeScanner(); };
  s.onerror = function(err) {
    console.error('[camera] failed to load html5-qrcode:', err);
    document.getElementById('barcode-searching').textContent = 'Failed to load scanner — try "Key in barcode" or photos.';
  };
  document.head.appendChild(s);
}

function stopBarcode() {
  const line = document.getElementById('barcode-scan-line');
  if (line) line.style.display = 'none';
  if (html5Qrcode) {
    html5Qrcode.stop().catch(function() {});
    html5Qrcode = null;
  }
}

function resetBarcode() {
  document.getElementById('barcode-not-found').hidden = true;
  document.getElementById('barcode-searching').hidden = false;
  startBarcode();
}

function submitManualBarcode() {
  const val = document.getElementById('barcode-manual-input').value.trim();
  if (!/^\d{8,14}$/.test(val)) {
    alert('Please enter a barcode of 8–14 digits.');
    return;
  }
  stopBarcode();
  document.getElementById('barcode-searching').hidden = true;
  document.getElementById('barcode-not-found').hidden = true;
  document.getElementById('barcode-manual-form').hidden = true;
  onBarcodeDetected(val);
}

function startPhotos() {
  stopBarcode();
  document.getElementById('method-landing').hidden = true;
  document.getElementById('barcode-panel').hidden = true;
  document.getElementById('camera-panel').hidden = true;
  document.getElementById('photo-panel').hidden = false;
}

// ── Barcode detection ────────────────────────────────────────────
function onBarcodeDetected(decodedText) {
  stopBarcode();
  document.getElementById('barcode-searching').hidden = true;
  document.getElementById('barcode-looking-up').hidden = false;

  fetch(BARCODE_LOOKUP_URL, {
    method: 'POST',
    headers: window.Auntie.csrfHeaders(),
    body: JSON.stringify({ barcode: decodedText }),
  })
  .then(function(r) { return r.json(); })
  .then(function(data) {
    if (data.found) {
      document.getElementById('bc-name').value = data.name;
      document.getElementById('bc-item-type').value = data.item_type;
      document.getElementById('bc-shelf-life').value = data.shelf_life_days;
      document.getElementById('bc-image-path').value = data.image_path || '';
      document.getElementById('bc-barcode').value = decodedText;
      document.getElementById('bc-brands').value = data.brands || '';
      document.getElementById('bc-quantity').value = data.quantity || '';
      document.getElementById('bc-ingredients-text').value = data.ingredients_text || '';
      document.getElementById('bc-labels-tags').value = data.labels_tags || '[]';
      document.getElementById('bc-nutriscore-grade').value = data.off_nutriscore_grade || '';
      document.getElementById('bc-nutriscore-score').value = data.off_nutriscore_score != null ? data.off_nutriscore_score : '';
      document.getElementById('bc-nova-group').value = data.off_nova_group != null ? data.off_nova_group : '';
      document.getElementById('bc-ecoscore-grade').value = data.off_ecoscore_grade || '';
      document.getElementById('bc-ecoscore-score').value = data.off_ecoscore_score != null ? data.off_ecoscore_score : '';
      document.getElementById('bc-categories-tags').value = data.off_categories_tags || '[]';
      document.getElementById('bc-allergens-tags').value = data.off_allergens_tags || '[]';
      document.getElementById('bc-packaging-tags').value = data.off_packaging_tags || '[]';
      document.getElementById('bc-data-quality-tags').value = data.off_data_quality_tags || '[]';
      document.getElementById('barcode-submit-form').submit();
    } else {
      document.getElementById('barcode-looking-up').hidden = true;
      document.getElementById('barcode-not-found').hidden = false;
    }
  })
  .catch(function() {
    document.getElementById('barcode-looking-up').hidden = true;
    document.getElementById('barcode-not-found').hidden = false;
  });
}

// ── Camera capture ────────────────────────────────────────────────
function openCamera() {
  currentPhotoIdx = photoCount;

  document.getElementById('photo-panel').hidden = true;
  document.getElementById('camera-panel').hidden = false;

  navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' } }, audio: false })
    .then(function(stream) {
      cameraStream = stream;
      document.getElementById('camera-video').srcObject = stream;
    })
    .catch(function() {
      closeCamera();
      openFilePicker();
    });
}

function capturePhoto() {
  const video = document.getElementById('camera-video');
  const canvas = document.getElementById('camera-canvas');
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  canvas.getContext('2d').drawImage(video, 0, 0);

  stopCamera();
  document.getElementById('camera-panel').hidden = true;
  document.getElementById('photo-panel').hidden = false;

  // Show immediate feedback while the photo blob and thumbnail are prepared
  const statusEl = document.getElementById('upload-status');
  const statusMsg = statusEl.querySelector('p');
  if (statusMsg) statusMsg.textContent = 'Photo captured…';
  document.getElementById('capture-zone').hidden = true;
  document.getElementById('photo-actions').hidden = false;
  document.getElementById('done-btn').disabled = true;
  statusEl.hidden = false;

  canvas.toBlob(function(blob) {
    const file = new File([blob], 'photo.jpg', { type: 'image/jpeg' });
    const input = ensurePhotoInput(currentPhotoIdx);
    const dt = new DataTransfer();
    dt.items.add(file);
    input.files = dt.files;
    handlePhotoSelected(input);
  }, 'image/jpeg', 0.92);
}

function stopCamera() {
  if (cameraStream) {
    cameraStream.getTracks().forEach(function(t) { t.stop(); });
    cameraStream = null;
  }
}

function closeCamera() {
  stopCamera();
  document.getElementById('camera-panel').hidden = true;
  document.getElementById('photo-panel').hidden = false;
}

// ── File upload ───────────────────────────────────────────────────
function openFilePicker() {
  currentPhotoIdx = photoCount;
  ensurePhotoInput(currentPhotoIdx).click();
}

function ensurePhotoInput(idx) {
  let input = document.getElementById('photo-' + idx);
  if (!input) {
    const entries = document.getElementById('photo-entries');
    const wrap = document.createElement('div');
    wrap.id = 'entry-' + idx;
    wrap.innerHTML =
      '<input type="file" name="photos" accept="image/*" ' +
             'class="visually-hidden" id="photo-' + idx + '" data-idx="' + idx + '">' +
      '<select name="photo_types" id="type-select-' + idx + '" class="visually-hidden">' +
        '<option value="appearance" selected>Appearance</option>' +
        '<option value="barcode">Barcode</option>' +
        '<option value="nutritional_label">Nutritional label</option>' +
        '<option value="expiry_date">Expiry date</option>' +
        '<option value="other">Other</option>' +
      '</select>';
    entries.appendChild(wrap);
    input = document.getElementById('photo-' + idx);
    input.addEventListener('change', function() { handlePhotoSelected(input); });
  }
  return input;
}

// ── Photo handling ────────────────────────────────────────────────
function handlePhotoSelected(input) {
  const file = input.files[0];
  if (!file) return;

  const idx = parseInt(input.dataset.idx);
  const typeSelect = document.getElementById('type-select-' + idx);

  const reader = new FileReader();
  reader.onload = function(e) {
    const strip = document.getElementById('photo-strip');
    const existingThumb = document.getElementById('thumb-' + idx);
    if (existingThumb) existingThumb.remove();

    const thumb = document.createElement('div');
    thumb.className = 'photo-thumb';
    thumb.id = 'thumb-' + idx;
    thumb.innerHTML =
      '<img src="' + e.target.result + '" alt="Photo ' + (idx + 1) + '">' +
      '<select class="photo-type-label">' +
        '<option value="appearance"' + (typeSelect.value === 'appearance' ? ' selected' : '') + '>Appearance</option>' +
        '<option value="barcode"' + (typeSelect.value === 'barcode' ? ' selected' : '') + '>Barcode</option>' +
        '<option value="nutritional_label"' + (typeSelect.value === 'nutritional_label' ? ' selected' : '') + '>Nutritional label</option>' +
        '<option value="expiry_date"' + (typeSelect.value === 'expiry_date' ? ' selected' : '') + '>Expiry date</option>' +
        '<option value="other"' + (typeSelect.value === 'other' ? ' selected' : '') + '>Other</option>' +
      '</select>' +
      '<button type="button" aria-label="Remove" ' +
        'style="position:absolute;top:0.25rem;right:0.25rem;padding:0.2rem 0.45rem;font-size:0.75rem;' +
               'background:rgba(0,0,0,0.6);color:white;border:none;border-radius:0.25rem;cursor:pointer;">×</button>';
    thumb.querySelector('select').addEventListener('change', function() { syncTypeSelect(this, idx); });
    thumb.querySelector('button').addEventListener('click', function() { removePhoto(idx); });
    strip.appendChild(thumb);
    photoCount++;
    document.getElementById('capture-zone').hidden = true;
    document.getElementById('photo-actions').hidden = false;
    document.getElementById('add-more-btn').hidden = false;
    // Restore state after capture preview: hide spinner, re-enable Done
    const statusEl = document.getElementById('upload-status');
    statusEl.hidden = true;
    const statusMsg = statusEl.querySelector('p');
    if (statusMsg) statusMsg.textContent = 'Processing photos...';
    document.getElementById('done-btn').disabled = false;
  };
  reader.readAsDataURL(file);
}

function syncTypeSelect(thumbSelect, idx) {
  const typeSelect = document.getElementById('type-select-' + idx);
  if (typeSelect) typeSelect.value = thumbSelect.value;
}

function removePhoto(idx) {
  const thumb = document.getElementById('thumb-' + idx);
  if (thumb) thumb.remove();
  const entry = document.getElementById('entry-' + idx);
  if (entry) entry.remove();
  if (document.getElementById('photo-strip').children.length === 0) {
    document.getElementById('capture-zone').hidden = false;
    document.getElementById('photo-actions').hidden = true;
  }
}

function addAnotherPhoto() {
  document.getElementById('capture-zone').hidden = false;
  document.getElementById('add-more-btn').hidden = true;
}

function handleDoneClick(event) {
  event.preventDefault();
  document.getElementById('done-btn').disabled = true;
  document.getElementById('add-more-btn').disabled = true;
  document.getElementById('upload-status').hidden = false;
  setTimeout(function() {
    const hint = document.getElementById('upload-timeout-hint');
    if (hint) hint.hidden = false;
  }, 8000);
  document.getElementById('photo-form').submit();
}

function toggleBarcodeManualForm() {
  const form = document.getElementById('barcode-manual-form');
  form.hidden = !form.hidden;
}

if (document.getElementById('barcode-panel')) startBarcode();

function goBackToCapture() {
  window.location.href = PAGE_DATA.add_item_url;
}
function toggleMore() {
  const fields = document.getElementById('more-fields');
  const toggle = document.getElementById('more-toggle');
  const open = !fields.hidden;
  fields.hidden = open;
  toggle.setAttribute('aria-expanded', String(!open));
  toggle.querySelector('span') && (toggle.querySelector('span').textContent = open ? 'Add notes or barcode' : 'Hide extras');
}
(function() {
  const nameEl = document.getElementById('name');
  if (!nameEl) return;
  const form = nameEl.closest('form');
  const submits = form ? form.querySelectorAll('[type=submit]') : [];
  function sync() { submits.forEach(b => { b.disabled = !nameEl.value.trim(); }); }
  sync();
  nameEl.addEventListener('input', sync);
})();

const PANTRY_ITEMS = PAGE_DATA.pantry_items;

function fuzzyScore(item, q) {
  const s = item.toLowerCase();
  if (s.includes(q)) return 100 + (q.length / s.length) * 10;
  let j = 0;
  for (let i = 0; i < s.length && j < q.length; i++) {
    if (s[i] === q[j]) j++;
  }
  return j === q.length ? 10 + (q.length / s.length) * 10 : 0;
}

(function () {
  const input = document.getElementById('name');
  const list = document.getElementById('name-dropdown');
  if (!input || !list) return;

  let activeIdx = 0;

  function renderSuggestions(query) {
    const q = query.toLowerCase();
    if (q.length < 2) { list.hidden = true; return; }
    const scored = PANTRY_ITEMS
      .map(item => ({ item, score: fuzzyScore(item, q) }))
      .filter(x => x.score > 0)
      .sort((a, b) => b.score - a.score)
      .slice(0, 6);
    if (!scored.length) { list.hidden = true; return; }
    activeIdx = 0;
    list.innerHTML = scored.map((x, i) =>
      `<li role="option" data-val="${x.item}" class="${i === 0 ? 'is-active' : ''}">${x.item}</li>`
    ).join('');
    list.hidden = false;
  }

  function selectItem(value) {
    input.value = value;
    input.dispatchEvent(new Event('input', { bubbles: true }));
    list.hidden = true;
  }

  input.addEventListener('input', () => renderSuggestions(input.value));

  input.addEventListener('keydown', e => {
    if (list.hidden) return;
    const items = list.querySelectorAll('li');
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      items[activeIdx]?.classList.remove('is-active');
      activeIdx = Math.min(activeIdx + 1, items.length - 1);
      items[activeIdx]?.classList.add('is-active');
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      items[activeIdx]?.classList.remove('is-active');
      activeIdx = Math.max(activeIdx - 1, 0);
      items[activeIdx]?.classList.add('is-active');
    } else if (e.key === 'Enter' || e.key === 'Tab') {
      const active = list.querySelector('.is-active');
      if (active) { e.preventDefault(); selectItem(active.dataset.val); }
    } else if (e.key === 'Escape') {
      list.hidden = true;
    }
  });

  list.addEventListener('mousedown', e => {
    const li = e.target.closest('li');
    if (li) { e.preventDefault(); selectItem(li.dataset.val); }
  });

  document.addEventListener('click', e => {
    if (!input.contains(e.target) && !list.contains(e.target)) list.hidden = true;
  });
})();

(function () {
  const input = document.getElementById('standard_name');
  const list = document.getElementById('standard-name-dropdown');
  if (!input || !list) return;

  let activeIdx = 0;

  function renderSuggestions(query) {
    const q = query.toLowerCase();
    if (q.length < 2) { list.hidden = true; return; }
    const scored = PANTRY_ITEMS
      .map(item => ({ item, score: fuzzyScore(item, q) }))
      .filter(x => x.score > 0)
      .sort((a, b) => b.score - a.score)
      .slice(0, 6);
    if (!scored.length) { list.hidden = true; return; }
    activeIdx = 0;
    list.innerHTML = scored.map((x, i) =>
      `<li role="option" data-val="${x.item}" class="${i === 0 ? 'is-active' : ''}">${x.item}</li>`
    ).join('');
    list.hidden = false;
  }

  function selectItem(value) {
    input.value = value;
    list.hidden = true;
    input.dispatchEvent(new Event('change', { bubbles: true }));
  }

  input.addEventListener('input', () => renderSuggestions(input.value));

  input.addEventListener('keydown', e => {
    if (list.hidden) return;
    const items = list.querySelectorAll('li');
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      items[activeIdx]?.classList.remove('is-active');
      activeIdx = Math.min(activeIdx + 1, items.length - 1);
      items[activeIdx]?.classList.add('is-active');
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      items[activeIdx]?.classList.remove('is-active');
      activeIdx = Math.max(activeIdx - 1, 0);
      items[activeIdx]?.classList.add('is-active');
    } else if (e.key === 'Enter' || e.key === 'Tab') {
      const active = list.querySelector('.is-active');
      if (active) { e.preventDefault(); selectItem(active.dataset.val); }
    } else if (e.key === 'Escape') {
      list.hidden = true;
    }
  });

  list.addEventListener('mousedown', e => {
    const li = e.target.closest('li');
    if (li) { e.preventDefault(); selectItem(li.dataset.val); }
  });

  document.addEventListener('click', e => {
    if (!input.contains(e.target) && !list.contains(e.target)) list.hidden = true;
  });
})();

const ingredientTypeMap = PAGE_DATA.ingredient_type_map;

function updateTypeFromIngredient() {
  const standardNameEl = document.getElementById('standard_name');
  const typeEl = document.getElementById('item_type');
  if (!standardNameEl || !typeEl) return;

  const ingredient = standardNameEl.value.trim();
  const type = ingredientTypeMap[ingredient];
  if (ingredient && type && typeEl.value !== type) {
    typeEl.value = type;
    typeEl.dispatchEvent(new Event('change'));
  }
}

document.getElementById('standard_name')?.addEventListener('change', updateTypeFromIngredient);

const shelfLifeDefaults = {
  produce: 5, tofu: 7, seafood: 7, dairy: 7,
  sauce: 180, oil: 180, condiment: 180, dried: 180, spice: 180,
  other: 90, unknown: 90,
};

function applyDateDefault() {
  const typeEl = document.getElementById('item_type');
  const dateEl = document.getElementById('expiry_date');
  if (!typeEl || !dateEl || dateEl.value) return;
  const days = shelfLifeDefaults[typeEl.value] ?? 90;
  const d = new Date();
  d.setDate(d.getDate() + days);
  dateEl.value = d.toISOString().slice(0, 10);
  checkExpiryWarning();
}

function dismissExpiryWarning() {
  const warnEl = document.getElementById('expiry-warning');
  if (warnEl) warnEl.hidden = true;
}

function checkExpiryWarning() {
  const dateEl = document.getElementById('expiry_date');
  const warnEl = document.getElementById('expiry-warning');
  if (!dateEl || !warnEl || !dateEl.value) { if (warnEl) warnEl.hidden = true; return; }
  const chosen = new Date(dateEl.value);
  const today = new Date(); today.setHours(0,0,0,0);
  const limit = new Date(); limit.setMonth(limit.getMonth() + 18);
  let msg = null;
  if (chosen < today) msg = "This date has already passed.";
  else if (chosen > limit) msg = "That's over 18 months away — is this right?";
  if (msg) {
    warnEl.hidden = false;
    warnEl.innerHTML = msg + ' <span role="button" tabindex="0" aria-label="Dismiss" class="expiry-warning-dismiss">&times;</span>';
    const dismiss = warnEl.querySelector('.expiry-warning-dismiss');
    dismiss.addEventListener('click', dismissExpiryWarning);
    dismiss.addEventListener('keydown', function(event) {
      if (event.key === 'Enter' || event.key === ' ') dismissExpiryWarning();
    });
  } else {
    warnEl.hidden = true;
  }
}

document.getElementById('item_type')?.addEventListener('change', applyDateDefault);
document.getElementById('expiry_date')?.addEventListener('change', checkExpiryWarning);
document.getElementById('expiry_date')?.addEventListener('keydown', function(e) {
  if (e.key === 'Enter') {
    const warnEl = document.getElementById('expiry-warning');
    if (warnEl && !warnEl.hidden) { e.preventDefault(); dismissExpiryWarning(); }
  }
});

applyDateDefault();
checkExpiryWarning();

// ── Chip selectors for Type and Location ──────────────────────────
(function() {
  const TYPES = [
    { id: 'sauce', label: 'Sauce' }, { id: 'condiment', label: 'Condiment' },
    { id: 'spice', label: 'Spice' }, { id: 'produce', label: 'Produce' },
    { id: 'dairy', label: 'Dairy' }, { id: 'seafood', label: 'Seafood' },
    { id: 'tofu', label: 'Tofu' }, { id: 'oil', label: 'Oil' },
    { id: 'dried', label: 'Dried' }, { id: 'other', label: 'Other' },
  ];
  const LOCATIONS = PAGE_DATA.user_locations.map(function(l) {
    return { id: l.toLowerCase(), label: l };
  });
  const QUICK_EXPIRY = [
    { days: 3, label: '+3 days' }, { days: 7, label: '+1 week' },
    { days: 30, label: '+1 month' }, { days: 180, label: '+6 months' }, { days: 365, label: '+1 year' },
  ];

  function addDays(n) {
    const d = new Date(); d.setDate(d.getDate() + n);
    return d.toISOString().slice(0, 10);
  }

  function renderTypeChips() {
    const container = document.getElementById('type-chips');
    const select = document.getElementById('item_type');
    if (!container || !select) return;
    container.innerHTML = TYPES.map(t => {
      const active = select.value === t.id;
      return `<button type="button" class="add-chip${active ? ' add-chip--active' : ''}" data-type="${t.id}">${active ? '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>' : ''}${t.label}</button>`;
    }).join('');
    container.querySelectorAll('[data-type]').forEach(button => {
      button.addEventListener('click', () => selectType(button.dataset.type));
    });
  }

  function renderLocationChips() {
    const container = document.getElementById('location-chips');
    const input = document.getElementById('location');
    if (!container || !input) return;
    const current = (input.value || 'pantry').toLowerCase();
    container.innerHTML = '';
    LOCATIONS.forEach(l => {
      const active = current === l.id;
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'add-chip' + (active ? ' add-chip--active' : '');
      btn.dataset.loc = l.id;
      btn.addEventListener('click', () => selectLocation(l.id, l.label));
      if (active) {
        btn.insertAdjacentHTML('beforeend', '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>');
      }
      btn.appendChild(document.createTextNode(l.label));
      container.appendChild(btn);
    });
  }

  function renderExpiryChips() {
    const container = document.getElementById('expiry-quick-chips');
    const input = document.getElementById('expiry_date');
    if (!container || !input) return;
    container.innerHTML = QUICK_EXPIRY.map(q => {
      const val = addDays(q.days);
      const active = input.value === val;
      return `<button type="button" class="add-expiry-chip${active ? ' add-expiry-chip--active' : ''}" data-days="${q.days}">${q.label}</button>`;
    }).join('');
    container.querySelectorAll('[data-days]').forEach(button => {
      button.addEventListener('click', () => selectExpiry(Number(button.dataset.days)));
    });
  }

  function announce(msg) {
    const el = document.getElementById('chip-announce');
    if (!el) return;
    el.textContent = '';
    requestAnimationFrame(() => { el.textContent = msg; });
  }

  window.selectType = function(id) {
    const select = document.getElementById('item_type');
    if (select) { select.value = id; select.dispatchEvent(new Event('change')); }
    const label = TYPES.find(t => t.id === id)?.label;
    if (label) announce(label + ' selected');
    renderTypeChips();
  };
  window.selectLocation = function(id, label) {
    const input = document.getElementById('location');
    if (input) { input.value = label; }
    announce(label + ' selected');
    renderLocationChips();
  };
  window.selectExpiry = function(days) {
    const input = document.getElementById('expiry_date');
    if (input) { input.value = addDays(days); input.dispatchEvent(new Event('change')); }
    renderExpiryChips();
  };

  // Initial render after DOM is ready
  renderTypeChips();
  renderLocationChips();
  renderExpiryChips();

  // Re-render chips when type changes (e.g. auto-set from ingredient name)
  document.getElementById('item_type')?.addEventListener('change', renderTypeChips);
})();

// Custom tooltip for info icons
(function() {
  const iconWrappers = document.querySelectorAll('.info-icon-wrapper');
  iconWrappers.forEach(wrapper => {
    let tooltip = null;
    const text = wrapper.getAttribute('data-tooltip');

    wrapper.addEventListener('mouseenter', () => {
      if (!tooltip) {
        tooltip = document.createElement('div');
        tooltip.textContent = text;
        tooltip.style.cssText = `
          position: absolute;
          background: rgba(0, 0, 0, 0.85);
          color: white;
          padding: 0.5rem 0.75rem;
          border-radius: 0.375rem;
          font-size: 0.875rem;
          white-space: nowrap;
          z-index: 1000;
          pointer-events: none;
        `;
        document.body.appendChild(tooltip);
      }

      const rect = wrapper.getBoundingClientRect();
      tooltip.style.display = 'block';
      tooltip.style.top = (rect.top + window.scrollY - tooltip.offsetHeight - 8) + 'px';
      tooltip.style.left = (rect.left + window.scrollX + rect.width / 2 - tooltip.offsetWidth / 2) + 'px';
    });

    wrapper.addEventListener('mouseleave', () => {
      if (tooltip) tooltip.style.display = 'none';
    });
  });
})();

// Manual photo upload
let manualPhotoCount = 0;
let manualCameraStream = null;
let manualPhotoIdx = 0;

function _createManualEntry(idx) {
  const entries = document.getElementById('manual-photo-entries');
  if (!entries) return;
  const wrap = document.createElement('div');
  wrap.id = 'manual-entry-' + idx;
  wrap.innerHTML =
    '<input type="file" name="manual_photos" accept="image/*" ' +
           'class="visually-hidden" id="manual-photo-' + idx + '" data-idx="' + idx + '">';
  entries.appendChild(wrap);
  const input = wrap.querySelector('input');
  input.addEventListener('change', function() { handleManualPhotoSelected(input); });
}

function addManualPhoto() {
  const idx = manualPhotoCount;
  _createManualEntry(idx);
  manualPhotoCount++;
  document.getElementById('manual-photo-' + idx).click();
}

function handleManualPhotoSelected(input) {
  const file = input.files[0];
  if (!file) return;

  const idx = parseInt(input.dataset.idx);
  const reader = new FileReader();
  reader.onload = function(e) {
    const strip = document.getElementById('manual-photo-strip');
    const existingThumb = document.getElementById('manual-thumb-' + idx);
    if (existingThumb) existingThumb.remove();

    const thumb = document.createElement('div');
    thumb.className = 'photo-thumb';
    thumb.id = 'manual-thumb-' + idx;
    thumb.innerHTML =
      '<img src="' + e.target.result + '" alt="Photo ' + (idx + 1) + '">' +
      '<button type="button" aria-label="Remove" ' +
        'style="position:absolute;top:0.25rem;right:0.25rem;padding:0.2rem 0.45rem;font-size:0.75rem;' +
               'background:rgba(0,0,0,0.6);color:white;border:none;border-radius:0.25rem;cursor:pointer;">×</button>';
    thumb.querySelector('button').addEventListener('click', function() { removeManualPhoto(idx); });
    strip.appendChild(thumb);
  };
  reader.readAsDataURL(file);
}

function removeManualPhoto(idx) {
  const thumb = document.getElementById('manual-thumb-' + idx);
  if (thumb) thumb.remove();
  const entry = document.getElementById('manual-entry-' + idx);
  if (entry) entry.remove();
}

function openManualCamera() {
  manualPhotoIdx = manualPhotoCount;
  _createManualEntry(manualPhotoIdx);
  manualPhotoCount++;

  document.getElementById('manual-camera-panel').hidden = false;
  navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' } }, audio: false })
    .then(function(stream) {
      manualCameraStream = stream;
      document.getElementById('manual-camera-video').srcObject = stream;
    })
    .catch(function() {
      closeManualCamera();
      document.getElementById('manual-photo-' + manualPhotoIdx).click();
    });
}

function captureManualPhoto() {
  const video = document.getElementById('manual-camera-video');
  const canvas = document.getElementById('manual-camera-canvas');
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  canvas.getContext('2d').drawImage(video, 0, 0);
  closeManualCamera();
  canvas.toBlob(function(blob) {
    const file = new File([blob], 'photo.jpg', { type: 'image/jpeg' });
    const input = document.getElementById('manual-photo-' + manualPhotoIdx);
    const dt = new DataTransfer();
    dt.items.add(file);
    input.files = dt.files;
    handleManualPhotoSelected(input);
  }, 'image/jpeg', 0.92);
}

function closeManualCamera() {
  if (manualCameraStream) {
    manualCameraStream.getTracks().forEach(function(t) { t.stop(); });
    manualCameraStream = null;
  }
  document.getElementById('manual-camera-panel').hidden = true;
}

// Confirm step camera + photo upload
let confirmCameraStream = null;
let confirmPhotoCount = 0;
let confirmPhotoIdx = 0;

function _createConfirmEntry(idx) {
  const entries = document.getElementById('confirm-photo-entries');
  if (!entries) return;
  const wrap = document.createElement('div');
  wrap.id = 'confirm-entry-' + idx;
  wrap.innerHTML =
    '<input type="file" name="confirm_photos" accept="image/*" ' +
           'class="visually-hidden" id="confirm-photo-' + idx + '" data-idx="' + idx + '">' +
    '<select name="confirm_photo_types" id="confirm-photo-type-' + idx + '" class="visually-hidden">' +
      '<option value="appearance" selected>Appearance</option>' +
      '<option value="barcode">Barcode</option>' +
      '<option value="nutritional_label">Nutritional label</option>' +
      '<option value="expiry_date">Expiry date</option>' +
      '<option value="other">Other</option>' +
    '</select>';
  entries.appendChild(wrap);
  const input = wrap.querySelector('input');
  input.addEventListener('change', function() { handleConfirmPhotoSelected(input); });
}

function addConfirmPhoto() {
  const idx = confirmPhotoCount;
  _createConfirmEntry(idx);
  confirmPhotoCount++;
  document.getElementById('confirm-photo-' + idx).click();
}

function handleConfirmPhotoSelected(input) {
  const file = input.files[0];
  if (!file) return;

  const idx = parseInt(input.dataset.idx);
  const typeSelect = document.getElementById('confirm-photo-type-' + idx);

  const reader = new FileReader();
  reader.onload = function(e) {
    const strip = document.getElementById('confirm-all-photos');
    const existingThumb = document.getElementById('confirm-thumb-' + idx);
    if (existingThumb) existingThumb.remove();

    const thumb = document.createElement('div');
    thumb.className = 'photo-thumb';
    thumb.id = 'confirm-thumb-' + idx;
    thumb.innerHTML =
      '<img src="' + e.target.result + '" alt="Photo ' + (idx + 1) + '">' +
      '<select class="photo-type-label">' +
        '<option value="appearance"' + (typeSelect.value === 'appearance' ? ' selected' : '') + '>Appearance</option>' +
        '<option value="barcode"' + (typeSelect.value === 'barcode' ? ' selected' : '') + '>Barcode</option>' +
        '<option value="nutritional_label"' + (typeSelect.value === 'nutritional_label' ? ' selected' : '') + '>Nutritional label</option>' +
        '<option value="expiry_date"' + (typeSelect.value === 'expiry_date' ? ' selected' : '') + '>Expiry date</option>' +
        '<option value="other"' + (typeSelect.value === 'other' ? ' selected' : '') + '>Other</option>' +
      '</select>';
    thumb.querySelector('select').addEventListener('change', function() { syncConfirmTypeSelect(this, idx); });
    strip.appendChild(thumb);
  };
  reader.readAsDataURL(file);
}

function syncConfirmTypeSelect(thumbSelect, idx) {
  const typeSelect = document.getElementById('confirm-photo-type-' + idx);
  if (typeSelect) typeSelect.value = thumbSelect.value;
}

function openConfirmCamera() {
  confirmPhotoIdx = confirmPhotoCount;
  _createConfirmEntry(confirmPhotoIdx);
  confirmPhotoCount++;

  document.getElementById('confirm-camera-panel').hidden = false;

  navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' } }, audio: false })
    .then(function(stream) {
      confirmCameraStream = stream;
      document.getElementById('confirm-camera-video').srcObject = stream;
    })
    .catch(function() {
      closeConfirmCamera();
      document.getElementById('confirm-photo-' + confirmPhotoIdx).click();
    });
}

function captureConfirmPhoto() {
  const video = document.getElementById('confirm-camera-video');
  const canvas = document.getElementById('confirm-camera-canvas');
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  canvas.getContext('2d').drawImage(video, 0, 0);

  closeConfirmCamera();

  canvas.toBlob(function(blob) {
    const file = new File([blob], 'photo.jpg', { type: 'image/jpeg' });
    const input = document.getElementById('confirm-photo-' + confirmPhotoIdx);
    const dt = new DataTransfer();
    dt.items.add(file);
    input.files = dt.files;
    handleConfirmPhotoSelected(input);
  }, 'image/jpeg', 0.92);
}

function closeConfirmCamera() {
  if (confirmCameraStream) {
    confirmCameraStream.getTracks().forEach(function(t) { t.stop(); });
    confirmCameraStream = null;
  }
  document.getElementById('confirm-camera-panel').hidden = true;
}


// buttons in the page markup name the function they run in data-action
const ACTIONS = {
  startBarcode, startPhotos, resetBarcode, submitManualBarcode, toggleBarcodeManualForm,
  capturePhoto, closeCamera, openCamera, openFilePicker, addAnotherPhoto, handleDoneClick,
  showLanding, goBackToCapture, toggleMore, captureConfirmPhoto, closeConfirmCamera,
  addConfirmPhoto, openConfirmCamera, addManualPhoto, openManualCamera, captureManualPhoto,
  closeManualCamera, goBack: () => history.back(),
};
document.querySelectorAll('[data-action]').forEach(element => {
  element.addEventListener('click', event => ACTIONS[element.dataset.action](event));
});
