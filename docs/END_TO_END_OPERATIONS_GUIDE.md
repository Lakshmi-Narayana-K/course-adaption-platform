# Course Adaptation Portal — End-to-end guide (for users)

**Who this is for:** CSI coordinators, CSI Head, university staff, content team, Program Ops, and Instructor Ops — **no technical background needed**.

**What this explains:** Who does what, in what order, from the moment a course is offered to a university until it is **live** for students — including optional paths (requests, edits, send-backs) exactly as the portal implements them today.

**Related doc:** [IMPLEMENTATION_AND_VERSIONS.md](./IMPLEMENTATION_AND_VERSIONS.md) (product summary, version history, and technical details for engineers).

---

## Words we use (simple meanings)

| Term | What it means in daily work |
|------|-----------------------------|
| **Course** | A NIAT subject (e.g. DB201) with a standard “base” curriculum version. |
| **Base version** | The master NIAT document for that course (v1, v2, …). Must be **approved** before universities can use the course. |
| **Rollout** | One job line: **this university · this course · this term** (e.g. CDU · DB201 · 2025-T1). |
| **Adaptation** | Tailoring the NIAT course document for that university’s rollout. |
| **Coordinator** | CSI person assigned to shepherd that rollout. |
| **Term / semester** | The academic period when the course will run. |
| **Prod Sequence** | The teaching sequence plan (today kept as an **external sheet link**, not typed inside the portal). |
| **TeachOS** | Where the course is loaded for delivery to learners. |
| **Standing requirements** | University rules that apply across many courses (credits, assessment patterns, etc.). |
| **Deviation** | A recorded exception: “this rollout differs from NIAT base, and here is why.” |

---

## Before any rollout: the course must be ready

These steps happen **once per course** (or when NIAT updates the master document), not on every university rollout.

| Step | Who | What they do | Why it matters |
|------|-----|--------------|----------------|
| **A1** | CSI coordinator | Opens the **course**, uploads a new **base version** (document link or file) and notes. | Universities can only start from an approved NIAT master. |
| **A2** (optional) | CSI coordinator | When uploading, chooses to **ask CSI Head to approve** the base first (instead of applying it immediately). | Head governance on master curriculum changes. |
| **A3** | CSI Head | On **Approvals** (course base review): **Approve** the base **or** **Request changes** with a reason. | Until approved, the course cannot be raised to universities or requested from the catalog. |
| **A4** | CSI coordinator | If Head requested changes: fixes the document and uploads again (repeat A1–A3). | Keeps one clear approved base for all rollouts. |

**Planning support (can happen anytime CSI prepares rollouts):**

| Step | Who | What they do |
|------|-----|--------------|
| **P1** | CSI (internal) | Maintains **term calendars** per university (teaching days, term dates) under **Calendars**. |
| **P2** | CSI | Sets default **lecture / tutorial / practical** expectations on the course; can **override per rollout** when a university term needs a different mix. |
| **P3** | CSI | Reviews **slot feasibility** signals (does the planned teaching load fit the calendar?) — internal planning aid, not a university approval step. |

---

## Two ways a rollout can **start**

Every rollout is **one university + one course + one term**. Only **one** active rollout is allowed for that combination.

### Path 1 — CSI starts the work (CSI-initiated)

| Step | Who | What they do in the portal | What happens next |
|------|-----|---------------------------|-------------------|
| **1** | CSI coordinator | On the **course**, **raises** the course for one or more universities and a **term**. Options include: send straight to university, **start in preparation** first, mark as **tentative**, or **ask CSI Head** before the university sees it. | One rollout per university is created from the latest **approved base version**. |

**Where the rollout lands after step 1:**

- **CSI Head queue first** — status *Awaiting CSI Head approval* (if coordinator asked Head and coordinator is not Head).
- **University inbox first** — status *Awaiting university review* (if Head approves outgoing by default or coordinator skipped Head step).
- **CSI prep first** — status *Preparing for university* (if “start in preparation” was chosen).

### Path 2 — University asks for the course (university-initiated)

| Step | Who | What they do in the portal | What happens next |
|------|-----|---------------------------|-------------------|
| **1** | University admin | On **Courses**, picks a catalog course and **requests adaptation** for their university and term (can add a note, mark tentative). | Rollout is created in status **Adaptation requested**. CSI is notified it is their turn. |
| **2a** | CSI coordinator | Opens the rollout and **accepts adaptation request**. | Moves to **Preparing for university** — same as CSI-started prep. |
| **2b** | CSI coordinator | Or **declines** the request (with a reason). | Status **Adaptation declined** — closed unless university discusses and requests again later. |

University can maintain **standing requirements** on **Courses** anytime (credit norms, assessment rules, etc.) so CSI sees context before adapting.

---

## Main journey: step by step (happy path)

Below is the **standard forward path**. Section [Loops and exceptions](#loops-and-exceptions-what-can-send-work-back) covers send-backs and repeats.

Each row is one **portal step** (button or action). “**Waiting on**” is who must act next.

| # | Status (what the rollout says) | Waiting on | Who acts | What they do (exact action in the portal) | Next status |
|---|-------------------------------|------------|----------|-------------------------------------------|-------------|
| 1 | **Preparing for university** | CSI | CSI coordinator | Adapts the document; may **upload a new rollout version** while here or after university edits. Updates links/coordinator/tentative/LTP overrides as needed. When ready: **Send to university** *or* **Ask CSI Head to approve** first. | *Awaiting university review* OR *Awaiting CSI Head approval* |
| 2 | **Awaiting CSI Head approval** | CSI Head | CSI Head | Reviews the package on **Approvals** or rollout: **Approve & Send to University** *or* **Request changes** (reason required). | *Awaiting university review* OR *Changes requested by CSI Head* |
| 3 | **Changes requested by CSI Head** | CSI | CSI coordinator | Fixes issues; uploads new version if needed; then **Send to university** or **Ask CSI Head to approve** again. | *Awaiting university review* OR back to step 2 |
| 4 | **Awaiting university review** | University | University professional | Opens rollout; reviews document. **Approve** (optional: approval reference, BoS meeting details, minutes link) **or** **Request edits** (one or many bullet points). | *Approved by university* OR *Edits requested by university* |
| 5 | **Edits requested by university** | CSI | CSI coordinator | Works through the list; can **mark each edit done** as they address it; may **upload a new version**; then **Send to university** (or ask Head again). University may **add more edit points** while CSI has not sent a revision back. | *Awaiting university review* (loop step 4) |
| 6 | **Approved by university** | CSI | CSI coordinator | University’s document approval is recorded. CSI: **Hand over to content team** (must pick which content team). | *With content team* |
| 7 | **With content team** | Content team | Content team | Works through content stages (see [Content sub-steps](#content-sub-steps-while-with-content-team)); updates **learning portal link** and **prod sequence link** as work progresses; when sequence is ready: **Submit Prod Sequence to CSI**. | *CSI sequence & slot review* |
| 8 | **CSI sequence & slot review** | CSI | CSI coordinator | Checks sequence link, slots, and portal link. Either **Hand over to Program Ops** *or* **Send back to content team** (reason required). | *With Program Ops* OR back to step 7 |
| 9 | **With Program Ops (TeachOS)** | Program Ops | Program Ops | Loads course in TeachOS; can add TeachOS reference. Either **Mark loaded in TeachOS (Live)** *or* **Return to CSI** (reason required) if something is wrong upstream. | *Live* OR back to step 8 |
| 10 | **Live** | Nobody | — | Rollout is complete for delivery. Instructor Ops may **log delivery feedback** (see below). | End of main line |

**Important business rule:** After step 6, the **university’s formal role in the workflow is finished**. They still may see the rollout as **approved** until it goes **live** (see [What universities see](#what-universities-see-vs-what-csi-sees)).

---

## Content sub-steps (while “With content team”)

While status is **With content team**, the content team updates an internal **stage** so CSI knows what is in progress:

| Stage (label in portal) | Meaning |
|-------------------------|--------|
| **Course creation** | Set automatically when CSI hands over — starting content build. |
| **Loading on learning.ccbp** | Portal / learning environment loading. |
| **Preparing Prod Sequence** | Building the sequence in the external sheet. |
| **Adjusting slots / content** | Set only when CSI **sent back** from sequence review — fixing issues. |

Content team can change stage (except “fixing issues” — only CSI’s send-back sets that). When submitting to CSI, they must provide the **Prod Sequence sheet link** (and may refresh learning portal link and estimated slots).

---

## Loops and exceptions (what can send work back)

| Situation | Who | Action | Result |
|-----------|-----|--------|--------|
| Head unhappy with outgoing package | CSI Head | **Request changes** | CSI revises (step 3 loop). |
| University wants document changes | University | **Request edits** | CSI revises (step 5 loop). |
| University adds more points mid-revision | University | **Add edits** to open request | CSI sees extra bullets before sending back. |
| CSI marks edit addressed | CSI | **Mark edit done** on each point | University sees progress toward next version. |
| Sequence / slots not acceptable | CSI | **Send back to content team** | Content works under *Adjusting slots / content*, then resubmits sequence. |
| TeachOS load blocked | Program Ops | **Return to CSI** | CSI re-checks sequence review step. |
| University request not viable | CSI | **Decline adaptation request** | Closed as *Adaptation declined*. |
| CSI Head bulk same course | CSI Head | Approve or return **many rollouts at once** on Approvals | Same as per-rollout Head actions. |

There is **no** portal step to “un-live” a rollout; going live is forward-only on this path.

---

## Side activities (same rollout, any time they fit)

These do not replace the status steps above; they **support** governance and communication.

| Activity | Who | When / purpose |
|----------|-----|----------------|
| **Comments** on rollout | CSI, university (on their rollouts) | Questions and clarifications; can tag university contacts. |
| **Interaction log** (call / email / meeting) | CSI | Offline conversations recorded on a university rollout. |
| **Record deviation** | CSI (permission) | When this rollout **differs from NIAT base** — category, summary, what differs, BoS reason. |
| **Update resource links** | CSI, content (limited fields) | Approval URL, learning portal, prod sequence URL, TeachOS reference, slot notes. |
| **Assign / change coordinator** | CSI | Keeps ownership clear on the rollout tracker. |
| **Tentative flag** | CSI or university at start | Signals planning uncertainty without a separate status. |

---

## After go-live: delivery feedback

| Step | Who | What they do |
|------|-----|--------------|
| **D1** | Instructor Ops (capability manager) | Opens **Delivery**; sees rollouts for **assigned universities** that are **with Program Ops** or **live** (so delivery issues can be spotted near go-live). |
| **D2** | Instructor Ops | **Log delivery feedback** only after the rollout is **live** — channel (portal message, Zoho ticket, or call/email/meeting), description, optional Zoho link. |
| **D3** | CSI / leadership | Uses rollout history and **transactions** (audit) internally to follow up — universities do not use the global transactions page. |

---

## What universities see vs what CSI sees

Universities should get a **simple, respectful** picture:

| Internal truth (CSI view) | What university often sees instead |
|---------------------------|-------------------------------------|
| Waiting on CSI Head before first send | May appear as **edits requested** (CSI working) |
| After university approved — content, sequence review, Program Ops | Stays **approved by university** until **live** |
| Prod sequence link, internal content stage notes | **Hidden** from university detail |
| Adaptation requested / declined | **Visible** — it is their request |

CSI Head, coordinators, content, Program Ops, and platform admin see **full** status, stages, and links.

---

## Who uses which part of the portal (quick map)

| Area in the menu | Primary users | Purpose |
|------------------|---------------|---------|
| **Dashboard** | CSI Head, platform admin | Pipeline overview, waiting-on counts, heat-style views. |
| **Rollouts** | Everyone (scoped to their universities) | Find work; open a rollout workspace. |
| **Courses** | CSI, university admins | Catalog; raise rollout (CSI); **request adaptation** and **standing requirements** (university). |
| **Approvals** | CSI Head | Base course versions and bulk outgoing rollout approval. |
| **Content** | Content team | Queue of rollouts with content. |
| **Program Ops** | Program Ops | TeachOS handover queue. |
| **Delivery** | Instructor Ops | Live rollouts and feedback. |
| **Transactions** | CSI Head, platform admin | Organisation-wide audit trail. |
| **Contacts** | CSI (internal) | University contact directory. |
| **Calendars** | CSI (internal) | Term calendars for slot planning. |

---

## End-to-end picture (one diagram)

```mermaid
flowchart TD
  subgraph start [How it starts]
    CSI_Raise[CSI raises for university + term]
    Univ_Req[University requests adaptation]
    Univ_Req --> Accept{CSI accepts?}
    Accept -->|Yes| Prep
    Accept -->|No| Declined[Adaptation declined]
    CSI_Raise --> Prep[Preparing for university]
  end

  subgraph head [Optional CSI Head gate]
    Prep --> Head{Q: Ask Head first?}
    Head -->|Yes| AwaitHead[Awaiting CSI Head]
    AwaitHead -->|Approve and send| UnivRev
    AwaitHead -->|Request changes| Prep
    Head -->|No / after Head| Send[Send to university]
    Send --> UnivRev[Awaiting university review]
  end

  subgraph univ [University]
    UnivRev -->|Approve| UnivOK[Approved by university]
    UnivRev -->|Request edits| Edits[Edits requested]
    Edits --> Prep
  end

  subgraph internal [After university approval - CSI internal]
    UnivOK --> Content[With content team]
    Content -->|Submit prod sequence| Seq[CSI sequence and slot review]
    Seq -->|Hand over| PO[With Program Ops]
    Seq -->|Send back| Content
    PO -->|Mark live| Live[Live]
    PO -->|Return to CSI| Seq
  end

  Live --> Feedback[Instructor Ops: delivery feedback]
```

---

## Checklist: “whose turn is it?”

Use the rollout’s **waiting on** field:

| Waiting on | Typical meaning |
|--------------|-----------------|
| **CSI Coordinator** | Prep, revisions, sequence review, or accepting a request |
| **CSI Head** | Outgoing or base version approval |
| **University** | Review / approve / request edits |
| **Content team** | Portal load and prod sequence prep |
| **Program Ops** | TeachOS load |
| **Nobody** | Declined, or **live** |

---

## What is **not** done inside the portal today

Keep expectations clear for non-technical users:

- Editing **prod sequence rows** inside the app (use the linked spreadsheet).
- Automatic sync with **Zoho** or approval systems (paste links manually).
- Changing timetable slots **after live** with version control in the portal.
- Full student-facing TeachOS experience (only handover and reference fields).

---

## Keeping this guide up to date

When the product gains a new step (new status or new role action), add a row to the **main journey** table and update the diagram. Match wording to the **button labels** users see on the rollout page so staff can map this document to the screen without training on internals.

*Aligned with workflow rules in the product as of release **v4.0.0** and the live demo hosting on `main`.*