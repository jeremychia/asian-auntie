// recipe page: back link, source-link tracking and made/skip feedback
const RECIPE = JSON.parse(document.getElementById('recipe-data').textContent);

(function () {
  const backLink = document.getElementById('back-link');
  if (backLink) {
    backLink.addEventListener('click', function (e) {
      if (document.referrer) { e.preventDefault(); history.back(); }
    });
  }
})();

function trackClick(id, url) {
  fetch(`/recipes/${encodeURIComponent(id)}/click`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': getCsrf(),
    },
    keepalive: true,
  }).then(() => {
    window.open(url, '_blank');
  }).catch(() => {
    window.open(url, '_blank');
  });
  return false;
}

function getCsrf() {
  const el = document.querySelector('input[name="csrf_token"]');
  if (el) return el.value;
  const m = document.cookie.match(/csrf_token=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : '';
}

(function () {
  const SKIPPED = new Set(RECIPE.skipped);

  const MADE = new Set(RECIPE.made);

  const recipeId = RECIPE.id;
  const recipeName = RECIPE.name;
  const sessionFeedback = new Set();
  const feedbackSection = document.getElementById('feedback-section');

  function getCsrf() {
    const el = document.querySelector('input[name="csrf_token"]');
    if (el) return el.value;
    const m = document.cookie.match(/csrf_token=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : '';
  }

  // Track view
  fetch(`/recipes/${encodeURIComponent(recipeId)}/view`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': getCsrf(),
    },
  }).catch(() => {});

  // Track external link clicks
  const recipeLink = document.getElementById('recipe-link');
  if (recipeLink) {
    recipeLink.addEventListener('click', (e) => {
      e.preventDefault();
      trackClick(recipeId, recipeLink.dataset.url);
    });
  }

  // Show persistent note if already answered, otherwise prompt after a short delay
  if (feedbackSection && MADE.has(recipeId)) {
    feedbackSection.hidden = false;
    feedbackSection.innerHTML = `<p class="feedback-thanks">You've made this before.</p>`;
  } else if (feedbackSection && SKIPPED.has(recipeId)) {
    feedbackSection.hidden = false;
    feedbackSection.innerHTML = `<p class="feedback-thanks feedback-thanks--muted">You skipped this one before.</p>`;
  } else {
    setTimeout(() => showFeedback(recipeId, recipeName), 300);
  }

  function showFeedback(id, name) {
    if (!feedbackSection || sessionFeedback.has(id)) return;

    feedbackSection.hidden = false;
    feedbackSection.innerHTML = `
      <div class="feedback-prompt">
        <p class="feedback-prompt__question">Did you make this?</p>
        <div class="feedback-prompt__actions">
          <button type="button" class="btn feedback-btn feedback-btn--yes" data-value="yes_made">
            Yes, I made it!
          </button>
          <button type="button" class="btn feedback-btn feedback-btn--no" data-value="not_for_me">
            Not for me
          </button>
        </div>
      </div>
    `;

    feedbackSection.querySelector('.feedback-btn--yes').addEventListener('click', () => {
      submitFeedback(id, 'yes_made', null);
    });

    feedbackSection.querySelector('.feedback-btn--no').addEventListener('click', () => {
      showSkipReasons(id);
    });
  }

  function showSkipReasons(id) {
    feedbackSection.innerHTML = `
      <div class="feedback-prompt">
        <p class="feedback-prompt__question">What put you off?</p>
        <div class="feedback-prompt__reasons">
          <button type="button" class="btn feedback-reason-btn" data-reason="too_complex">Too complex</button>
          <button type="button" class="btn feedback-reason-btn" data-reason="missing_key_ingredient">Missing key ingredient</button>
          <button type="button" class="btn feedback-reason-btn" data-reason="not_my_taste">Not my taste</button>
          <button type="button" class="btn feedback-reason-btn feedback-reason-btn--skip" data-reason="">Skip</button>
        </div>
      </div>
    `;

    feedbackSection.querySelectorAll('.feedback-reason-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const reason = btn.dataset.reason || null;
        submitFeedback(id, 'not_for_me', reason);
      });
    });
  }

  async function submitFeedback(id, feedback, skipReason) {
    sessionFeedback.add(id);
    if (feedback === 'not_for_me') {
      SKIPPED.add(id);
    } else if (feedback === 'yes_made') {
      MADE.add(id);
    }

    feedbackSection.innerHTML = `<p class="feedback-thanks">${
      feedback === 'yes_made' ? 'Great! Enjoy your meal.' : 'Got it. We won\'t push this one.'
    }</p>`;

    try {
      await fetch(`/recipes/${encodeURIComponent(id)}/feedback`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': getCsrf(),
        },
        body: JSON.stringify({ feedback, skip_reason: skipReason }),
      });
    } catch (_) {}
  }
})();
