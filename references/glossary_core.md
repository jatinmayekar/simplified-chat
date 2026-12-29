# Core Controlled Glossary (Universal)

Apply on all T1–T3 tasks. Use one approved term per concept. Never rotate synonyms.

## Universal Disambiguation Pairs

| Avoid / Ambiguous | Approved Term(s) | Locked Meaning |
| :--- | :--- | :--- |
| check | `inspect` | Visual or manual examination. |
| check | `measure` | Quantitative reading with a numeric value and unit. |
| check | `verify` | Automated pass/fail check (test, linter, compiler, proof). |
| update | `patch` | Apply a targeted edit to an existing file or config. |
| update | `upgrade` | Change a package, OS, or tool version. |
| reset | `clear state` | Wipe in-memory state or flags without restarting. |
| reset | `restore default` | Revert config or file to its initial baseline. |
| fix | `patch` / `resolve` | Specify the exact defect and concrete change. |
| close | `close` (verb only) | Shut a file, socket, or valve. Never use for "near". |
| block | `block` (execution) | Prevent progress or wait synchronously on a lock/gate. |

## Glossary Gate Rule
When a task introduces an undefined or colliding domain term:
1. If ambiguity affects safety, hardware, money, or data integrity -> stop with `STATUS: NEED_INPUT`.
2. Otherwise -> proceed with the clearest term and append:
   `GLOSSARY_FLAG: <term> -> <proposed 1-line locked definition>`
