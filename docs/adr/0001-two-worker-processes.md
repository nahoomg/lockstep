# 0001: Base and head run in two worker processes, not side by side in one

- **Status:** accepted
- **Date:** 2026-12-12

## Context
Lockstep has to call the base and head versions of the same function on the same inputs. The obvious approach imports base under an alias, such as `_lockstep_base.shop`, next to head in one process. It breaks in common cases:
- Absolute imports inside the package (`from shop.models import Line`) resolve to whichever `shop` is in `sys.modules`, so base silently runs head's helpers.
- Module-level state such as caches and registries is shared between the versions.
- Import-time side effects run twice in one process.
- An endless loop or a segfault in either version takes Lockstep down with it.

## Decision
Each version gets its own long-lived worker process, with its import root first on `sys.path`. The parent generates inputs using head's classes and sends them as pickles. Pickle refers to classes by module and name, so each worker rebuilds them as its own version's classes. Workers send back canonical trees (SPEC §6.7), never live objects. A root check (AC2.6) proves that each worker imported its own tree.

## Consequences
- Easier: module state is truly isolated; timeouts and crashes are contained and recoverable; the side-effect guard lives in processes Lockstep can throw away; and base and head can't contaminate each other through `sys.modules`.
- Harder: inputs must pickle, so local classes, lambdas and open files are rejected with a reason. Values are compared as trees, so a class's own `__eq__` isn't used; §6.7 decides instead. Every example costs two process round trips, about 0.4 ms per pair in the planning prototype, so 200 examples take about 0.1 s.
- Revisit if the per-example cost dominates on real repos in Phase 8, for example by batching calls.
