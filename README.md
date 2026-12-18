# BudgetWise – Personal Expense & Budget Tracker

A Django web application for tracking income and expenses across several
accounts (cash, bank, credit card) and staying on budget with monthly
spending limits. Built as the semester project for **Object-Oriented
Programming with Python**.

| Document | What it covers |
|---|---|
| [`docs/OOP_REPORT.md`](docs/OOP_REPORT.md) | The four OOP pillars in this project, models and relationships, business rules |
| [`docs/TEST_RESULTS.md`](docs/TEST_RESULTS.md) | The latest test run and which requirement each test covers |

---

## Features

- **Accounts** – Cash, bank account (with overdraft) and credit card (with credit limit). Choose from a searchable list of active ISO 4217 currencies per account; amounts honor each currency's minor-unit precision.
- **Transactions & Automatic Currency Conversion** – Record income and expenses in any ISO 4217 currency (e.g. KGS, PKR, INR, EUR) on any account; foreign-currency amounts convert automatically via USD into the account's currency while preserving the original amount and applied exchange rate. Choose a standard dashboard currency on registration or anytime later so spending across all currencies rolls up into one cumulative dashboard total.
- **Budgets** – A monthly limit per expense category and currency, with three policies:
  *Strict* (requires a reason for an over-limit expense), *Flexible* (warns) and *Rollover* (adds last month's unspent money).
- **Dashboard** – Monthly totals, savings rate, a spending-by-category donut chart, a 6-month trend chart, budget progress and recent activity.
- **Search, filter and sort** – By text, type, category, account, date range and amount. Results can be exported to **CSV** or **JSON**.
- **Categories** – Shared default categories (managed by administrators) plus each user's own. Choose a vector icon and colour for each category.
- **Users and roles** – Register, log in and log out. Regular users only ever see their own data. Administrators get an **Admin panel** (default categories, usage overview) and the Django admin.
- **UI** – Responsive layout (phone to desktop), light and dark mode, toast messages, confirmation pages before deleting, and clear validation errors.
- **Languages** – The whole interface is available in **English, Russian and Kyrgyz**. Switch with the **EN / RU / KY** buttons in the sidebar or the public header; the choice is remembered, and without one the browser's preferred language is used. Dates, plural forms and error messages follow the chosen language.

## Tech stack

- Python 3.12+ (tested with 3.13)
- Django 5.2
- SQLite (Django's default relational database)
- Plain HTML templates, CSS and a small amount of vanilla JavaScript – no front-end framework

---

## Installation

```bash
# 1. Get the code
git clone <repository-url> budgetwise
cd budgetwise

# 2. Create and activate a virtual environment
python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# macOS / Linux:
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Create the database (also creates the default categories)
python manage.py migrate

# 5. (Optional) Load demo users and four months of sample data
python manage.py seed_demo
```

## Running the application

```bash
python manage.py runserver
```

Open <http://127.0.0.1:8000/>.

### Running on your phone (same Wi-Fi)

1. Connect your computer and your phone to the **same Wi-Fi network**.
2. Start the server bound to your local network using the built-in helper command:

   ```bash
   python manage.py runphone
   ```

   *(Or manually: `python manage.py runserver 0.0.0.0:8000` — local LAN IP addresses are automatically allowed in `DEBUG` mode, or you can set `DJANGO_ALLOWED_HOSTS` explicitly.)*
3. Open the **Phone URL** printed in your terminal (for example `http://192.168.1.42:8000/`) in Safari or Chrome on your phone.
4. **Optional — Install like an app:** In your phone browser menu, tap **Share → Add to Home Screen** (iOS) or **Menu → Add to Home screen / Install app** (Android). BudgetWise includes a web app manifest (`static/manifest.webmanifest`) and safe-area mobile layout so it opens full-screen with its home screen icon.
5. **Windows Firewall note:** If the page does not load on your phone, make sure Windows Defender Firewall allows Python on Private networks (port `8000`), and note that some university or public Wi-Fi networks enable client isolation (in which case a phone hotspot works great).

If you ran `seed_demo`, you can log in with:

| Username | Password | Role |
|---|---|---|
| `demo` | `demo12345` | Regular user with sample data |
| `admin` | `admin12345` | Administrator (Admin panel + Django admin at `/admin/`) |

These are demo credentials for local use only. To create your own
administrator, run `python manage.py createsuperuser`.
`python manage.py seed_demo --reset` recreates the demo data.

## Running the tests

```bash
python manage.py test
```

There are tests covering models, business rules, OOP behaviour, views,
access control, search, export and the Russian and Kyrgyz translations. See
[`docs/TEST_RESULTS.md`](docs/TEST_RESULTS.md).

## Translations

The Russian and Kyrgyz text lives in `locale/ru/LC_MESSAGES/django.po` and
`locale/ky/LC_MESSAGES/django.po`. Django's usual
`makemessages` / `compilemessages` need GNU gettext, which Windows does not
have, so the project includes its own pure-Python compiler:

```bash
# After editing django.po: rebuild django.mo and check that every
# string marked for translation has a Russian and Kyrgyz translation.
python manage.py compile_translations --check
```

The test suite fails if a marked string has no translation, if a
translation is only the English text copied over, or if `django.mo` is out
of date. For text that should really stay the same in every language (a
brand name, for example), put `#, same-as-source` on the line above its
`msgid`.

## Configuration

Settings are read from environment variables, with safe defaults for local
development:

| Variable | Default | Purpose |
|---|---|---|
| `DJANGO_SECRET_KEY` | development key | **Must** be set in production |
| `DJANGO_DEBUG` | `1` | Set to `0` in production |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` (+ auto LAN IPs in dev) | Comma-separated host names |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | local dev origins | Comma-separated origins (e.g. `https://example.com`) |
| `DJANGO_TIME_ZONE` | `UTC` | e.g. `Asia/Tashkent`, `Europe/London` |

---

## Project structure

```
config/                 Django project (settings, root URLs)
tracker/                Main app
  models.py             Account hierarchy, Category, Tag, Transaction, Budget
  domain/               Business logic as plain Python classes
    policies.py         BudgetPolicy (abstract) + Strict / Warning / Rollover
    services.py         TransactionService – enforces all money rules
    reports.py          MonthlySummary – dashboard calculations
    exporters.py        TransactionExporter (abstract) + CSV / JSON
    exceptions.py       BusinessRuleError hierarchy
  filters.py            TransactionFilter – search, filter, sort
  translations.py       PoCatalog, MoWriter, MessageExtractor (.po → .mo)
  forms.py              ModelForms with validation
  views.py              Thin class-based views
  migrations/           Schema + default categories data migration
  management/commands/  seed_demo, compile_translations
  tests/                Model, policy, service, view, exporter and i18n tests
users/                  Registration, login/logout, onboarding
templates/              Django templates (base layout, pages, partials)
static/                 CSS and JavaScript
locale/ru/LC_MESSAGES/  Russian translation (django.po and compiled django.mo)
locale/ky/LC_MESSAGES/  Kyrgyz translation (django.po and compiled django.mo)
docs/                   OOP report and test results
```

## Main pages

| Page | URL | Access |
|---|---|---|
| Landing page | `/` | Everyone |
| Register / Log in | `/auth/register/`, `/auth/login/` | Everyone |
| Home | `/dashboard/` | Logged-in users |
| Transactions (search/filter/sort, export) | `/transactions/` | Logged-in users |
| Transaction detail / create / edit / delete | `/transactions/<id>/…` | Owner only |
| Accounts, Categories, Budgets | `/accounts/`, `/categories/`, `/budgets/` | Logged-in users (own data) |
| Settings (theme, language, standard currency) | `/settings/` | Logged-in users |
| Profile (account details) | `/profile/` | Logged-in users |
| Admin panel | `/manage/` | Administrators only |
| Django admin | `/admin/` | Administrators only |
