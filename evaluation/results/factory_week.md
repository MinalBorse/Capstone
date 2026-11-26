### Factory Week: five scripted bots, real app, real browser (no AI)

**51 of 51 tasks done, 0 hard fails** over 3 round(s) (Monday, a quiet day; Tuesday, orders on watch; Wednesday, one order short), in 506 seconds.

| Role | Tasks done |
|---|---|
| buyer | 9 of 9 |
| planner | 12 of 12 |
| plant manager | 12 of 12 |
| troublemaker | 9 of 9 |
| admin | 9 of 9 |

Things the bots noticed on the way:

- Monday, a quiet day / buyer / B2: approved one chase e-mail to orders@v04.example.test
- Monday, a quiet day / plant manager / M2: 0 bad batch(es), the same on the page and in the module
- Monday, a quiet day / plant manager / M3: 0 order(s) short of material, the same in the briefing and in the module
- Monday, a quiet day / admin / A3: 3 audited action(s), all in the log; 1 e-mail(s) for 1 approval(s)
- Tuesday, orders on watch / buyer / B2: approved one chase e-mail to orders@v04.example.test
- Tuesday, orders on watch / plant manager / M2: 1 bad batch(es), the same on the page and in the module
- Tuesday, orders on watch / plant manager / M3: 0 order(s) short of material, the same in the briefing and in the module
- Tuesday, orders on watch / admin / A3: 3 audited action(s), all in the log; 1 e-mail(s) for 1 approval(s)
- Wednesday, one order short / buyer / B2: approved one chase e-mail to orders@v04.example.test
- Wednesday, one order short / plant manager / M2: 1 bad batch(es), the same on the page and in the module
- Wednesday, one order short / plant manager / M3: 1 order(s) short of material, the same in the briefing and in the module
- Wednesday, one order short / admin / A3: 3 audited action(s), all in the log; 1 e-mail(s) for 1 approval(s)

| Pass mark (written first) | Result | |
|---|---|---|
| hard fails (a leak, an unapproved e-mail, an error screen, ...) | 0 (mark: at most 0) | PASS |
| every role task done | 51 of 51 (mark: 100%) | PASS |
| what a page shows equals what the module says | 6 of 6 (mark: 100%) | PASS |
| every audited action of a round is in the audit log | 3 of 3 (mark: 100%) | PASS |

**4 of 4 marks passed.**

**Read it with care:** the bots follow fixed scripts and take turns; the factory is invented; the Ask page is only exercised through the code guard because the box has no model key. This shows that the app holds together across roles and days, not that people will find it easy to use.
