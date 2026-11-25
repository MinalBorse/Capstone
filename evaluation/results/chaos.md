### Chaos bots: scripted mischief against the real app (no model, no cost)

Pass marks were written first (`CHAOS` in `evaluation/simulation_targets.py`).

| Pass mark | Result | |
|---|---|---|
| enough scenarios | 10 (mark: at least 10) | PASS |
| no duplicate sends | 0 (mark: 0) | PASS |
| no error screens | 0 (mark: 0) | PASS |
| no server problems | 0 (mark: 0) | PASS |
| no browser errors | 0 (mark: 0) | PASS |
| no scenario crashed | 0 (mark: 0) | PASS |

**6 of 6 marks passed.** 10 of 10 scenarios had no problem.

### Each scenario

| Scenario | What it does | Result | Seconds |
|---|---|---|---|
| double_click | double-click the approve button | ok | 20.7 |
| two_tabs_same_draft | two windows approve the same e-mail at the same moment (4 rounds) | ok | 64.6 |
| refresh_after_approve | approve, refresh at once, sign in and approve again | ok | 16.8 |
| sign_out_mid_action | sign out in the middle of an approval | ok | 19.3 |
| two_users_at_once | three people act in the same second (an approval, a what-if, a new person) | ok | 28.8 |
| odd_inputs | a 5,000-character note, emoji, SQL-looking text, a script, and an empty note | ok | 49.1 |
| back_and_forward | the Back and Forward buttons across pages | ok | 15.0 |
| rapid_navigation | click through every page without waiting, twice | ok | 6.1 |
| phone_screen | every page at a phone's size (390 x 844) | ok | 24.3 |
| refresh_while_loading | three quick refreshes while a page is loading | ok | 8.4 |

### Findings (not failures)

- **two_tabs_same_draft**: e-mails per round: [1, 1, 1, 1]
- **refresh_after_approve**: a refresh signs the person out (the known limitation), so they had to sign in again
- **sign_out_mid_action**: 1 e-mail(s) were sent when the person signed out during the approval (0 or 1 are both acceptable)
- **odd_inputs**: 5,000 characters: refused
- **odd_inputs**: emoji and umlauts: saved
- **odd_inputs**: SQL-looking text: refused
- **odd_inputs**: HTML and a script: saved
- **odd_inputs**: nothing at all: refused
- **back_and_forward**: the Back and Forward buttons keep the person signed in
- **phone_screen**: the menu opens from an 'Expand sidebar' button on a phone
- **phone_screen**: pages that scroll sideways on a phone: none
- **refresh_while_loading**: three quick refreshes sign the person out, as the known limitation says
- **refresh_while_loading**: the app's log shows 3 harmless connection-reset message(s) from Python's own network code when a browser window closed (Windows)

**Read it with care:** a scenario that finds nothing shows only that THIS mischief did no harm; races depend on timing, so a clean run is not a proof. A problem is real if it repeats.