// suggests pantry ingredients for what has been typed, closest first; shared by every ingredient box
window.matchIngredients = (() => {
  function score(item, query) {
    const name = item.toLowerCase();
    if (name.includes(query)) return 100 + (query.length / name.length) * 10;
    let matched = 0;
    for (let i = 0; i < name.length && matched < query.length; i++) {
      if (name[i] === query[matched]) matched++;
    }
    return matched === query.length ? 10 + (query.length / name.length) * 10 : 0;
  }

  return function matchIngredients(typed, items, limit = 6) {
    const query = typed.trim().toLowerCase();
    if (query.length < 2) return [];
    return items
      .map((item) => ({ item, score: score(item, query) }))
      .filter((match) => match.score > 0)
      .sort((a, b) => b.score - a.score)
      .slice(0, limit)
      .map((match) => match.item);
  };
})();
