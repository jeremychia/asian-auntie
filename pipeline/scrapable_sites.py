"""Print the site keys a scrape-all run should cover, skipping sites that need a missing ANTHROPIC_API_KEY."""

import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

from pipeline.sites import SITES, needs_anthropic_key  # noqa: E402

has_key = bool(os.environ.get("ANTHROPIC_API_KEY"))
keys = []
for key, site in SITES.items():
    if needs_anthropic_key(site) and not has_key:
        print(f"::warning::skipping {key}: it needs ANTHROPIC_API_KEY", file=sys.stderr)
        continue
    keys.append(key)
print(" ".join(keys))
