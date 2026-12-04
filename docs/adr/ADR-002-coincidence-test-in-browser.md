# ADR-002: Run the coincidence test in the browser

**Status:** Accepted
**Date:** 2026-10-07

## Context
The coincidence test is pure computation on numbers the user types in. It needs no stored data and no models.

## Decision
Implement it as one browser script (`frontend/coincidence.js`), tested with Node's built-in test runner.

## Options considered
| Option | Works in the read-only preview | Callable by agents | Duplication |
|---|---|---|---|
| A. Python backend endpoint | No | Yes | None |
| B. Browser script (chosen) | Yes | Not yet | None |
| C. Both | Yes | Yes | Two copies of the logic |

## Consequences
- Easier: the test runs anywhere the page does, including the published preview.
- Harder: agents can't call it over HTTP yet.
- Revisit: if the agent skill needs it, expose it from the backend by running the same script with Node, rather than writing a second copy in Python.
