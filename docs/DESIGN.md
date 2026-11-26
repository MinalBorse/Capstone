# The Risk Radar design

**The design canvas** (seven screens, in the Radian design system): https://claude.ai/artifact/NaGhKKFTxtXWKHCE8NPDTj
It uses real example data from the dev database (alerts, overdue orders, a vendor scorecard, a what-if). Every screen is marked "Sample data".

## The seven screens
Alerts, Ask the radar, Purchasing desk, Planning desk, Upload a file, Approvals and audit, Departments and roles (these last two screens became the Admin page, which has five tabs; a short Help page was added after the design).
Navigation is grouped by job (Monitor, Desks, Governance). Anything that sends or saves something is shown as an approval card with exactly what will happen.

## What is applied in the app now
| Part of the design | In the app |
|---|---|
| Radian colours: violet `#623DF5`, canvas `#F7F7F8`, border `#DEE0E3`, ink `#19181B` | `.streamlit/config.toml` (theme and dark steel sidebar) and `app/ui/styles.py` |
| Inter and JetBrains Mono fonts | `.streamlit/config.toml` (loaded from Google Fonts) |
| **Seven separate pages in a grouped sidebar** (Monitor, Desks, Governance), each shown only to the roles that need it | `radar/nav.py` (the rules), `streamlit_app.py` (the menu), `views/radar_*.py` (the pages) |
| The admin form moved to its own page, with the tool matrix per department | `views/radar_admin.py` |
| Summary tiles on the Alerts page | `radar/ui.py` (`kpi_tiles`) and `views/radar_alerts.py` |
| Severity badges (Urgent, Warning) and the bordered detail card | `radar/ui.py` and `views/radar_alerts.py` |
| Logo and icon: violet bars with dark text for a light sidebar; light-violet bars with white text for the steel sidebar | `assets/logo.svg` and `assets/icon.svg` (light sidebar), `assets/logo_steel.svg` and `assets/icon_steel.svg` (in use), the Sprint 3 ones kept as `*.sprint3.svg` |
| The alert table in plain words (Urgent, Price jump, First detected) | `radar/ui.py` (`alerts_frame`) |
| Readable colours | tested: every colour pair meets the 4.5:1 contrast rule (`tests/radar/test_theme.py`) |

The theme change touches **every page** of the app (also the Sprint 3 pages). To go back to the old cobalt and navy look, copy `.streamlit/config.sprint3.toml` over `.streamlit/config.toml`.

## The factory look (2026-11-26, from the factory-look artboard of the design canvas)
Added on top of Radian, not instead of it: the main area keeps the Radian colours, fonts and components; the factory character lives in the surroundings.

| Piece | In the app |
|---|---|
| **Dark steel sidebar** with a light wordmark | `.streamlit/config.toml` (`[theme.sidebar]`), `assets/logo_steel.svg`, `assets/icon_steel.svg`, `streamlit_app.py` |
| **Plant header band** with a factory skyline and a conveyor belt of yellow parts, on **every page** (the login page too) | `app/ui/components.py` (`page_header`, `BAND_SVG`), `app/ui/styles.py` (`FACTORY_CSS`) |
| A faint **blueprint grid** behind the page | `app/ui/styles.py` |
| **Monospaced numbers** on the summary tiles and **part tags** (R06, V04, a line, an order) as small dark plates with yellow text | `app/ui/styles.py`, `radar/ui.py` (`tag_html`) |
| A **hazard stripe** above the detail card of an **urgent** alert (decoration: the badge and the word Urgent say it) | `radar/ui.py` (`hazard_html`), `views/radar_alerts.py` |
| **Andon lamps** per production line with a word each (demonstration data) | `radar/ui.py` (`lamps_html`), `views/radar_production.py` |
| A **material flow** for the first order that is short: stock, production order, finished product, with a red link where the flow breaks | `radar/ui.py` (`flow_html`), `views/radar_production.py` |

**To go back to the light Radian sidebar:** copy `.streamlit/config.radian_light.toml` over `.streamlit/config.toml` and set the logo line in `streamlit_app.py` back to `assets/logo.svg` and `assets/icon.svg`.

**Not the same as the canvas:** the flow shows three stations, not four, because the readiness data has no vendor for an order (the vendor is on the Purchasing desk). The lamps are drawn only from the demonstration downtime data and rule. The canvas's always-visible right panel and approvals queue are still not possible in Streamlit.

**Checked** on screenshots of the real app in a throwaway copy (Alerts, Ask the radar, Production desk), and by tests: every colour pair of the new pieces meets the 4.5:1 rule, every piece escapes its text, every class the pieces use is defined, and the lamps always show a word. **Not yet looked at on your laptop.**

## Added after the canvas: Delivery performance
The page `views/radar_delivery.py` (group **Performance**) is **not on the design canvas**. Its look follows the same Radian rules (tiles, violet series, status as a word plus a colour). It has not been mocked up or user-tested.

## Added after the canvas: the desks, the briefing and the demonstration warnings
The Production desk (`views/radar_production.py`), the Daily briefing (`views/radar_briefing.py`), the new sections of the Planning desk and the switch "Ask the team of specialists" on the Ask page are **not on the design canvas**. They follow the same rules. Anything built on invented demonstration data (machine downtime, safety) sits under a visible warning box that says "Demonstration data". The team switch sits above the chat box with a visible line under it (not only a hover help, which a bot, a touch screen or a screen reader may never see) that says the team can only read. The menu has **eleven pages** now.

## What is NOT applied yet
- **The design's right-hand panels** (the alert detail beside the table, the scenario list beside the what-if). Streamlit shows them below, in the page flow.
- **A global approvals queue.** A pending approval still lives inside the chat that raised it. The design's "Waiting for you" list needs a small backend change.
- **The upload stepper and badges inside table cells.** Streamlit's tables cannot draw badges in cells and have no stepper.
- **Radian's exact look** (12 px radius cards with a 1 px inset ring, the real component library). A React front end could reproduce it exactly; Streamlit only approximates it.
