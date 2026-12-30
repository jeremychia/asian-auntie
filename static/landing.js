// landing page: try-it ingredient picker
(function () {
  const INGREDIENTS = JSON.parse(document.getElementById('pantry-vocab').textContent).sort();

  let ingredients = [];

  const input     = document.getElementById('lp-ingredient-input');
  const addBtn    = document.getElementById('lp-add-btn');
  const chipArea  = document.getElementById('lp-chip-area');
  const chipList  = document.getElementById('lp-chip-list');
  const acList    = document.getElementById('lp-autocomplete-list');
  const resultsArea   = document.getElementById('lp-results-area');
  const recipeList    = document.getElementById('lp-recipe-list');
  const noResults     = document.getElementById('lp-no-results');
  const resultsTitle  = document.getElementById('lp-results-title');

  function addIngredient(name) {
    name = name.trim();
    if (!name) return;
    if (ingredients.find(i => i.toLowerCase() === name.toLowerCase())) {
      input.value = '';
      closeAC();
      return;
    }
    ingredients.push(name);
    input.value = '';
    closeAC();
    renderChips();
    doSearch();
  }

  addBtn.addEventListener('click', () => addIngredient(input.value));
  input.addEventListener('keydown', e => {
    if (e.key === 'Enter') { e.preventDefault(); addIngredient(input.value); }
    if (e.key === 'Escape') closeAC();
  });

  input.addEventListener('input', () => {
    const q = input.value.trim().toLowerCase();
    if (!q) { closeAC(); return; }
    const matches = INGREDIENTS.filter(i => i.toLowerCase().includes(q)).slice(0, 8);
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
    if (!e.target.closest('.manual-input-wrap')) closeAC();
  });

  function closeAC() { acList.hidden = true; acList.innerHTML = ''; }

  function renderChips() {
    chipList.innerHTML = '';
    chipArea.hidden = ingredients.length === 0;
    ingredients.forEach((name, idx) => {
      const chip = document.createElement('button');
      chip.type = 'button';
      chip.className = 'chip chip--active';
      chip.setAttribute('role', 'listitem');

      const label = document.createElement('span');
      label.textContent = name;
      chip.appendChild(label);

      const remove = document.createElement('span');
      remove.className = 'chip__remove';
      remove.textContent = '×';
      remove.setAttribute('aria-label', 'Remove ' + name);
      chip.appendChild(remove);

      chip.addEventListener('click', e => {
        if (e.target === remove || e.target.classList.contains('chip__remove')) {
          ingredients.splice(idx, 1);
          renderChips();
          doSearch();
        }
      });

      chipList.appendChild(chip);
    });
  }

  async function doSearch() {
    if (!ingredients.length) {
      resultsArea.hidden = true;
      return;
    }
    try {
      const params = new URLSearchParams({ ingredients: ingredients.join(',') });
      const resp = await fetch('/search?' + params);
      if (!resp.ok) return;
      const { results } = await resp.json();
      renderResults(results);
    } catch (_) {}
  }

  const PREVIEW_COUNT = 3;

  function renderResults(results) {
    resultsArea.hidden = false;
    recipeList.innerHTML = '';
    noResults.hidden = results.length > 0;
    resultsTitle.textContent = results.length
      ? results.length + ' recipe' + (results.length !== 1 ? 's' : '') + ' found'
      : '';

    const visible = results.slice(0, PREVIEW_COUNT);
    const hidden  = results.slice(PREVIEW_COUNT);

    visible.forEach(r => recipeList.appendChild(makeCard(r)));

    if (hidden.length) {
      const gate = document.createElement('div');
      gate.className = 'lp-results-gate';
      gate.innerHTML = `
        <p class="lp-results-gate__msg">
          + ${hidden.length} more recipe${hidden.length !== 1 ? 's' : ''} — sign up free to see them all.
        </p>
        <a href="/register" class="btn btn-primary">Get started for free</a>
      `;
      recipeList.appendChild(gate);
    }
  }

  function makeCard(r) {
    const card = document.createElement('div');
    card.className = 'recipe-card';

    const matchClass = r.match_pct >= 80 ? 'match--high'
                     : r.match_pct >= 50 ? 'match--mid'
                                         : 'match--low';

    const missingSnippet = r.missing.length
      ? '· Missing: <span class="recipe-card__missing">'
        + r.missing.slice(0, 3).map(esc).join(', ')
        + (r.missing.length > 3 ? ' +' + (r.missing.length - 3) + ' more' : '')
        + '</span>'
      : '';

    card.innerHTML = `
      <div class="recipe-card__header">
        <div class="recipe-card__title-row">
          <span class="recipe-card__name">${esc(r.name)}</span>
          <span class="recipe-card__match ${matchClass}">${r.match_pct}%</span>
        </div>
        <div class="recipe-card__meta">
          <span class="recipe-card__source">${esc(r.source)}</span>
          <span class="recipe-card__dot">·</span>
          <span class="recipe-card__cuisine">${esc(r.cuisine)}</span>
          ${r.cook_time ? '<span class="recipe-card__dot">·</span><span class="recipe-card__time">' + esc(r.cook_time) + '</span>' : ''}
        </div>
      </div>
      <div class="recipe-card__summary">
        You have <strong>${r.matched_count} of ${r.total_count}</strong> ingredients ${missingSnippet}
      </div>
    `;

    card.style.cursor = 'pointer';
    card.addEventListener('click', () => openModal(r));
    return card;
  }

  const modal = document.getElementById('lp-recipe-modal');
  const modalBody = document.getElementById('lp-recipe-modal-body');

  modal.querySelector('.lp-recipe-modal__close').addEventListener('click', () => modal.close());
  modal.addEventListener('click', e => { if (e.target === modal) modal.close(); });

  function openModal(r) {
    const matchClass = r.match_pct >= 80 ? '' : (r.match_pct >= 50 ? 'rd-pct--mid' : 'rd-pct--low');
    const barClass   = r.match_pct >= 80 ? '' : (r.match_pct >= 50 ? 'rd-bar-fill--mid' : 'rd-bar-fill--low');

    const statusHtml = r.missing.length === 0
      ? 'Have <strong>everything</strong> you need'
      : r.missing.length === 1
        ? 'Just missing <strong>' + esc(r.missing[0]) + '</strong>'
        : 'You have <strong>' + r.matched_count + ' of ' + r.total_count + '</strong> ingredients';

    const haveRows = (r.matched || []).map(i =>
      `<li class="ing-row ing-row--have"><span class="ing-row__dot" aria-hidden="true">✓</span><span class="ing-row__name">${esc(i)}</span></li>`
    ).join('');

    const needRows = (r.missing || []).map(i =>
      `<li class="ing-row ing-row--need"><span class="ing-row__dot" aria-hidden="true">○</span><span class="ing-row__name">${esc(i)}</span></li>`
    ).join('');

    const ctaHtml = r.source_url
      ? `<a href="${esc(r.source_url)}" target="_blank" rel="noopener" class="btn btn-primary btn-full recipe-detail__cta">View full recipe on ${esc(r.source)} ↗</a>`
      : `<p class="source-unavailable">Source currently unavailable.</p>`;

    modalBody.innerHTML = `
      <div class="rd-header">
        <div class="rd-title-row">
          <h2 class="rd-title">${esc(r.name)}</h2>
          <span class="rd-pct ${matchClass}">${r.match_pct}%</span>
        </div>
        <div class="rd-meta">
          <span>${esc(r.source)}</span>
          <span class="rd-meta-dot">·</span>
          <span>${esc(r.cuisine)}</span>
          ${r.cook_time ? '<span class="rd-meta-dot">·</span><span>' + esc(r.cook_time) + '</span>' : ''}
          ${r.difficulty ? '<span class="rd-meta-dot">·</span><span>' + esc(r.difficulty) + '</span>' : ''}
        </div>
        <div class="rd-bar"><div class="rd-bar-fill ${barClass}" style="width:${r.match_pct}%"></div></div>
        <p class="rd-status">${statusHtml}</p>
      </div>
      ${haveRows ? `<p class="rd-ing-heading">In your pantry · ${r.matched.length}</p><ul class="ing-list">${haveRows}</ul>` : ''}
      ${needRows ? `<p class="rd-ing-heading">Still need · ${r.missing.length}</p><ul class="ing-list">${needRows}</ul>` : ''}
      ${ctaHtml}
    `;
    modal.showModal();
  }

  function esc(s) {
    return String(s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }
})();
