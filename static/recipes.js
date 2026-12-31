// recipe search: ingredient chips, filters, results and feedback
const RECIPES = JSON.parse(document.getElementById('recipes-data').textContent);

(function () {
  const MAX_CHIPS = 6;

  // ── Ingredient vocabulary ────────────────────────────────────
  const INGREDIENTS = RECIPES.vocab;

  const PANTRY = RECIPES.pantry;

  const SKIPPED = new Set(RECIPES.skipped);

  const MADE = new Set(RECIPES.made);

  // ── State ────────────────────────────────────────────────────
  let ingredients = [];
  let pantryLoaded = false;
  let showAllChips = false;
  let showAddInput = false;
  let currentPage = 1;
  let currentIngredients = [];
  let currentSort = 'match';
  let currentCuisines = [];
  let currentWebsite = '';
  let currentTitle = '';
  let totalResults = 0;
  let searchDebounce = null;
  let pendingScrollY = 0;
  const STATE_KEY = 'recipePageState';

  // ── DOM ──────────────────────────────────────────────────────
  const emptyState    = document.getElementById('empty-state');
  const chipArea      = document.getElementById('chip-area');
  const chipList      = document.getElementById('chip-list');
  const addInputRow   = document.getElementById('add-input-row');
  const manualInput   = document.getElementById('manual-input');
  const addManualBtn  = document.getElementById('add-manual-btn');
  const acList        = document.getElementById('autocomplete-list');
  const ingFoot       = document.getElementById('ing-foot');
  const clearAllBtn   = document.getElementById('clear-all-btn');
  const ingHeadText   = document.getElementById('ing-heading-text');
  const loadPantryBtn = document.getElementById('load-pantry-btn');
  const resultsArea   = document.getElementById('results-area');
  const recipeList    = document.getElementById('recipe-list');
  const noRecipesMsg  = document.getElementById('no-recipes-msg');
  const loadingState  = document.getElementById('loading-state');
  const resultsCount  = document.getElementById('results-count');
  const loadMoreBtn   = document.getElementById('load-more-btn');
  const showAllBtn    = document.getElementById('show-all-btn');
  const sortFilter    = document.getElementById('sort-filter');
  const websiteFilter = document.getElementById('website-filter');
  const titleFilter   = document.getElementById('title-filter');

  // ── Save / restore state across recipe detail navigation ────
  function saveState() {
    try {
      sessionStorage.setItem(STATE_KEY, JSON.stringify({
        ingredients, pantryLoaded, currentSort, currentCuisines, currentWebsite, currentTitle,
        scrollY: window.scrollY,
      }));
    } catch (_) {}
  }

  (function restoreState() {
    try {
      const raw = sessionStorage.getItem(STATE_KEY);
      if (!raw) return;
      sessionStorage.removeItem(STATE_KEY);
      const state = JSON.parse(raw);
      if (!state.ingredients || !state.ingredients.length) return;
      ingredients    = state.ingredients;
      pantryLoaded   = state.pantryLoaded   || false;
      currentSort    = state.currentSort    || 'match';
      currentCuisines = Array.isArray(state.currentCuisines) ? state.currentCuisines : [];
      currentWebsite = state.currentWebsite || '';
      currentTitle   = state.currentTitle   || '';
      pendingScrollY = state.scrollY || 0;
      if (sortFilter)    sortFilter.value = currentSort;
      if (websiteFilter) websiteFilter.value = currentWebsite;
      if (titleFilter)   titleFilter.value = currentTitle;
      // Restore cuisine chip states
      document.querySelectorAll('#cuisine-chips .rf-cuisine-chip').forEach(chip => {
        const val = chip.dataset.cuisine;
        const on = currentCuisines.includes(val);
        chip.querySelector('input').checked = on;
        chip.classList.toggle('rf-cuisine-chip--on', on);
      });
      render();
      search();
    } catch (_) {}
  })();

  // ── Load pantry ──────────────────────────────────────────────
  if (loadPantryBtn && !loadPantryBtn.disabled) {
    loadPantryBtn.addEventListener('click', () => {
      if (pantryLoaded) return;
      PANTRY.forEach(name => {
        if (!ingredients.find(i => norm(i.label) === norm(name))) {
          ingredients.push({ label: name, active: true, source: 'pantry' });
        }
      });
      pantryLoaded = true;
      render();
      search();
    });
  }

  // ── Clear all ────────────────────────────────────────────────
  window.clearAll = function() {
    ingredients = [];
    pantryLoaded = false;
    showAllChips = false;
    showAddInput = false;
    render();
    resultsArea.hidden = true;
    recipeList.innerHTML = '';
  };

  // ── Begin add ────────────────────────────────────────────────
  window.beginAdd = function() {
    showAddInput = true;
    render();
    setTimeout(() => manualInput && manualInput.focus(), 30);
  };

  // ── Render ───────────────────────────────────────────────────
  function render() {
    const hasChips = ingredients.length > 0;

    // Empty state vs chip area
    emptyState.hidden = hasChips || showAddInput;
    chipArea.hidden   = !hasChips;
    addInputRow.hidden = !showAddInput;
    ingFoot.hidden    = !hasChips && !showAddInput;
    clearAllBtn.hidden = !hasChips;

    // Heading
    if (hasChips) {
      ingHeadText.innerHTML = `Cooking with <span class="rf-ing__count">${ingredients.length} ingredient${ingredients.length !== 1 ? 's' : ''}</span>`;
    } else {
      ingHeadText.textContent = 'Your ingredients';
    }

    // Chips
    chipList.innerHTML = '';
    const visible = showAllChips ? ingredients : ingredients.slice(0, MAX_CHIPS);
    const hidden  = ingredients.length - visible.length;

    visible.forEach((ing, idx) => {
      const chip = document.createElement('span');
      chip.className = 'rf-chip';
      chip.setAttribute('role', 'listitem');
      chip.textContent = ing.label;

      const x = document.createElement('button');
      x.type = 'button';
      x.className = 'rf-chip__x';
      x.setAttribute('aria-label', 'Remove ' + ing.label);
      x.textContent = '×';
      x.addEventListener('click', () => { rfAnnounce(ing.label + ' removed'); ingredients.splice(idx, 1); showAllChips = false; render(); markDirty(); });
      chip.appendChild(x);
      chipList.appendChild(chip);
    });

    if (hidden > 0) {
      const more = document.createElement('span');
      more.setAttribute('role', 'button');
      more.setAttribute('tabindex', '0');
      more.className = 'rf-chip--more';
      more.textContent = `+${hidden} more`;
      more.addEventListener('click', () => { showAllChips = true; render(); });
      more.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); showAllChips = true; render(); } });
      chipList.appendChild(more);
    }

    if (!showAddInput) {
      const addChip = document.createElement('span');
      addChip.className = 'rf-chip rf-chip--add';
      addChip.textContent = '+ Add';
      addChip.setAttribute('role', 'button');
      addChip.setAttribute('tabindex', '0');
      addChip.setAttribute('aria-label', 'Add an ingredient');
      addChip.addEventListener('click', () => { showAddInput = true; render(); setTimeout(() => manualInput && manualInput.focus(), 30); });
      addChip.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); showAddInput = true; render(); setTimeout(() => manualInput && manualInput.focus(), 30); } });
      chipList.appendChild(addChip);
    }
  }

  // ── Manual add ───────────────────────────────────────────────
  function rfAnnounce(msg) {
    const el = document.getElementById('rf-announce');
    if (!el) return;
    el.textContent = '';
    requestAnimationFrame(() => { el.textContent = msg; });
  }

  function addIngredient(name) {
    name = name.trim();
    if (!name) return;
    if (ingredients.find(i => norm(i.label) === norm(name))) {
      manualInput.value = '';
      closeAC();
      return;
    }
    ingredients.push({ label: name, active: true, source: 'manual' });
    rfAnnounce(name + ' added');
    manualInput.value = '';
    showAddInput = false;
    closeAC();
    render();
    markDirty();
  }

  addManualBtn.addEventListener('click', () => addIngredient(manualInput.value));
  manualInput.addEventListener('keydown', e => {
    if (e.key === 'Enter') { e.preventDefault(); addIngredient(manualInput.value); }
    if (e.key === 'Escape') { showAddInput = false; manualInput.value = ''; closeAC(); render(); }
  });

  // ── Autocomplete ─────────────────────────────────────────────
  manualInput.addEventListener('input', () => {
    const matches = matchIngredients(manualInput.value, INGREDIENTS);
    if (!matches.length) { closeAC(); return; }
    acList.innerHTML = '';
    matches.forEach(m => {
      const li = document.createElement('li');
      li.role = 'option';
      li.className = 'autocomplete-item';
      li.textContent = m;
      li.addEventListener('mousedown', e => { e.preventDefault(); addIngredient(m); });
      acList.appendChild(li);
    });
    acList.hidden = false;
  });
  document.addEventListener('click', e => {
    if (!e.target.closest('#add-input-row')) closeAC();
  });
  function closeAC() { acList.hidden = true; acList.innerHTML = ''; }

  // ── Expired items setting ────────────────────────────────────
  const expiredStatus  = document.getElementById('expired-status');
  const pantryCount    = document.getElementById('pantry-count');

  window.setExpired = async function(days) {
    document.querySelectorAll('.rf-filter-pill[data-expired]').forEach(btn => {
      btn.classList.toggle('rf-filter-pill--on', btn.dataset.expired === String(days));
    });
    if (expiredStatus) expiredStatus.textContent = 'Saving…';
    try {
      const resp = await fetch('/settings/expired-items', {
        method: 'POST',
        headers: window.Auntie.csrfHeaders(),
        body: JSON.stringify({ days }),
      });
      if (resp.ok) {
        const itemsResp = await fetch('/recipes/pantry-items');
        if (itemsResp.ok) {
          const { items } = await itemsResp.json();
          PANTRY.length = 0;
          items.forEach(i => PANTRY.push(i));
          if (pantryCount) pantryCount.textContent = `${items.length} item${items.length !== 1 ? 's' : ''}`;
          if (pantryLoaded) {
            items.forEach(name => {
              if (!ingredients.find(i => norm(i.label) === norm(name))) {
                ingredients.push({ label: name, active: true, source: 'pantry' });
              }
            });
            ingredients = ingredients.filter(i => i.source === 'manual' || items.find(n => norm(n) === norm(i.label)));
            render();
            markDirty();
          }
        }
        if (expiredStatus) { expiredStatus.textContent = 'Saved'; setTimeout(() => { expiredStatus.textContent = ''; }, 2000); }
      } else {
        if (expiredStatus) expiredStatus.textContent = 'Error';
      }
    } catch (_) {
      if (expiredStatus) expiredStatus.textContent = 'Error';
    }
  };

  // ── Filters ──────────────────────────────────────────────────
  if (sortFilter) sortFilter.addEventListener('change', () => { currentSort = sortFilter.value; markDirty(); });
  if (websiteFilter) websiteFilter.addEventListener('change', () => { currentWebsite = websiteFilter.value; describeFilters(); markDirty(); });

  // the cuisines chosen at sign-up filter every search, so name them while the options are closed
  const optionsSummary = document.querySelector('#options-details > summary');
  function describeFilters() {
    if (!optionsSummary) return;
    const active = [...currentCuisines, ...(currentWebsite ? [currentWebsite] : [])];
    optionsSummary.textContent = active.length ? `Options · only ${active.join(', ')}` : 'Options';
  }
  if (titleFilter) titleFilter.addEventListener('input', () => { currentTitle = titleFilter.value.trim(); markDirty(); });

  // Cuisine chips — read initial state from server-rendered checkboxes
  currentCuisines = [...document.querySelectorAll('#cuisine-chips .rf-cuisine-chip input:checked')].map(el => el.value);
  describeFilters();
  document.querySelectorAll('#cuisine-chips .rf-cuisine-chip').forEach(chip => {
    chip.addEventListener('click', () => {
      const cb = chip.querySelector('input');
      cb.checked = !cb.checked;
      chip.classList.toggle('rf-cuisine-chip--on', cb.checked);
      currentCuisines = [...document.querySelectorAll('#cuisine-chips .rf-cuisine-chip input:checked')].map(el => el.value);
      describeFilters();
      markDirty();
      fetch('/settings/cuisine-prefs', {
        method: 'POST',
        headers: window.Auntie.csrfHeaders(),
        body: JSON.stringify({ cuisine_prefs: currentCuisines }),
      });
    });
  });

  const hideSkippedToggle = document.getElementById('hide-skipped-toggle');
  if (hideSkippedToggle) {
    hideSkippedToggle.addEventListener('change', () => {
      recipeList.classList.toggle('recipe-list--hide-skipped', hideSkippedToggle.checked);
    });
  }

  // ── Search ───────────────────────────────────────────────────
  function markDirty() {
    const anyActive = ingredients.some(i => i.active);
    if (!anyActive) { resultsArea.hidden = true; return; }
    clearTimeout(searchDebounce);
    searchDebounce = setTimeout(doSearch, 150);
  }

  function search() {
    const active = ingredients.filter(i => i.active).map(i => i.label);
    if (!active.length) { resultsArea.hidden = true; return; }
    currentIngredients = active;
    currentPage = 1;
    recipeList.innerHTML = '';
    resultsArea.hidden = true;
    loadingState.hidden = false;
    fetchPage(active, 1, false).then(({ results, total, has_more }) => {
      totalResults = total;
      loadingState.hidden = true;
      resultsArea.hidden = false;
      noRecipesMsg.hidden = results.length > 0;
      resultsCount.textContent = total ? `${total} recipe${total !== 1 ? 's' : ''}` : '';
      recipeList.innerHTML = '';
      results.forEach(r => recipeList.appendChild(makeCard(r)));
      updatePagination(has_more, total - results.length);
      if (pendingScrollY) {
        const sy = pendingScrollY;
        pendingScrollY = 0;
        requestAnimationFrame(() => window.scrollTo(0, sy));
      }
    }).catch(() => { loadingState.hidden = true; });
  }

  function doSearch() {
    const active = ingredients.filter(i => i.active).map(i => i.label);
    if (!active.length) { resultsArea.hidden = true; return; }
    search();
  }

  async function fetchPage(active, page, showAll) {
    const resp = await fetch('/recipes/search', {
      method: 'POST',
      headers: window.Auntie.csrfHeaders(),
      body: JSON.stringify({ ingredients: active, page, show_all: showAll, sort: currentSort, cuisines: currentCuisines, website: currentWebsite, title: currentTitle }),
    });
    if (!resp.ok) throw new Error('search failed');
    return resp.json();
  }

  function updatePagination(hasMore, remaining) {
    loadMoreBtn.hidden = !hasMore;
    showAllBtn.hidden = !hasMore;
    if (hasMore) {
      loadMoreBtn.textContent = `Load more (${remaining} remaining)`;
      showAllBtn.textContent = `Show all ${totalResults} results`;
    }
  }

  loadMoreBtn.addEventListener('click', async () => {
    currentPage += 1;
    try {
      const { results, has_more } = await fetchPage(currentIngredients, currentPage, false);
      results.forEach(r => recipeList.appendChild(makeCard(r)));
      updatePagination(has_more, totalResults - recipeList.children.length);
    } catch (_) {}
  });

  showAllBtn.addEventListener('click', async () => {
    try {
      const { results } = await fetchPage(currentIngredients, 1, true);
      recipeList.innerHTML = '';
      results.forEach(r => recipeList.appendChild(makeCard(r)));
      loadMoreBtn.hidden = true;
      showAllBtn.hidden = true;
    } catch (_) {}
  });

  // ── Card builder ─────────────────────────────────────────────
  function makeCard(r) {
    const pct = r.match_pct;
    const barFill = pct >= 80 ? '' : pct >= 50 ? ' rcard__bar-fill--mid' : ' rcard__bar-fill--low';
    const pctCls  = pct >= 80 ? '' : pct >= 50 ? ' rcard__pct--mid'      : ' rcard__pct--low';

    const missing = r.missing || [];
    let statusHtml;
    if (missing.length === 0) {
      statusHtml = `Have <strong>everything</strong> you need`;
    } else if (missing.length === 1) {
      statusHtml = `Just missing <strong>${esc(missing[0])}</strong>`;
    } else {
      statusHtml = `Missing <strong>${missing.length} ingredients</strong>`;
    }

    const skippedHtml = SKIPPED.has(r.id)
      ? `<div class="rcard__skipped-note">You skipped this before</div>`
      : '';
    const madeHtml = MADE.has(r.id)
      ? `<div class="rcard__made-note">Made before</div>`
      : '';

    const card = document.createElement('a');
    const searched = new URLSearchParams();
    ingredients.filter(i => i.active).forEach(i => searched.append('with', i.label));
    card.href = `/recipes/${encodeURIComponent(r.id)}?${searched}`;
    card.className = SKIPPED.has(r.id) ? 'rcard rcard--skipped' : 'rcard';
    card.addEventListener('click', saveState);
    card.setAttribute('aria-label', `${esc(r.name)}, ${pct}% match`);
    card.innerHTML = `
      <div class="rcard__row1">
        <span class="rcard__name">${esc(r.name)}</span>
        <span class="rcard__pct${pctCls}">${pct}%</span>
      </div>
      <div class="rcard__meta">
        <span>${esc(r.cuisine)}</span>
        ${r.cook_time ? `<span class="rcard__meta-dot">·</span><span>${esc(r.cook_time)}</span>` : ''}
      </div>
      <div class="rcard__bar" aria-hidden="true">
        <div class="rcard__bar-fill${barFill}" style="width:${pct}%"></div>
      </div>
      <div class="rcard__status">${statusHtml}</div>
      ${skippedHtml}${madeHtml}
    `;
    return card;
  }

  // ── Helpers ──────────────────────────────────────────────────
  function norm(s) { return s.toLowerCase().trim(); }
  function esc(s) {
    return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
  }

  clearAllBtn?.addEventListener('click', () => window.clearAll());
  document.getElementById('begin-add-btn')?.addEventListener('click', () => window.beginAdd());
  document.querySelectorAll('.rf-filter-pill[data-expired]').forEach(btn => {
    btn.addEventListener('click', () => window.setExpired(+btn.dataset.expired));
  });
})();
