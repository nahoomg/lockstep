# Research notes (checked Dec 12, 2026)

## Is the problem real?
- **Tests miss behaviour changes in AI refactorings.** Dristi and Dwyer (University of Virginia), "A Differential Fuzzing-Based Evaluation of Functional Equivalence in LLM-Generated Code Refactorings", arXiv 2602.15761 (2026). Across six LLMs, 19–35% of generated refactorings were not functionally equivalent, and about 21% of those still passed every existing test. Their checker uses differential fuzzing instead of the test suite. https://arxiv.org/abs/2602.15761
- **A real "behaviour-preserving" change that wasn't.** The ChangeGuard paper (Gröninger, Souza and Pradel, FSE 2025) opens with a Scrapy retry change meant to preserve behaviour. It broke `max_retry_times = 0`, and the authors fixed it days later. https://arxiv.org/abs/2410.16092
- Practitioner reports of agents claiming "everything preserved" after deleting a method were part of the planning research. Add public links here before quoting them in posts.

## Existing tools and research
- **Hypothesis ghostwriter** (`hypothesis write --equivalent mod.f mod.g`) writes an equivalence test for two functions that are importable in one environment. It's manual and one pair at a time, with no git refs and no isolation between versions. Lockstep builds on Hypothesis and automates the rest. https://hypothesis.readthedocs.io/en/latest/ghostwriter.html
- **ChangeGuard** (FSE 2025) compares the runtime behaviour of a modified function before and after a change, using learning-guided execution. It's a research prototype, not a CI check. [Likely]
- **Mokav** (arXiv 2406.10375): an LLM generates tests that expose differences between two program versions, evaluated on competitive-programming pairs. Research. https://arxiv.org/abs/2406.10375
- **Prefactory** (arXiv 2607.17211) validates library-adoption refactorings with an LLM-written differential test script, then the project's own tests. A research pipeline. https://arxiv.org/abs/2607.17211
- **EquivcheckEr** checks equivalence of refactorings in Erlang.
- Mutation-testing tools (mutmut, cosmic-ray) and Goalpost check the strength of the tests, not whether a change kept behaviour.

## Why build it anyway
- I found no maintained Python tool that runs base-against-head differential checks per pull request, with shrinking, side-effect isolation and emitted regression tests. [Likely]
- The hard part is engineering: two-process isolation, a framing protocol, an audit-hook guard, canonical comparison and Hypothesis-driven shrinking.
- It fits the portfolio theme, "I build the checks that make AI agents' work trustworthy", next to Goalpost (did the tests get weaker?) and Crosscheck (do parallel agents' changes still work together?).

## Risks
- Untyped code limits what Lockstep can check. The harvest helps; inferring inputs from call sites is a v0.2 idea.
- Nondeterminism and environment differences could cause false alarms. Confirmation reruns and the Phase 8 gate address that.
- Hypothesis could add a git-aware equivalence mode, or a review bot could add refactor checks. [Guessing] The per-PR workflow, the isolation and the reports are what's hard to copy.
