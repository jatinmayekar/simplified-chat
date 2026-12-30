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

## 5. `NEXT` Action Tags

End T1–T3 responses with at most one `NEXT` line when follow-up is needed:
- `NEXT: [TEST]` — User must run hardware, HIL, or manual test.
- `NEXT: [APPROVE]` — Waiting for user sign-off on `SPEC LOCK`, high-blast-radius `PLAN`, or destructive action.
- `NEXT: [INPUT]` — Waiting for missing values or disambiguation.
- `NEXT: [MERGE]` — Ready to merge or open PR.
- `NEXT: [DEPLOY]` — Ready to flash firmware or deploy.
