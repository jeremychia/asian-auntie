// onboarding: cuisine and location choices
const ONBOARDING = JSON.parse(document.getElementById('onboarding-data').textContent);
const GDPR_LOCATIONS = ONBOARDING.gdpr_locations;
const CUISINE_COUNTS = ONBOARDING.cuisine_counts;

let currentStep = 1;
const totalSteps = 4;

function goTo(n) {
  document.getElementById(`step-${currentStep}`).hidden = true;
  currentStep = n;
  document.getElementById(`step-${currentStep}`).hidden = false;
  updateProgress();
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function updateProgress() {
  const pct = ((currentStep - 1) / (totalSteps - 1)) * 100;
  document.getElementById('progress-bar').style.width = pct + '%';
  document.getElementById('step-label').textContent = `Step ${currentStep} of ${totalSteps}`;
}

// Option card toggles — cards are <div> not <label>, so no browser label-activation
// magic; we manage checked state and CSS class entirely in JS.
document.querySelectorAll('.option-card').forEach(card => {
  const input = card.querySelector('input[type="radio"], input[type="checkbox"]');
  if (!input) return;
  card.addEventListener('click', () => {
    if (input.type === 'radio') {
      card.closest('.option-grid').querySelectorAll('.option-card').forEach(c => {
        c.classList.remove('option-card--selected');
        const r = c.querySelector('input[type="radio"]');
        if (r) r.checked = false;
      });
      card.classList.add('option-card--selected');
      input.checked = true;
      updateGdprSection();
    } else {
      input.checked = !input.checked;
      card.classList.toggle('option-card--selected', input.checked);
      updateCuisineFeedback();
    }
  });
});

// Cuisine feedback
function updateCuisineFeedback() {
  const checked = [...document.querySelectorAll('input[name="cuisine_prefs"]:checked')].map(el => el.value);
  const feedbackEl = document.getElementById('cuisine-feedback');
  const textEl = document.getElementById('cuisine-feedback-text');
  if (checked.length === 0) {
    feedbackEl.hidden = true;
    return;
  }
  const total = checked.reduce((sum, c) => sum + (CUISINE_COUNTS[c] || 0), 0);
  const cuisineList = checked.join(', ');
  textEl.textContent = `${total} recipes available across ${cuisineList}`;
  feedbackEl.hidden = false;
}

// Navigation
document.getElementById('next-1').addEventListener('click', () => goTo(2));
document.getElementById('back-2').addEventListener('click', () => goTo(1));
document.getElementById('next-2').addEventListener('click', () => goTo(3));
document.getElementById('back-3').addEventListener('click', () => goTo(2));
document.getElementById('next-3').addEventListener('click', () => goTo(4));
document.getElementById('back-4').addEventListener('click', () => goTo(3));

document.querySelectorAll('.step-skip').forEach(btn => {
  btn.addEventListener('click', () => goTo(parseInt(btn.dataset.target)));
});


// GDPR section visibility — reacts to location selection
function updateGdprSection() {
  const selected = document.querySelector('input[name="location"]:checked');
  const code = selected ? selected.value : '';
  const gdprSection = document.getElementById('gdpr-section');
  const consentText = document.getElementById('consent-text');
  const isGdpr = GDPR_LOCATIONS.includes(code);
  gdprSection.hidden = !isGdpr;
  if (isGdpr) {
    consentText.textContent =
      'I have read and understood the above, including my GDPR rights. I give my ' +
      'explicit consent for Asian Auntie to process my personal data as described.';
  } else {
    consentText.textContent =
      'I have read and understood the above. I agree to Asian Auntie processing my data as described.';
  }
}


// Consent gate on submit
document.getElementById('submit-btn').addEventListener('click', (e) => {
  const checked = document.getElementById('consent-check').checked;
  const errorEl = document.getElementById('consent-error');
  if (!checked) {
    e.preventDefault();
    errorEl.hidden = false;
    return;
  }
  document.getElementById('consent-hidden').value = 'true';
  errorEl.hidden = true;
});

// ── Other cuisines chip input ────────────────────────────────────────
const CUISINE_SOURCES = {
  'japanese':       'Just One Cookbook or RecipeTin Japan',
  'korean':         'Maangchi or Korean Bapsang',
  'indian':         "Swasthi's Recipes or Hebbar's Kitchen",
  'sri lankan':     'The Flavor Bender or Hungry Lankan',
  'burmese':        'Cooking with Noodles or Burma Love cookbook',
  'laotian':        'Simple Lao Food or Hot Thai Kitchen',
  'cambodian':      'Nyum Bai or The Cambodian Kitchen',
  'bangladeshi':    "Sabita's Kitchen or Dhaka Kitchen",
  'pakistani':      'Fatima Cooks or My Food Story',
  'nepali':         'Cook with Kushi or My Newari Kitchen',
  'mexican':        'Mexico in My Kitchen or Rick Bayless',
  'italian':        'Serious Eats or Smitten Kitchen',
  'french':         'David Lebovitz or French Cooking Academy',
  'greek':          'My Greek Dish or Kopiaste',
  'turkish':        "Ozlem's Turkish Table or Give Recipe",
  'middle eastern': 'Ottolenghi or The Mediterranean Dish',
  'moroccan':       'My Moroccan Food or Taste of Maroc',
  'ethiopian':      'Immaculate Bites or Yohanis Gebreyesus',
  'west african':   'Immaculate Bites or My Diaspora Kitchen',
  'caribbean':      'That Girl Cooks Healthy or Simply Trini Cooking',
  'brazilian':      "Easy Brazilian Food or Olivia's Cuisine",
  'peruvian':       "Peru Delights or Laylita's Recipes",
  'spanish':        'Spain on a Fork or The Spanish Radish',
};

const otherCuisines = [];

function normalise(s) {
  return s.trim().toLowerCase().replace(/\s+/g, ' ');
}

function hintFor(cuisine) {
  const key = normalise(cuisine);
  for (const [k, v] of Object.entries(CUISINE_SOURCES)) {
    if (key === k || key.includes(k) || k.includes(key)) return v;
  }
  return null;
}

function renderChips() {
  const list = document.getElementById('tag-chip-list');
  list.innerHTML = '';
  otherCuisines.forEach((c, i) => {
    const span = document.createElement('span');
    span.className = 'tag-chip';
    span.textContent = c;
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'tag-chip__remove';
    btn.dataset.index = i;
    btn.setAttribute('aria-label', 'Remove ' + c);
    btn.textContent = '×';
    btn.addEventListener('click', () => {
      otherCuisines.splice(+btn.dataset.index, 1);
      renderChips();
      renderHints();
    });
    span.appendChild(btn);
    list.appendChild(span);
  });
  document.getElementById('other-cuisine-hidden').value = JSON.stringify(otherCuisines);
}

function renderHints() {
  const container = document.getElementById('tag-hints');
  container.innerHTML = '';
  otherCuisines.forEach(c => {
    const div = document.createElement('div');
    div.className = 'tag-hint';
    const cuisineSpan = document.createElement('span');
    cuisineSpan.className = 'tag-hint__cuisine';
    cuisineSpan.textContent = c;
    div.appendChild(cuisineSpan);
    const source = hintFor(c);
    if (source) {
      div.appendChild(document.createTextNode(' — no recipes yet, but try '));
      const sourceSpan = document.createElement('span');
      sourceSpan.className = 'tag-hint__source';
      sourceSpan.textContent = source;
      div.appendChild(sourceSpan);
    } else {
      div.appendChild(document.createTextNode(" — we'll look into adding these. Try searching on YouTube in the meantime."));
    }
    container.appendChild(div);
  });
}

function addCuisine(raw) {
  const name = raw.trim();
  if (!name) return;
  // Avoid duplicates (case-insensitive) and already-covered cuisines
  const lower = name.toLowerCase();
  const alreadyCovered = Object.keys(CUISINE_COUNTS).some(c => c.toLowerCase() === lower);
  const alreadyAdded = otherCuisines.some(c => c.toLowerCase() === lower);
  if (alreadyCovered || alreadyAdded) return;
  otherCuisines.push(name.charAt(0).toUpperCase() + name.slice(1));
  renderChips();
  renderHints();
}

const otherInput = document.getElementById('other-cuisine-input');
otherInput.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' || e.key === ',') {
    e.preventDefault();
    addCuisine(otherInput.value.replace(/,$/, ''));
    otherInput.value = '';
  }
});
otherInput.addEventListener('blur', () => {
  if (otherInput.value.trim()) {
    addCuisine(otherInput.value);
    otherInput.value = '';
  }
});

// Init pre-filled other cuisines from server (re-visit case)
const existingOther = ONBOARDING.other_cuisines;
try {
  JSON.parse(existingOther).forEach(c => addCuisine(c));
} catch (_) {}

// Init
updateProgress();
updateCuisineFeedback();
updateGdprSection();
