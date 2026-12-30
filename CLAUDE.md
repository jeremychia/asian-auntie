# Asian Auntie — Claude Code Guide

## Project overview

Asian Auntie is a Flask web app that helps users track perishable pantry items and discover Asian recipes that use what they have. Users photograph or scan pantry items; AI recognition extracts the name and expiry date; a recipe engine suggests what to cook.

## Tech stack

- **Backend**: Python / Flask, SQLAlchemy, Flask-Login, Flask-WTF, Flask-Migrate (Alembic), Flask-JWT-Extended
- **Database**: SQLite in dev, Postgres-compatible in prod
- **AI**: OpenAI API (vision) for item recognition via `app/recognition/`
- **Frontend**: Server-rendered Jinja2 templates, vanilla JS, no build step
- **Package manager**: `uv` (not pip/poetry)

## Common commands

```bash
make dev          # run dev server on :8080
make setup        # install deps, configure pre-commit, apply migrations
make migrate msg="describe change"  # generate + apply a migration
```

Or directly:

```bash
uv run flask --app wsgi run --debug
uv run flask --app wsgi db upgrade
uv run flask --app wsgi db migrate -m "..."
```

## Project layout

```
app/
  __init__.py          # app factory
  models.py            # SQLAlchemy models; Item.set_name, remove, restore, owned_or_404
  extensions.py        # db, login_manager, etc.
  storage.py           # save, read and delete photo files (cloud storage or local folder)
  domain/              # business rules with no Flask: item types, removal reasons, expiry, locations
  integrations/        # Open Food Facts client
  auth/                # login / register routes + forms
  perishables/         # the pantry (main feature)
    add.py             # add an item: photo, barcode or manual, one function per step
    items.py           # dashboard and changes to existing items
    audit.py           # the pantry check
    forms.py           # AddItemForm, INGREDIENT_TYPE_MAP
  photos/              # photo routes and upload handling
  recipes/             # recipe search + display
  settings/            # settings page and account deletion
  api/                 # JWT-auth REST endpoints
  recognition/         # vision service for item identification (Groq, then OpenAI)
  notifications/       # Web Push subscribe and the daily scheduler
pantry_core/           # PANTRY_ITEMS and the ingredient matcher; no Flask, shared with pipeline/
config.py              # Config / DevelopmentConfig / ProductionConfig
migrations/versions/   # Alembic migration files
templates/             # Jinja2 templates
static/                # CSS, JS, icons
uploads/               # user-uploaded photos (gitignored)
pipeline/              # offline recipe scraping pipeline, with its own pyproject.toml
```

## Data model — Item

Key fields on the `Item` model (`app/models.py`):

| Column           | Type        | Notes                                                                                                   |
| ---------------- | ----------- | ------------------------------------------------------------------------------------------------------- |
| `name`           | String(256) | Raw name as entered/recognised (e.g. "Creamises Kokomilch")                                             |
| `standard_name`  | String(256) | Canonical pantry ingredient mapped from `PANTRY_ITEMS` (e.g. "Coconut milk") — used for recipe matching |
| `item_type`      | String(32)  | One of `ITEM_TYPES` in `app/domain/items.py`                                                            |
| `location`       | String(32)  | Storage location; defaults in `app/domain/locations.py`, users can set their own                        |
| `barcode`        | String(64)  | Raw barcode value if item was identified via barcode scan                                               |
| `expiry_date`    | Date        |                                                                                                         |
| `removed_at`     | DateTime    | Null while active; set on use/discard/mistake                                                           |
| `removal_reason` | String(32)  | One of `REMOVAL_REASONS` in `app/domain/items.py`; set only through `Item.remove`                       |

## Item add flow

Photo and barcode end at a `step=confirm` POST that creates the item; manual saves from `step=manual`. Each step is its own function in `app/perishables/add.py`:

1. **Photo** — user takes photos → AI recognition → confirm card pre-filled
2. **Barcode** — JS scans barcode → `barcode_lookup` endpoint hits Open Food Facts → `barcode_confirm` step → confirm card
3. **Manual** — plain form, no recognition

`Item.set_name` sets `standard_name`: the ingredient the user picked, or else the best `pantry_core.matching.normalize_ingredient` match for the name. Every add and edit path, web and API, goes through it.

## PANTRY_ITEMS list

The canonical ingredient list lives in `pantry_core/items.py` as `PANTRY_ITEMS`. The app, the pipeline and the scripts import it from there. The add-item page receives it from the server, so there is no second copy to keep in sync.

## Migrations

Always use `batch_alter_table` for SQLite compatibility:

```python
def upgrade():
    with op.batch_alter_table("items", schema=None) as batch_op:
        batch_op.add_column(sa.Column("my_col", sa.String(64), nullable=True))
```

Revision IDs must be unique across all files in `migrations/versions/`. Find the current head with `uv run flask --app wsgi db heads`.

## Environment variables

See `.env.example`. Key vars:

- `FLASK_SECRET_KEY`
- `DATABASE_URL` (defaults to SQLite)
- `GROQ_API_KEY` or `OPENAI_API_KEY` — photo recognition; Groq is tried first
- `OFF_USER_AGENT` — name and contact sent to Open Food Facts
- `VAPID_PRIVATE_KEY` / `VAPID_PUBLIC_KEY` — for Web Push notifications

## Style conventions

- No comments unless the _why_ is non-obvious
- No trailing summaries in AI responses
- `uv` for all Python tooling, never `pip` directly
