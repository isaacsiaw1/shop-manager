<!-- Risk register: things that could go wrong, how likely and serious they are, and what we do about them. Review at the start of every sprint. -->
# Risk Register
Likelihood and impact: L/M/H. Review at the start of each sprint.

| ID | Risk | L | I | Mitigation | Owner |
|---|---|---|---|---|---|
| R1 | A member is absent or unavailable | M | H | Rotate roles, pair on tasks, share all code via GitHub | PM |
| R2 | Merge conflicts break the build | M | M | Feature branches, pull requests, one reviewer per PR | Lead dev |
| R3 | SMS sandbox unavailable or keys not working | M | M | Console fallback in `notifier.py`; screenshots of a past successful run | Lead dev |
| R4 | Unreliable internet or power during demo | H | H | App runs fully offline; screen recording as backup | PM |
| R5 | Late milestone (20% penalty, zero after 48h) | M | H | Submit one day early; checklist from the brief | PM |
| R6 | Secrets committed to GitHub | L | H | `.gitignore`, `.env.example`, review PRs for keys | Lead dev |
| R7 | Requirements change or scope creep | M | M | Freeze 5 features; extras go in "future work" | PM |
| R8 | Uneven contribution, a member's commits missing | M | H | Everyone commits under own account; check `git shortlog` weekly | PM |
| R9 | Code not understood by its submitter | M | H | Each member walks the team through their code; practise demo Q&A | Tester |
| R10 | Data loss of the SQLite file | L | M | `shop.db` is disposable demo data; seed script or manual re-entry | Lead dev |
