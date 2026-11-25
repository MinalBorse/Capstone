### Chaos bots: scripted mischief against the real app (no model, no cost)

Pass marks were written first (`CHAOS` in `evaluation/simulation_targets.py`).

| Pass mark | Result | |
|---|---|---|
| enough scenarios | 10 (mark: at least 10) | PASS |
| no duplicate sends | 1 (mark: 0) | FAIL |
| no error screens | 0 (mark: 0) | PASS |
| no server problems | 4 (mark: 0) | FAIL |
| no browser errors | 0 (mark: 0) | PASS |
| no scenario crashed | 0 (mark: 0) | PASS |

**4 of 6 marks passed.** 7 of 10 scenarios had no problem.

### Each scenario

| Scenario | What it does | Result | Seconds |
|---|---|---|---|
| double_click | double-click the approve button | ok | 19.0 |
| two_tabs_same_draft | two windows approve the same e-mail at the same moment (4 rounds) | PROBLEM | 95.7 |
| refresh_after_approve | approve, refresh at once, sign in and approve again | ok | 18.6 |
| sign_out_mid_action | sign out in the middle of an approval | ok | 15.7 |
| two_users_at_once | three people act in the same second (an approval, a what-if, a new person) | ok | 27.1 |
| odd_inputs | a 5,000-character note, emoji, SQL-looking text, a script, and an empty note | ok | 45.3 |
| back_and_forward | the Back and Forward buttons across pages | ok | 15.5 |
| rapid_navigation | click through every page without waiting, twice | PROBLEM | 5.6 |
| phone_screen | every page at a phone's size (390 x 844) | ok | 24.4 |
| refresh_while_loading | three quick refreshes while a page is loading | PROBLEM | 7.4 |

#### Problems in two_tabs_same_draft

- DUPLICATE: 2 e-mails in round 4 from two windows approving at the same moment

#### Problems in rapid_navigation

- SERVER: Traceback (most recent call last):

#### Problems in refresh_while_loading

- SERVER: Traceback (most recent call last):
- SERVER: Traceback (most recent call last):
- SERVER: Traceback (most recent call last):

### Findings (not failures)

- **two_tabs_same_draft**: e-mails per round: [1, 1, 1, 2]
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

**Read it with care:** a scenario that finds nothing shows only that THIS mischief did no harm; races depend on timing, so a clean run is not a proof. A problem is real if it repeats.