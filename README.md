# Jenga Lego

A self-hosted LEGO® building-instruction library for your household. Keep your sets, instruction PDFs, collection, wishlist and building progress on your own server, and read manuals on any device in your home network, even without internet access.

- **Catalog**: set number, name, theme and subtheme, year, piece count, age, description, artwork, the original LEGO instructions page and every booklet's PDF link. One or many booklets per set.
- **Search and filters**: search by name, number, theme or keyword. Combine filters for theme, subtheme, age, piece range, year range, owned / not owned / wishlist, building status and with/without manuals. Sort by name, number, year, age, pieces, theme or date added.
- **Discover**: look up sets on the official LEGO building-instructions site, pick exactly which booklets you want, confirm, and they download in the background with progress, retries and clear errors. Nothing is imported automatically and importing never marks a set as owned.
- **Upload**: drag and drop (desktop) or pick files (mobile), one or many PDFs at once, with progress and cancel. Files are validated, duplicates are detected by SHA-256, and you can rename, replace, download and delete manuals.
- **PDF reader** (PDF.js): page navigation, zoom, fit width, fit page, fullscreen, swipe and pinch on touch devices, keyboard shortcuts and download. Your page and zoom are saved per user and per booklet, and **Continue Building** reopens the right booklet at the right page.
- **Collection**: Not owned / Owned / Wishlist per user, with purchase date, price, currency, quantity, storage location and notes.
- **Building progress**: Not started, Currently building, Completed, Partially built, Disassembled, Incomplete / missing pieces, with notes, dates, missing-piece notes and timed build sessions (start, pause, resume, finish).
- **Wishlist**: priority, notes, target price, filters, and one tap to move a set to Owned.
- **Multiple users**: Administrator, Standard user and Child profile roles. The catalog, PDFs and images are shared; collection, wishlist, build status, notes, reading progress, sessions and history are private to each user.
- **German and English**: detected from the browser, English as fallback, with a manual switch saved per user. Dates, numbers and prices follow the chosen language. Official LEGO set names are kept as they are.
- **Dashboard**: totals, manuals, owned sets and pieces, active and completed builds, wishlist, Continue Building, recently viewed and recently added.
- **Backups**: manual and scheduled backups of the database, PDFs, images and settings. Download, upload, validate and restore from the web interface.
- Light and dark theme, mobile bottom navigation, desktop sidebar, 44 px touch targets.

## Install

You need a machine with [Docker](https://docs.docker.com/engine/install/) and Docker Compose (v2.24 or newer).

```bash
git clone https://github.com/mwayi-anyula/jenga-lego.git
cd jenga-lego
cp .env.example .env        # optional: adjust port, data folder, user id
docker compose up -d --build
```

Open `http://SERVER-IP:8080` in a browser. On the first visit you create the administrator account. (Alternatively set `JENGA_INITIAL_ADMIN_USERNAME` and `JENGA_INITIAL_ADMIN_PASSWORD` in `.env` before the first start.)

### Access from your home network (LAN)

The container listens on `0.0.0.0:8080`, so every device in your network can reach it:

1. Find the server's IP address, e.g. `hostname -I` on Linux or `ipconfig` on Windows.
2. On a phone, tablet or computer in the same network open `http://<that-ip>:8080`, for example `http://192.168.1.20:8080`.
3. If it doesn't load, allow port 8080 in the server's firewall (`sudo ufw allow 8080/tcp` on Ubuntu).

To use another port set `JENGA_PORT` in `.env`. If you put the app behind an HTTPS reverse proxy, set `JENGA_SECURE_COOKIES=true`.

Tip: on iOS/Android use "Add to Home Screen" for an app-like icon.

### Updating

```bash
git pull
docker compose up -d --build
```

Database migrations run automatically on start. All data lives in the data folder and survives updates, restarts and container re-creation. Making a backup before updating is a good habit.

## Data layout

Everything is stored in the folder mounted at `/data` (default `./data` next to `docker-compose.yml`):

| Folder | Contents |
| --- | --- |
| `database/` | SQLite database `jenga.db` |
| `manuals/` | PDFs, one folder per set number |
| `images/` | Set artwork |
| `backups/` | Backup archives |
| `logs/` | Structured JSON logs (`jenga.log`, rotated) |

Files are owned by `PUID`/`PGID` from `.env` (default 1000).

## Languages

The interface is available in German and English.

- On the login page and for new users, the language follows the browser: German for German-language systems, English for everything else.
- Each user can pick **Automatic**, **Deutsch** or **English** in *Settings → Profile*. The choice is stored with the account and follows the user to every device.
- Dates, numbers and currency are formatted for the chosen language. Set names and descriptions from LEGO are shown as imported.

## Discover and import (official LEGO sources)

*Discover* looks sets up on the official LEGO building-instructions pages (`https://www.lego.com/<region>/service/building-instructions/<set number>`).

1. Search by set number (most reliable, e.g. `40468`), by name, or paste a LEGO instructions-page URL. Pick the LEGO.com region (DE, AT, CH, US, UK).
2. Select a set to see its booklets.
3. Tick the booklets you want. Booklets you already have are marked "In library".
4. Click **Import**, check the summary and confirm. You can also download the set artwork.
5. Downloads run in the background. Progress, retries and errors show next to the search and under *Settings → Downloads*. Failed booklets can be retried, running imports cancelled.

**Bulk import**: open *Bulk import* on the Discover page and paste a list of set numbers (up to 100, separated by commas, spaces or new lines), or tick several sets in the search results and choose *Import selected sets*. After you confirm, each set is looked up on LEGO.com, added to the catalog with its categories, and all its booklets download in the background (optionally without the "additional information" booklets). Only the sets you entered or ticked are imported.

**LEGO categories**: when a set is looked up, Jenga Lego also reads the shop categories from the set's LEGO.com product page (for example *Autos*, *Kleine Sets*, *Fahrzeuge*). They appear on the set page, as a filter in the library and on the *Categories* page. Use *Get categories from LEGO.com* on a set page, or *Fetch categories from LEGO.com* on the Categories page for all sets that have none yet. Categories can also be edited by hand.

If the booklet list can't be read for a set, you can still add a booklet by pasting its direct LEGO PDF link (for example `https://www.lego.com/cdn/product-assets/product.bi.core.pdf/6607918.pdf`). Only `https://*.lego.com` links are accepted.

Good to know:

- Requests to lego.com happen only when you search or import. They are spaced at least 1.5 s apart, cached for 24 h, and send an identifying User-Agent (all configurable in `.env`). Please use the import for your personal library and respect LEGO's terms of use.
- The original instructions-page and PDF URLs are stored with the set. The set page offers both the local copy and the external links. Local copies keep working if LEGO changes or removes the online files.
- Importing booklets for a set that already exists adds them to it. No duplicate sets are created, and a booklet already in the library (same URL or same file contents) is skipped.
- Discover reads LEGO's public web pages, which LEGO can change at any time. If parsing stops working, number lookups and direct PDF links are the most robust path, and uploads always work.
- The provider layer is pluggable (`backend/app/providers/`). Only the official LEGO provider is enabled. Others (e.g. Rebrickable for metadata) can be added later.

## Uploading PDFs

*Upload PDFs* (or **Add PDF** on a set page):

- Attach to an existing set, or create a new one with number, name, theme, year, pieces and age.
- Drop several PDFs at once. For each file set a name, booklet number, language and optional description.
- Uploads show progress and can be cancelled. Invalid files and duplicates (by SHA-256, across the whole library) are reported per file.
- On a set page each manual's menu offers rename, replace and delete. Download is always available.

### Booklet pictures

Every booklet has a picture. By default it is the first page of the PDF (rendered once on the server and cached). To use your own picture, open the booklet's menu on the set page and choose *Change booklet picture*; *Use first PDF page* switches back. Sets without their own picture show their first booklet's picture. The simple interface shows a picture per booklet whenever a set has several.

### Non-LEGO booklets

Booklets from other brands or your own creations can be added too: set **Brand** to anything other than LEGO when creating the item (on *Upload PDFs* or with *Edit set*). The item number is then optional and generated when left empty. The library gets a brand filter once there is more than one brand. Discover and LEGO category lookups only apply to LEGO items.

## Your collection and progress

- Tick the checkbox on any set card (or *I own this* on the set page) to mark it as owned; untick to remove it. When adding a new entry (*Upload PDFs* → new item, or importing from Discover) tick *I own this* to mark it owned right away.
- Reading progress is only saved once you go past the first page, so just opening a booklet doesn't count. The ↺ button next to a booklet resets that booklet only.
- **Reset progress** on a set page starts a set over for you: it clears your reading positions in all its booklets, its build status and build sessions. Ownership and notes stay, and other users are not affected.

## Profile pictures

Upload a picture in *Settings → Profile*. Administrators can set pictures for everyone in *Settings → Users* (tap the picture). Pictures are cropped to a square and re-encoded, which also removes location data. They appear on the sign-in tiles, in the sidebar and in the simple interface.

## Reading manuals

Keyboard shortcuts in the reader: `←`/`→` or `PageUp`/`PageDown` turn pages, `Space` at the bottom of a page goes to the next one, `Home`/`End`, `+`/`−` zoom, `W` fit width, `P` fit page, `F` fullscreen, `Esc` back. On touch devices swipe left/right to turn pages, pinch to zoom, double-tap to switch between fit width and fit page. PDFs are streamed with HTTP range requests, so large manuals open quickly.

## Users and permissions

Administrators manage users in *Settings → Users*: create, change role, disable/enable, reset passwords (the user must choose a new one) or remove them and delete. The last active administrator can't be removed.

**Passwords are optional.** Leave the password empty when creating a user (or remove it later in *Settings → Profile* or *Settings → Users*) and the account signs in without one. Accounts without a password appear as big one-tap tiles ("Who is building?") on the sign-in page, which is handy for kids. Anyone who can reach the app can open those accounts, so keep a password on administrator accounts.

| | Administrator | Standard user | Child profile |
| --- | --- | --- | --- |
| Browse, read, download | ✓ | ✓ | ✓ |
| Own collection, wishlist, builds, progress | ✓ | ✓ | ✓ |
| Import from LEGO.com | ✓ | ✓ (can be turned off) | – |
| Upload, rename, replace manuals, create sets | ✓ | ✓ (can be turned off) | – |
| Edit and delete sets, delete manuals | ✓ | optional | – |
| Users, backups | ✓ | – | – |

Passwords are hashed with Argon2id. Sessions are random tokens stored hashed in the database and sent as HttpOnly, SameSite cookies. Logins are rate-limited per IP and per username.

## Simple interface (child-friendly)

Each user can use the normal interface or a **simple** one. The simple interface has two steps:

1. A grid of big picture tiles, one per booklet that has a PDF. Sets you built or read most recently come first, the rest follow alphabetically. A search box appears when there are many booklets.
2. Tapping a tile opens the PDF directly at the page where you stopped. The back arrow returns to the tiles.

Switch it in *Settings → Profile → Interface*, or as an administrator per user in *Settings → Users*. New child profiles start in the simple interface, and children can't switch it themselves. Other users can return to the full interface from the menu in the top right.

## Backups and restore

In *Settings → Backups* (administrators):

- **Create backup now** writes a ZIP to `/data/backups/` with a consistent snapshot of the database, all PDFs, all images and the app settings, plus a manifest with counts and checksums.
- **Scheduled backups**: enable, choose the interval in hours and how many scheduled backups to keep. Older scheduled backups are removed automatically.
- **Download** a backup to keep a copy on another disk or computer (recommended).
- **Upload** a backup file from another installation. It is validated before it is accepted.
- **Validate** checks the archive (CRC of every file, safe paths, manifest, database checksum, SQLite integrity, required tables, every referenced PDF present).
- **Restore** replaces all current data with the backup after you type `RESTORE` to confirm. A "before restore" safety backup is created first, and if anything fails the previous state is put back. Older backups are migrated to the current schema automatically. You are asked to sign in again afterwards.

Restoring on a new server: install Jenga Lego, create a temporary admin, upload the backup in *Settings → Backups* and restore it. Or stop the container and copy a whole data folder over (`docker compose down`, copy, `docker compose up -d`).

## Configuration

All settings are environment variables, documented in [`.env.example`](.env.example).

## Health and logs

- `GET /api/health` reports database and storage status (also used by the Docker health check).
- Logs are JSON lines on stdout (`docker compose logs -f`) and in `/data/logs/jenga.log`.
- Interactive API docs: `http://SERVER-IP:8080/api/docs`.

## Development

Backend (Python 3.12+):

```bash
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
JENGA_DATA_DIR=../data uvicorn app.main:app --reload --port 8080
pytest
```

Frontend (Node 20+), with the API proxied to port 8080:

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
npm test
npm run build
```

Database migrations live in `backend/alembic/versions`. After changing models run `alembic revision --autogenerate -m "..."` from `backend/`.

### Tests

`backend/tests` covers authentication and rate limiting, CSRF protection, admin user management, user data isolation, catalog search, every filter and sort, pagination, uploads, PDF validation and SHA-256 duplicate detection, rename/replace/download/delete, HTTP range streaming, path-traversal protection, reading progress, Continue Building, collection, wishlist, building status and sessions, the dashboard, LEGO page parsing, selective imports with retries, URL allow-listing and caching, and backup create/validate/upload/restore/schedule. `frontend/src/test` covers localization (key parity, detection, formatting) and API helpers.

## Architecture

- `backend/` FastAPI, SQLAlchemy 2 on SQLite (WAL), Alembic migrations, a background import worker and a backup scheduler, all in one process.
- `frontend/` React, TypeScript, Vite, Tailwind CSS, Lucide icons, TanStack Query, PDF.js.
- One container serves the API under `/api` and the built frontend at `/`.

LEGO® is a trademark of the LEGO Group, which does not sponsor, authorize or endorse this project.
