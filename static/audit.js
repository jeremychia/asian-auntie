// the pantry check: one-item-at-a-time session and the batch stocktake
(function () {
  const card = document.getElementById('audit-card');
  if (!card) return;
  const form = document.getElementById('audit-form');
  const moveDialog = document.getElementById('move-dialog');

  let submitting = false;
  function submitAudit(action, opts) {
    if (submitting) return;
    submitting = true;
    const exits = {
      checkin: 'translateX(130%) rotate(8deg)',
      used:    'translateX(130%) rotate(8deg)',
      skip:    'translateX(40px)',
      discard: 'translateX(-130%) rotate(-8deg)',
      relocate:'translateY(-80px)',
    };
    document.getElementById('audit-action').value = action;
    document.getElementById('audit-new-location').value = (opts && opts.loc) ? opts.loc : '';

    card.style.transition = 'transform 200ms ease-out, opacity 200ms ease-out';
    card.style.transform  = exits[action] || 'translateX(130%)';
    card.style.opacity    = '0';
    setTimeout(function () { form.submit(); }, 210);
  }

  function openMoveDialog() {
    moveDialog.showModal();
  }
  function closeMoveDialog() {
    moveDialog.close();
  }
  function selectLocation(loc) {
    closeMoveDialog();
    submitAudit('relocate', { loc: loc });
  }

  const actions = {
    checkin: function () { submitAudit('checkin'); },
    used: function () { submitAudit('used'); },
    move: openMoveDialog,
    discard: function () { submitAudit('discard'); },
    skip: function () { submitAudit('skip'); },
    'move-cancel': closeMoveDialog,
  };
  document.querySelectorAll('.dqa [data-action]').forEach(function (button) {
    const handler = actions[button.dataset.action];
    if (handler) button.addEventListener('click', handler);
  });

  document.querySelectorAll('.dqa-move-chip[data-location]').forEach(function (chip) {
    chip.addEventListener('click', function () { selectLocation(chip.dataset.location); });
  });

  const freqToggle = document.getElementById('freq-toggle');
  const freqPanel  = document.getElementById('freq-panel');
  const freqLabel  = document.getElementById('freq-toggle-label');
  freqToggle.addEventListener('click', function () {
    const open = freqPanel.hidden;
    freqPanel.hidden = !open;
    freqToggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    freqLabel.textContent = open ? 'Hide frequency setting' : 'How often do you use this?';
  });

  function setFreq(btn, freq, itemId) {
    document.querySelectorAll('.dqa-freq__opt').forEach(function (b) {
      b.classList.remove('dqa-freq__opt--active');
      b.setAttribute('aria-checked', 'false');
    });
    btn.classList.add('dqa-freq__opt--active');
    btn.setAttribute('aria-checked', 'true');
    const fd = new FormData();
    fd.append('csrf_token', window.Auntie.csrfToken());
    fd.append('usage_frequency', freq);
    fetch('/items/' + itemId + '/frequency', { method: 'POST', body: fd });
  }

  document.querySelectorAll('.dqa-freq__opt').forEach(function (btn) {
    btn.addEventListener('click', function () {
      setFreq(btn, btn.dataset.freq, btn.dataset.itemId);
    });
  });

  moveDialog.addEventListener('click', function (e) {
    if (e.target === this) closeMoveDialog();
  });

  document.addEventListener('keydown', function (e) {
    if (e.key === '1') submitAudit('checkin');
    else if (e.key === '2') submitAudit('used');
    else if (e.key === '3') openMoveDialog();
    else if (e.key === '4') submitAudit('discard');
    else if (e.key === 's' || e.key === 'S') submitAudit('skip');
  });
})();

(function () {
  const form = document.getElementById('batch-form');
  const hint = document.getElementById('batch-change-count');
  const btn  = document.getElementById('batch-submit');
  if (!form || !hint) return;
  function countChanges() {
    const n = Array.from(form.querySelectorAll('input[type="radio"]:checked'))
      .filter(r => r.value !== 'checkin').length;
    hint.textContent = n === 0
      ? 'No changes yet — all items will be confirmed as still here.'
      : n + ' item' + (n === 1 ? '' : 's') + ' will be updated.';
  }
  form.addEventListener('change', countChanges);
  if (btn) btn.addEventListener('click', function () {
    if (btn.getAttribute('aria-disabled')) return;
    btn.setAttribute('aria-disabled', 'true');
    btn.style.opacity = '0.6';
    btn.style.pointerEvents = 'none';
    form.submit();
  });
})();
