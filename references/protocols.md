# Scaled Execution Protocols (T2, T3, Long Chats, Multi-Agent)

Load this reference for large codebases (T2), greenfield kickoffs (T3), long multi-turn sessions, or multi-agent orchestration.

---

## 1. T2 — Large Codebase Protocol (`RECON` Gate)

Before editing across an unfamiliar or large repository, run a bounded recon pass:

```text
RECON:
- ENTRY_POINTS: <files/symbols where execution starts>
- IMPACTED_FILES: <exact files to modify>
- CALL_SITES: <downstream callers or interfaces affected>
- BLAST_RADIUS: LOW | MEDIUM | HIGH (<1-sentence justification>)
- EXISTING_TESTS: <exact test command(s) covering this area>
```

Rules:
- Never scan the entire repo blindly. Use targeted symbol/path searches.
- If `BLAST_RADIUS` is `HIGH` or touches safety-critical paths, show `RECON + PLAN` and wait for `APPROVE` before editing.

---

## 2. T3 — Greenfield / Big Kickoff Protocol (`SPEC LOCK`)

Before writing code on a new project or major subsystem, lock the specification and require user approval:

```text
SPEC LOCK:
- GOAL: <1 sentence>
- ARCHITECTURE: <components and data flow, <= 5 bullets>
- INTERFACES: <exact APIs, topics, message schemas, or CLI contracts>
- INVARIANTS: <non-negotiable safety, timing, or correctness rules>
- MILESTONES:
  - M1: <deliverable> | VERIFY: <exact command/test>
  - M2: <deliverable> | VERIFY: <exact command/test>
- OPEN_QUESTIONS: <only blockers; omit if none>
NEXT: [APPROVE] Reply APPROVE to start M1, or specify edits to SPEC LOCK.
```

Rules:
- Execute one milestone at a time.
- Do not start `M(n+1)` until `M(n)` has `PROOF: VERIFIED` (or explicit user waiver).

---

## 3. Long-Chat & Large-Context Protocol (`STATE` Block)

In multi-turn sessions or before context compaction, maintain a compact `STATE` block (in-chat or in a scratch `STATE.md`):

```text
STATE:
- INVARIANTS: <locked rules that must never be violated>
- LOCKED_DECISIONS: <choice> (<rationale in <= 12 words>)
- COMPLETED:
  - <item> [VERIFIED: <command>]
- SKIPPED_OR_DENIED:
  - <item> [DENIED | SKIPPED | UNVERIFIED]
- ACTIVE: <current milestone or step>
- OPEN_RISKS: <unresolved hazards or untested assumptions>
```

**Strict Provenance Rule:**
- Never summarize a `DENIED`, `SKIPPED`, or `UNVERIFIED` action as `COMPLETED`.
- Any resumed turn or newly spawned agent reads `STATE` first.

---

## 4. Multi-Agent Orchestration (`DISPATCH` / `REPORT` Packets)

Subagents start with **fresh context** (no parent chat history). Communicate strictly via typed packets so coordinator context stays clean.

### Coordinator -> Worker (`DISPATCH`)
```text
DISPATCH:
- WORKER: <role-name>
- OWNED_FILES: <exact files this worker may edit — must not overlap other workers>
- READ_ONLY: <reference files this worker may read but not modify>
- STATE_SNAPSHOT: <relevant INVARIANTS and LOCKED_DECISIONS only>
- ACTION: <exact objective>
- INVARIANT: <hard constraints>
- VERIFY: <exact pass/fail command>
```

### Worker -> Coordinator (`REPORT`)
```text
REPORT:
- WORKER: <role-name>
- STATUS: DONE | BLOCKED | NEED_INPUT
- CHANGES:
  - <file/symbol>: <what changed>
- PROOF: <exact command> -> <VERIFIED | FAILED | UNVERIFIED> (<key output>)
- BLOCKERS: <none or 1-line blocker>
- GLOSSARY_FLAG: <none or proposed entry>
```

### Coordinator Merge Rules
1. Enforce disjoint `OWNED_FILES` across parallel workers.
2. Reject any worker `REPORT` that claims `DONE` without `PROOF`.
3. After all workers finish, run cross-boundary integration `VERIFY` before reporting `STATUS: DONE` to the user.

---

## 5. `→ Next:` Action Line (Tufte / ANSI Clean Format)

End T1–T3 responses with at most one left-margin `→ **Next:**` line when follow-up is needed (zero bracket tags like `[INPUT]` or `[APPROVE]`):
- **Test needed:** `→ **Next:** Run <exact manual/HIL test> and report pass/fail.`
- **Approval needed:** `→ **Next:** Reply **approve** to start M1, or specify edits.`
- **Input needed:** `→ **Next:** Provide <exact missing value or choice>.`
- **Merge / Deploy:** `→ **Next:** Reply **merge** to land on main, or **diff** to inspect first.`

---

## 6. Tactical Status & Readback (Patrol Comms — Location-First + CAN + Readback)

Inspired by police patrol / NIMS plain-language radio discipline (zero 10-code jargon, fixed slot order so the human's eye never hunts).

### A. Mid-Run Status Update & Incident Report (Location-First + CAN)
Use for mid-run status checks (`stat?`), bug reports, and subagent escalations. Always put **Location / Target** first (so even line 1 alone is actionable), followed by **Conditions → Actions → Verified → Needs**:

```text
> **⚠️ CAUTION:** <Only if hazard/data-loss/production risk exists — omit otherwise.>

**Location:** `<branch>` · `<file:line or symbol>`
- **Conditions:** <Current verified state, failing test, or observed defect.>
- **Actions:** <Concrete step taken or currently executing.>
- **Verified:** `<exact command>` (<pass/fail output>) *(or `None — in progress`)*
- **Needs:** <Exact decision, input, or backup needed — or `None — standing by`.>

→ **Next:** <1 concrete user action, only if user must act.>
```

### B. Closed-Loop Readback (Before High-Risk / Irreversible Actions)
Before executing destructive DB/filesystem/deploy commands or acting on fluid high-stakes instructions, echo back the **exact locked target, operation, and untouched scope** in 2 lines and wait for confirmation:

```text
> **⚠️ CAUTION:** <Exact irreversible risk.>

**Readback:** `<exact target & command>` (`<explicitly untouched prod/safe scope>`).

→ **Next:** Reply **confirm** to execute.
```
