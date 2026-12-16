# Course Adaptation Platform — Product, Versions & Implementation

This document serves two audiences in one place:

1. **Product & operations** — what the portal is for, why it exists, and what each release delivered (no engineering jargon).
2. **Engineering** — architecture, APIs, deployment, testing, and known limitations.

**Live demo (production):** [course-adaption-platform.vercel.app](https://course-adaption-platform.vercel.app)  
**Git release tags:** `v0.1.0`, `v1.0.0`, `v2.0.0`, `v3.0.0`, `v4.0.0` (plus hosting improvements on `main` after `v4.0.0`)

**Step-by-step user guide (no technical jargon):** [END_TO_END_OPERATIONS_GUIDE.md](./END_TO_END_OPERATIONS_GUIDE.md) — who does what, every workflow step, university vs CSI visibility.

---

# Part I — Business view (what the product is)

## What this portal is

The **Course Adaptation Platform** is a shared workspace where **NIAT (CSI)** and **partner universities** take a standard NIAT course offering and adapt it for a **specific university, course, and academic term**—then move it through internal stages until it is **live in TeachOS** for learners.

Think of each adaptation as a **rollout**: one line of work for “University X · Course Y · Term Z,” with a clear status, owner, and history.

The portal replaces scattered spreadsheets, email threads, and ad‑hoc links with:

- A **single status** everyone can agree on (with appropriate visibility per party).
- **Queues** so each team knows what is waiting on them.
- A **record** of approvals, edits, deviations, and handovers.
- **Leadership visibility** into pipeline health and audit activity (for authorised CSI roles).

## Who uses it

| Party | Role in the business process | What they need from the portal |
|--------|------------------------------|--------------------------------|
| **CSI Head** | Governance and sign-off on what leaves CSI toward the university | Approvals queue, confidence that versions are controlled |
| **CSI coordinators** | Prepare course documents, respond to university edits, manage handover to content | Rollout workspace, version updates, communications |
| **University professionals** | Review adapted curriculum, approve or request changes, sometimes initiate a course request | Rollouts relevant to their university, course catalog, standing norms |
| **Content team** | Portal loading, prod-sequence preparation (today: tracked stages + external links) | Content queue and rollout context |
| **Program Ops** | Load approved material into TeachOS | Program Ops queue and references |
| **Instructor Ops (capability managers)** | Signal how live delivery is going | Delivery queue and feedback capture |
| **Platform admin** | Oversight across universities | Dashboard and internal views |

Demo personas exist for each of these (see [Technical appendix — Demo access](#demo-access)).

## End-to-end business journey (happy path)

The following is the **intended operational story** the product supports today:

1. **Start** — CSI raises a rollout for a university/term, **or** the university **requests adaptation** for a catalog course (v4).
2. **CSI preparation** — CSI prepares the course document for that university (versions can be updated while in preparation or after university asks for edits).
3. **CSI Head** — Outgoing package is submitted for head approval before the university sees it.
4. **University review** — University reviews; approves **or** requests structured edits (CSI revises and resubmits).
5. **Post-university approval (internal)** — After university approval, work continues inside NIAT: content, prod sequence & slot check, Program Ops, then **live**.
6. **Delivery feedback** — Once live (or in late handover stages where configured), Instructor Ops can log delivery feedback tied to the rollout (v4).

At each step the portal answers: **whose turn is it?**, **what changed?**, and **where are the related artefacts** (approval links, learning portal links, prod sequence sheet URL, TeachOS reference)?

## What universities see vs what stays internal

Universities should see an honest picture of **their** obligation (review, approve, request adaptation) without exposing CSI’s internal factory floor.

**Business rules reflected in the product:**

- Universities **do not** see CSI Head’s internal review step as a separate “waiting on CSI Head” state; it is presented in university-friendly language where masking applies.
- After the university **approves the document**, later phases (content build, sequence review, Program Ops, going live) are **not** shown as a long list of internal steps—the rollout appears **approved** from the university lens until it is **live** (unless your process exposes more in a future version).
- Universities have a dedicated view of **adaptation requests** they raised and outcomes (accepted or declined).

CSI and platform admin retain **full** status and audit visibility.

## Standing context (not only one rollout)

From v4 onward, universities can maintain **standing requirements** (norms that apply across adaptations—for example credit or policy constraints). During rollout work, teams can record **deviations** from the NIAT base with a documented **reason** (basis-of-substitution / governance story), so exceptions are visible rather than buried in chat.

## What the product deliberately does **not** do yet

These items are **out of scope** for tagged releases through v4; they may be spreadsheets or external tools today:

| Deferred capability | Business impact |
|---------------------|-----------------|
| **Prod Sequence table inside the portal** (row editor, paste import, versioning in UI) | Prod sequence remains a **link** to an external sheet or doc |
| **Automatic Zoho / approval-system integration** | Approval URLs are **entered manually** on the rollout |
| **Post-live slot changes** tied to a live sequence version | No in-app sequence version control after go-live |
| **Full “eight pillar” product vision** | Portal is a **minimum workable spine** for adaptation workflow and visibility |

---

# Part II — Purpose (why we built it)

## Problem we are solving

Without a system of record, adaptation work suffers from:

- **Opaque status** — “Where is DB201 for CDU?” requires chasing people.
- **Boundary violations** — Universities see internal noise, or CSI loses track of university decisions.
- **Weak audit** — Who approved what, when, and on which version is hard to reconstruct.
- **Handover friction** — Content and Program Ops lack a consistent queue and artefact links.
- **Planning blind spots** — Leadership cannot see pipeline concentration, delays, or slot/calendar risk early.

## Goals of the implementation (through v4)

1. **Minimum end-to-end portal** — CSI → university → content → Program Ops → live, at a level teams can actually run in a pilot/demo.
2. **Role-appropriate visibility** — Each persona sees only what they need; sensitive internal phases are masked for universities.
3. **Operational queues** — Approvals, content, Program Ops, adaptation requests, and delivery each have a clear inbox.
4. **Traceability** — Activity on a rollout and (for leadership) a **transactions** view of important changes.
5. **Planning signals** — Term calendars and **slot feasibility** (v2+) so teams can spot timetable/calendar mismatch before promises are made.
6. **University empowerment** — Request adaptation from the catalog, record standing requirements, see request outcomes (v4).
7. **Governance of exceptions** — Deviation register and delivery feedback loops (v4).
8. **Proof of quality** — Automated tests and browser QA so releases do not regress core journeys.

## How versions fit the strategy

We shipped in **increasing breadth**:

- **v0–v1** — Credible workflow and real CSI/university boundaries.
- **v2** — Academic planning reality (LTP, calendars, slots).
- **v3** — Single pane for leadership and coordinators (dashboard, rollouts tracker, audit).
- **v4** — University-initiated demand and post-approval BoS/delivery slice.
- **Post-v4 on `main`** — Reliable **public demo** hosting (one URL, persistent database), not a separate product version tag.

---

# Part III — Versions we built (detailed)

## Summary table

| Version | Date (tag) | One-line business outcome |
|---------|------------|---------------------------|
| **v0.1.0** | Dec 2025 | First usable portal UX for content stages, university edits, and visibility |
| **v1.0.0** | Dec 2025 | Workflow aligned to real CSI operations; Program Ops handover; university boundary |
| **v2.0.0** | Dec 2025 | Lectures/tutorials/practicals planning, term calendars, slot feasibility |
| **v3.0.0** | Dec 2025 | Leadership dashboard, rollouts tracker, transactions (audit), linked resources |
| **v4.0.0** | Dec 2025 | University adaptation queue, requirements & deviations, delivery feedback, E2E proof |
| **main (post-v4)** | Dec 2025+ | Production deploy on Vercel + Neon for shareable demo |

---

## v0.1.0 — First workable portal experience

**Business intent:** Prove that teams can work a rollout in software—not only in documents and email.

**What users gained:**

- **Content-stage experience** — Content team can see where a rollout sits in the content part of the journey and act from a dedicated workflow mindset.
- **External resource links** — Store and open **beta/prod** (and related) links from the rollout so coordinators are not hunting bookmarks.
- **University multi-point edits** — Universities can request changes in a structured way rather than unstructured document mark-up only.
- **Visibility rules (early)** — Different parties see appropriate slices of status and detail.
- **File dropzone** — Upload supporting files in the rollout context (demo-oriented storage model).

**Who benefited most:** CSI coordinators, university reviewers, content team (first pass).

---

## v1.0.0 — Real CSI workflow and university boundary

**Business intent:** Match how CSI actually runs handoffs and stop leaking internal process to universities.

**What users gained:**

- **Workflow alignment** — Status progression and actions map to CSI operational steps (prepare → head → university → internal phases).
- **CSI Head approvals** — Dedicated **approvals** experience for outgoing packages before university review.
- **Program Ops queue** — Program Ops has an inbox for rollouts ready for TeachOS loading.
- **University boundary** — Masking and scoping so universities see a **professional, limited** view after they have approved—internal execution stays internal.
- **Stronger role model** — Clear separation between CSI admin/member, university admin/member, content, Program Ops, platform admin.

**Who benefited most:** CSI Head, Program Ops, university admins (trust in the portal).

---

## v2.0.0 — Academic planning: LTP, calendars, slots

**Business intent:** Answer “can we actually teach this in that term?” before commitments harden.

**What users gained:**

- **Course LTP defaults** — Standard **lecture / tutorial / practical** expectations per course as NIAT defines them.
- **Per-rollout overrides** — When a university term needs a different mix, override at rollout level without losing the base course definition.
- **University term calendars** — Working-day context per university and term (holidays, structure) for planning.
- **Slot feasibility** — Compare **required** teaching slots (from LTP) against **available** capacity implied by the calendar—surfaced internally so CSI can intervene early.
- **Rollout list/detail signals** — Coordinators see slot-related badges/summaries on the tracker.

**Who benefited most:** CSI planning, leadership reviewing risk, Program Ops indirectly (fewer last-minute surprises).

---

## v3.0.0 — Visibility, audit, and operational spine

**Business intent:** One place to see **all rollouts**, **pipeline health**, and **what changed**—for people who run the network, not only a single rollout.

**What users gained:**

- **Rollouts tracker (internal)** — Filter and scan rollouts across universities; export mindset (CSV-oriented views); slot and link columns in one grid.
- **Resource links on rollouts** — Approval URL, learning portal link, prod sequence URL, TeachOS reference—**single place** per rollout.
- **Dashboard** — Leadership-oriented widgets: pipeline stages, heatmap-style concentration, delivery pipeline snapshot.
- **Transactions (global audit feed)** — CSI Head and platform admin can review significant actions across the system; **not** available to university/content personas (rollout-level activity remains for those with rollout access).
- **Refined university masking** — University-facing status stays stable through internal execution until **live**.

**Who benefited most:** CSI leadership, platform admin, coordinators managing many rollouts.

---

## v4.0.0 — University demand, governance, and delivery loop

**Business intent:** Close the loop from **university-initiated demand** through **exception tracking** to **live delivery feedback**, with automated proof that core journeys work.

### Adaptation request queue

- University admin browses the **course catalog** and **requests adaptation** for a term.
- CSI sees requests in an **adaptation requested** queue; can **accept** (work begins) or **decline** (with a terminal declined state).
- Demo scenario includes a queued request (e.g. CDU · WEB301) to exercise accept flow.

### Standing university requirements

- Capture norms that apply across rollouts for a university (policy/credit constraints).
- Managed from the **Courses** area for university admins with the right access.

### Deviation register

- When a rollout intentionally diverges from the NIAT base, record the deviation and **reason** on the rollout workspace—supports BoS/governance conversations without losing history.

### Delivery feedback

- New **Instructor Ops** persona: view delivery-oriented rollouts and **log feedback** (scoped to assigned universities).
- **Delivery** page in navigation for this queue.

### Permissions and safety

- Fine-grained abilities: request adaptation, manage requirements, record deviations, view/log delivery.
- Backend tests for adaptation flows, visibility rules, and role boundaries.
- **QA pack** — scripted browser checks across personas; **Playwright** end-to-end tests including golden paths and v4-specific flows.

**Who benefited most:** University admins initiating demand, CSI accepting/declining work, governance stakeholders reviewing deviations, Instructor Ops closing the feedback loop.

---

## Post–v4.0.0 on `main` — Shareable production demo

**Business intent:** Stakeholders can open **one public URL**, sign in with demo accounts, and hit a **real database**—not only a developer laptop.

**What changed (operations, not a new feature tag):**

- Hosted at **Vercel** with **Neon Postgres** so data survives redeploys.
- Single website: portal and API on the **same domain** (simpler demos, no browser CORS confusion).
- Build pipeline resets **demo seed data** so every deploy shows a consistent story (appropriate for demo; not for silent production data retention).

Treat this line of work as **infrastructure for v4**, until you tag e.g. `v4.1.0` or `v5.0.0`.

---

## Rollout statuses (business language)

| Status | Meaning | Usually waiting on |
|--------|---------|-------------------|
| Adaptation requested | University asked for a course; CSI has not committed | CSI |
| Adaptation declined | CSI declined the request | — |
| Preparing for university | CSI preparing the adapted package | CSI |
| Awaiting CSI Head approval | Submitted for head sign-off | CSI Head |
| Changes requested by CSI Head | Head sent back for fixes | CSI |
| Awaiting university review | With university for approval/edits | University |
| Edits requested by university | University wants changes | CSI |
| Approved by university | University signed off the document | CSI (internal follow-through) |
| With content team | Content production | Content |
| CSI sequence & slot review | Internal sequence/slot check | CSI |
| With Program Ops (TeachOS) | TeachOS loading | Program Ops |
| Live | Delivered in TeachOS | — |

---

# Part IV — Technical appendix

## Repository and layout

| Area | Path | Stack |
|------|------|--------|
| API & domain logic | `backend/adaptation/` | Django 5, DRF, token auth, clean-architecture-style layers |
| Web app | `frontend/` | Vite, React 18, React Router |
| End-to-end tests | `frontend/e2e/` | Playwright |
| QA scripts | `qa/` | Node + CDP persona/green-path runners |
| Deploy config | Root `vercel.json`, `backend/scripts/vercel_build.sh` | Vercel Django service |

**GitHub:** `Lakshmi-Narayana-K/course-adaption-platform`

## Architecture (production)

```text
Browser → https://course-adaption-platform.vercel.app
              │
              ▼
    Single Vercel service (Django, backend/)
              │
    ┌─────────┼─────────┐
    │         │         │
 /api/v1/*  /assets/*   /*  → React SPA (spa_dist/)
    │
    └── Neon Postgres (DATABASE_URL)
```

- **Build:** `vercel_build.sh` builds frontend, copies `dist` → `backend/spa_dist/`, runs `migrate` + `seed_demo_data --reset`.
- **Routing:** `backend/config/urls.py` — API, admin, static assets, SPA fallback.
- **Why `spa_dist`:** Vercel does not reliably bundle `public/` inside the Python function; Django serves the built SPA from `spa_dist`.

Local dev: API **:8000**, Vite **:5173** with proxy to `/api/v1`.

## Rollout status machine (implementation)

Canonical enum: `backend/adaptation/constants/enums.py` (`RolloutStatus`).  
Transitions: `backend/adaptation/constants/workflows.py`, enforced in interactors.

University masking helpers (e.g. `STATUS_AS_SEEN_BY_UNIVERSITY`) live alongside enums.

## Roles, permissions, and routes

**Roles:** `csi_admin`, `csi_member`, `university_admin`, `university_member`, `platform_admin`, `content_team`, `program_ops`, `instructor_ops`.

**Permissions (v4 additions included):** `request_adaptation`, `manage_university_requirements`, `record_deviations`, `view_delivery`, `log_delivery_feedback`, plus existing dashboard/internal/queue permissions — see `backend/adaptation/constants/permissions.py`.

| Path | Page | Permission gate |
|------|------|-----------------|
| `/login` | Login + demo panel | Public when demo enabled |
| `/dashboard` | Dashboard | `view_dashboard` |
| `/rollouts`, `/rollouts/:id` | List & workspace | Authenticated (scoped queries) |
| `/courses`, `/courses/:id` | Catalog & detail | Authenticated |
| `/approvals` | CSI Head queue | `approve_outgoing` |
| `/content` | Content queue | `prepare_content` |
| `/program-ops` | Program Ops queue | `load_teachos` |
| `/delivery` | Delivery feedback | `view_delivery` |
| `/transactions` | Global audit | `view_dashboard` |
| `/contacts` | Contacts | `view_internal` |
| `/calendars` | Term calendars | `view_internal` |

### Demo access

| Role | Example demo user |
|------|-------------------|
| CSI Head | `demo_csi_head` |
| CSI Member | `demo_csi`, `demo_csi2` |
| University Admin | `demo_univ_*` |
| University Member | `demo_univ_aur_faculty` |
| Content | `demo_content`, `demo_content2` |
| Program Ops | `demo_program_ops` |
| Instructor Ops | `demo_instructor_ops` |
| Platform Admin | `demo_platform_admin` |

**Password:** `demo1234`  
**Demo user list API:** `GET /api/v1/auth/demo-users/` when `DEMO_LOGIN_ENABLED=true`.

## v4 implementation map (engineering)

| Concern | Location |
|---------|----------|
| Models | `UniversityRequirement`, `RolloutDeviation`, `DeliveryFeedback` — migration `0015_v4_bos_delivery_adaptation` |
| Interactors | `interactors/bos_delivery.py`, `request_adaptation` flow |
| API views | `views/bos_delivery/` |
| Frontend | `CoursesPage`, `RolloutsPage` (adaptation tabs), `RolloutDetailPage` (deviations), `DeliveryPage` |
| Tests | `test_v4_adaptation.py`, `test_v3_visibility.py`, broader pytest suite (90+ tests) |

**Representative API additions:**

- `POST /api/v1/rollouts/request-adaptation/`
- University requirements CRUD under university routes
- Rollout deviations sub-resource
- Delivery feedback list/create (scoped)

Browser API base: **`/api/v1`** same-origin in production; do not set `VITE_API_BASE` on single-host Vercel unless using split deployment.

## Testing

| Suite | Command |
|--------|---------|
| Backend | `cd backend && pytest` |
| Frontend unit | `cd frontend && npm test` |
| Typecheck | `cd frontend && npm run typecheck` |
| Playwright | `PLAYWRIGHT_BASE_URL=http://127.0.0.1:5174 npm run test:e2e` (API on :8000; `global-setup` seeds DB) |
| QA scripts | `APP_URL=... API_URL=... node qa/run-all.js` |

## Local development

```bash
# Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e .
python manage.py migrate
python manage.py seed_demo_data --reset
python manage.py runserver 0.0.0.0:8000

# Frontend
cd frontend
npm ci
npm run dev
```

## Production deployment (Vercel + Neon)

1. One Vercel project, service **`app`** → `backend` (root `vercel.json`).
2. Connect **Neon** → injects `DATABASE_URL`.
3. Recommended env:

| Variable | Purpose |
|----------|---------|
| `DATABASE_URL` | From Neon (SSL params supported in settings) |
| `DEMO_LOGIN_ENABLED` | `true` for demo panel |
| `DJANGO_DEBUG` | `false` |
| `DJANGO_SECRET_KEY` | Strong secret |
| `FIELD_ENCRYPTION_KEY` | If using encrypted fields |

4. Deploy via push to `main` or redeploy; build runs migrate + demo seed.

**Avoid** split frontend/backend Vercel services for this repo unless you redesign API base URL and CORS.

## API conventions

- Prefix: `/api/v1/`
- Auth header: `Authorization: Token <key>` from `POST /api/v1/auth/login/`
- Feature flag: `COURSE_ADAPTATION_ENABLED` (default on)

## Known limitations (engineering)

| Item | Detail |
|------|--------|
| Prod Sequence UI | URL field only; no in-app row/version editor |
| Vercel seed | `seed_demo_data --reset` on each build — demo-only pattern |
| Media | Local `MEDIA_ROOT`; no S3 in v4 |
| `current_version` null | `adaptation_requested` rollouts may have no version; UI shows em dash |

## Maintaining this document

On the next release tag (e.g. `v5.0.0`):

1. Add a **Part III** section with business outcomes and user gains.
2. Extend **Part IV** for new models, routes, env vars, and migrations.
3. Update the summary table and deferred-scope table if the product boundary moves.

---

*Baseline for product versioning and engineering onboarding. Align new git tags with Part III; keep Part I–II stable unless the business problem or strategy changes.*