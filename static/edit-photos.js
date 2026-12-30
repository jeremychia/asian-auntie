// item photos page: camera, file picker and the photo-type choice
let _epStream = null;
let _epPendingSource = null; // 'camera' or 'file'

// ── Type chip selection ───────────────────────────────────────────
function epSelectType(type) {
  document.querySelectorAll('#ep-pending [data-type]').forEach(function (btn) {
    btn.classList.toggle('add-chip--active', btn.dataset.type === type);
  });
}

function _epSelectedType() {
  const active = document.querySelector('#ep-pending [data-type].add-chip--active');
  return active ? active.dataset.type : 'appearance';
}

// ── Camera ────────────────────────────────────────────────────────
function epOpenCamera() {
  document.getElementById('ep-camera-panel').hidden = false;
  document.getElementById('ep-add-bar').hidden = true;

  navigator.mediaDevices
    .getUserMedia({ video: { facingMode: 'environment' }, audio: false })
    .then(function (s) {
      _epStream = s;
      document.getElementById('ep-camera-video').srcObject = s;
    })
    .catch(function () {
      epCloseCamera();
      document.getElementById('ep-file-input').click();
    });
}

function epCloseCamera() {
  if (_epStream) {
    _epStream.getTracks().forEach(function (t) { t.stop(); });
    _epStream = null;
  }
  document.getElementById('ep-camera-panel').hidden = true;
  document.getElementById('ep-add-bar').hidden = false;
}

function epCapture() {
  const video = document.getElementById('ep-camera-video');
  const canvas = document.getElementById('ep-camera-canvas');
  const vw = video.videoWidth;
  const vh = video.videoHeight;
  const side = Math.min(vw, vh);
  canvas.width = side;
  canvas.height = side;
  canvas.getContext('2d').drawImage(video, (vw - side) / 2, (vh - side) / 2, side, side, 0, 0, side, side);
  epCloseCamera();

  canvas.toBlob(function (blob) {
    const file = new File([blob], 'photo.jpg', { type: 'image/jpeg' });
    const input = document.getElementById('ep-camera-file');
    const dt = new DataTransfer();
    dt.items.add(file);
    input.files = dt.files;

    // Show pending preview
    const reader = new FileReader();
    reader.onload = function (e) { epShowPending(e.target.result, 'camera'); };
    reader.readAsDataURL(blob);
  }, 'image/jpeg', 0.92);
}

// ── File picker ───────────────────────────────────────────────────
function epFileSelected(input) {
  const file = input.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = function (e) { epShowPending(e.target.result, 'file'); };
  reader.readAsDataURL(file);
}

// ── Pending preview ───────────────────────────────────────────────
function epShowPending(dataUrl, source) {
  _epPendingSource = source;
  document.getElementById('ep-pending-img').src = dataUrl;
  // Reset type chips to 'appearance'
  epSelectType('appearance');
  document.getElementById('ep-add-bar').hidden = true;
  document.getElementById('ep-pending').hidden = false;
}

function epCancelPending() {
  document.getElementById('ep-pending').hidden = true;
  document.getElementById('ep-add-bar').hidden = false;
  _epPendingSource = null;
  // Clear file input so the same file can be re-selected
  document.getElementById('ep-file-input').value = '';
}

function epSubmitPending() {
  const type = _epSelectedType();
  if (_epPendingSource === 'camera') {
    document.getElementById('ep-camera-type').value = type;
    document.getElementById('ep-camera-form').submit();
  } else {
    document.getElementById('ep-upload-type').value = type;
    document.getElementById('ep-upload-form').submit();
  }
}

document.querySelectorAll('select[data-autosubmit]').forEach(function (select) {
  select.addEventListener('change', function () { select.form.submit(); });
});
document.getElementById('ep-camera-btn').addEventListener('click', epOpenCamera);
document.getElementById('ep-camera-cancel').addEventListener('click', epCloseCamera);
document.getElementById('ep-camera-capture').addEventListener('click', epCapture);
document.querySelectorAll('#ep-pending [data-type]').forEach(function (chip) {
  chip.addEventListener('click', function () { epSelectType(chip.dataset.type); });
});
document.getElementById('ep-pending-discard').addEventListener('click', epCancelPending);
document.getElementById('ep-pending-submit').addEventListener('click', epSubmitPending);
document.getElementById('ep-file-input').addEventListener('change', function (event) {
  epFileSelected(event.target);
});
