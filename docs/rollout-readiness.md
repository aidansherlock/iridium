# Rollout readiness

Written 3 December 2026 after the security, first-visit and polish audit of that day. It records what was checked on
that date and what still stands between this build and each release. Every "verified" line names how it was verified.
Nothing here is a promise about a later build: run the checks again before each release.

Iridium is an informational market-analytics tool. It places no orders and holds no funds.

## How this was checked

- A scratch server on `127.0.0.1:18765` with a fresh temporary data folder, `IRIDIUM_DEMO=1`, `ODDS_API_KEY=""` and
  `LICENSE_MODE=commercial`. The owner's server on port 8765 and `data/iridium.sqlite` were never touched.
- Headless Edge at 1440, 390 and 320 pixels wide, with motion on and with reduced motion.
- The test suite, `node --check` on every script, and Pyright on the whole package.
- Two read-only code reviews: one of the server and its routes, one of the pages and scripts.

All browser checks ran on demo data. Nothing in this document was checked against a live odds feed.

## Beta release gate (invite only, each tester runs it on their own computer)

### Verified ready on 3 December 2026

| Area | What was verified | How |
|---|---|---|
| Local only | The server answers only loopback Host and Origin values. No CORS headers. | `test_security.py` |
| Changes need the session token | Every POST, PATCH, PUT and DELETE under `/api/` is refused without it, before the body is read. | `test_security.py` |
| Cross-site requests | A page on another site can no longer make the app act through a GET. | `test_security_audit.py` |
| No detail in errors | A failure inside a route answers with one plain sentence. Paths, SQL and exception names stay in the log. | `test_security_audit.py` |
| Amounts | A stake, a price or a settled profit that is not a finite number is refused and nothing is stored. | `test_security_pass.py`, `test_security_audit.py` |
| Files | Static files cannot be read outside the static folder. Unknown pages answer with a Page Not Found page. | `test_security.py`, `test_security_audit.py` |
| Headers | Content-Security-Policy with no inline script, nosniff, frame denial, no-referrer and a permissions policy on every answer, the standard library's own refusals included. | `test_security.py`, `test_security_audit.py` |
| Images | A commercial build may load images from the app itself only. | `test_security_audit.py` |
| The key | The Odds API key is in no answer, log line or page. It can be saved and cleared from Settings. | `test_newuser_apikey.py`, `test_security.py` |
| Licence mode | In commercial mode every outbound request passes the source registry, and a redirect to an unregistered host is refused. | `test_licence.py`, `test_licensed_sources.py`, `test_security_audit.py` |
| Scripts | 44 scripts pass `node --check`. Every import resolves and every button has a handler. | review of 3 December |
| Types | Pyright: 0 errors outside the tests. | `pyright iridium/` |
| First visit | A new desk loads with no console errors. The welcome dialog holds focus, closes on Escape, and a demo scan fills the board. A row opens its price receipt. Back and Forward walk the pages. | scratch server walk |
| Keyboard | Tab reaches every control on the landing page and the desk, and each shows a focus ring. | scratch server walk |
| Phones | No sideways scroll at 390 or 320 pixels. Controls are 44 pixels or larger to press on touch screens. | scratch server walk |
| Contrast | Body text, labels, dimmed league chips and calendar days measure 4.5:1 or better on the pages walked. | scratch server walk |
| Demo labels | Demo data is marked DEMO in the top bar and Research Only on every row. The landing page's sample is marked synthetic. | pages read |
| No checkout | No page takes a card. Every plan button leads to the beta invite. Sign In says plainly that it is not configured. | `test_landing_page.py`, pages read |
| Wording | No promise of profit and none of the banned phrases in any page or script. | `test_landing_page.py`, `test_maker_ui.py`, review of 3 December (all static files read) |
| Packaging and privacy of tests | Every dashboard file ships, and no test can touch the owner's data or key. | `test_packaging.py`, `test_tests_stay_private.py` |

### Remaining before the beta goes out

- [ ] **Live feed check.** Run one scan with a real key on the owner's machine and read the board, a receipt and the
      credits count. Every check so far used demo data.
- [x] **Real export check.** On 15 December 2026 the importer read the owner's real Kalshi and Polymarket US exports. The
      Kalshi total is within $15 of the cash record; the rest of that gap is not explained. The settlement warnings are
      general wording.
- [ ] **Privacy, Terms, Risk and Security pages.** They are marked "Draft for review". Counsel has not read them.
- [ ] **Front door.** `/` opens the desk. Decide whether a tester should land on `/landing` first.
- [ ] **Push and tag.** `master` exists on this computer only.
- [ ] **Ledger hash.** `python -m iridium ledger-hash` works but nothing runs it daily and it is published nowhere.
- [ ] **Opening mark.** The handoff from the opening mark to the desk measured about 65 ms in headless Edge. Look at
      it once on a real screen.
- [ ] **Tester instructions.** Confirm `docs/BETA_TESTERS.md` and `docs/BETA_RELEASE.md` match this build.

### Known and accepted for the beta

- Sign In is a placeholder. There is no account provider and no password is accepted.
- The From and To date pickers on Performance are the browser's own.
- On a desktop pointer, the sort buttons in the board's header and the row toggles are 18 to 20 pixels tall. They are
  well spaced, and they are 44 pixels on touch screens.
- A token holder (the person at the computer) can still start many backups or key checks in a row. Nobody else can.
- `IRIDIUM_ALLOW_REMOTE=1` turns the loopback checks off by design. It is not for testers.
- Link previews: the landing page carries OpenGraph tags, but `og:url` and an absolute `og:image` need a public
  address, which this build does not have.

## Official public release gate

None of these is met today. Each needs Aidan's decision or sign-off, and most need an outside party.

- [ ] **Hosting, HTTPS and DNS.** The app is a single-user server bound to this machine. A public service needs a
      host, a certificate, a domain, HSTS, `Secure` cookies, and a reverse proxy with request limits. See
      `docs/security/deployment-checklist.md`.
- [ ] **Authentication provider.** No sign-in exists. Choose a provider, then add sessions with `Secure`, `HttpOnly`
      and `SameSite` cookies, logout, and account recovery. The session token in the page is a local-desk measure and
      is not a login.
- [ ] **Per-user data isolation.** One SQLite file holds one person's records. A public service needs every table
      scoped to a user, authorization on every route, and a test that one account cannot read another's rows.
- [ ] **Rate limits and abuse controls.** Per-account limits on scans, key checks, imports and backups.
- [ ] **Commercial data licensing.** Written terms for redistributing odds data to paying users (The Odds API and any
      source behind it), and for each stats source in `docs/DATA_LICENSES.md`. Team marks stay monograms unless a
      licence is signed.
- [ ] **Payments.** No checkout exists. A processor must underwrite the product category before any plan is sold, and
      prices on the landing page are marked planned until then.
- [ ] **Counsel review.** Privacy, Terms, Risk and Security pages, the analytics-only position in each state served,
      age and responsible-use wording, and marketing claims. See `docs/legal/launch-review-checklist.md`.
- [ ] **Incident response and monitoring.** `docs/security/incident-response.md` is a draft. Crash reporting is not
      installed, by decision, because it would send testers' data off their machines. A public service needs a
      monitored alternative that Aidan approves.
- [ ] **Independent security test.** The audit of 3 December was a code review and a local walk, not a penetration
      test of a hosted service.
- [ ] **Published record.** Decide where the daily ledger hash is published, and run it on a schedule.
- [ ] **Public pages.** `robots.txt`, a sitemap, `og:url`, an absolute `og:image` and a canonical link, once the
      address is known.
- [ ] **Model honesty.** Report closing-line value by score decile against the Pinnacle close, with sample size and
      dates, before any public claim about results. A short record proves little.
