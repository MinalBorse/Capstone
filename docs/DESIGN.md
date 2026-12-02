# The design of AI ERP Manager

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
| Logo and icon: violet bars with dark text for a light sidebar; light-violet bars with a white wordmark (now "AI ERP Manager") for the steel sidebar | `assets/logo.svg` and `assets/icon.svg` (light sidebar), `assets/logo_steel.svg` and `assets/icon_steel.svg` (in use), the Sprint 3 ones kept as `*.sprint3.svg` |
| The alert table in plain words (Urgent, Price jump, First detected) | `radar/ui.py` (`alerts_frame`) |
| Readable colours | tested: every colour pair meets the 4.5:1 contrast rule (`tests/radar/test_theme.py`) |

The theme change touches **every page** of the app (also the Sprint 3 pages). To go back to the old cobalt and navy look, copy `.streamlit/config.sprint3.toml` over `.streamlit/config.toml`.

## The factory look (2026-11-26, from the factory-look artboard of the design canvas)
Added on top of Radian, not instead of it: the main area keeps the Radian colours, fonts and components; the factory character lives in the surroundings.

| Piece | In the app |
|---|---|
| **Dark steel sidebar** with a light wordmark | `.streamlit/config.toml` (`[theme.sidebar]`), `assets/logo_steel.svg`, `assets/icon_steel.svg`, `streamlit_app.py` |
| **AI ERP Manager banner** on **every page**: a **slim** white strip (about 120 px on a work page) with the brand line, the page title in a bold blue headline font (Poppins, loaded from Google Fonts like Inter), small orange and blue squares and a thin steel conveyor line with yellow parts. **When the banner's own column is wide enough (760 px or more) it also shows a clearly visible drawing of the flow of material**: vendor, stock with an orange warning, plant, customer; in a narrow column (the sign-in page) the drawing is not drawn and no width is kept for it. The sign-in page adds the tagline "How AI in ERP is transforming business, supply chain and logistics"; the work pages do not | `app/ui/components.py` (`page_header`, `BAND_SVG`, `BAND_DECOR`), `app/ui/styles.py` (`FACTORY_CSS`), `views/login.py` (the tagline) |
| A faint **blueprint grid** behind the page | `app/ui/styles.py` |
| **Monospaced numbers** on the summary tiles and **part tags** (R06, V04, a line, an order) as small dark plates with yellow text | `app/ui/styles.py`, `radar/ui.py` (`tag_html`) |
| A **hazard stripe** above the detail card of an **urgent** alert (decoration: the badge and the word Urgent say it) | `radar/ui.py` (`hazard_html`), `views/radar_alerts.py` |
| **Andon lamps** per production line with a word each (demonstration data) | `radar/ui.py` (`lamps_html`), `views/radar_production.py` |
| A **material flow** for the first order that is short: stock, production order, finished product, with a red link where the flow breaks | `radar/ui.py` (`flow_html`), `views/radar_production.py` |

**To go back to the light Radian sidebar:** copy `.streamlit/config.radian_light.toml` over `.streamlit/config.toml` and set the logo line in `streamlit_app.py` back to `assets/logo.svg` and `assets/icon.svg`.

**The banner and the canvas:** the canvas's screens have a tall banner with a large drawing. **The app's banner is deliberately slim** (the author's feedback of 2026-11-26: the work comes first, the design stays in the background): every page keeps its own title as its main heading, the drawing is clearly visible in a wide column and not drawn at all in a narrow one (a first slim version drew it so faintly that it was almost invisible), and the long line is a tagline on the sign-in page only. The artwork is original, in the style of the pictures that were shared, not a copy of them. The sidebar wordmark says "AI ERP Manager"; the small icon shown when the sidebar is closed is the violet one, because it then sits on the light page. Since 2026-11-27 the app has one name, AI ERP Manager, on every screen, in the browser tab and in the assistant's instructions.

**Not the same as the canvas:** the flow shows three stations, not four, because the readiness data has no vendor for an order (the vendor is on the Purchasing desk). The lamps are drawn only from the demonstration downtime data and rule. The canvas's always-visible right panel and approvals queue are still not possible in Streamlit.

**Checked** on screenshots of the real app in a throwaway copy (Alerts, Ask the radar, Production desk), and by tests: every colour pair of the new pieces meets the 4.5:1 rule, every piece escapes its text, every class the pieces use is defined, and the lamps always show a word. **Not yet looked at on your laptop.**

## A picture behind the sign-in page (2026-11-27)
The author asked for a background in the style of a picture she shared: a dark scene of orange crates linked by glowing routes. The picture itself was not used. `assets/login_background.svg` is an **original drawing** in that spirit: dark navy, orange isometric crates on platforms, teal, violet and blue routes, two hexagons. It has no text and fetches nothing; it is put into the page as text by `views/login.py`. **It belongs to the sign-in page only**: the style is written while that page is shown, so every other page keeps its light background. The middle third of the drawing is left empty for the sign-in card, the form has a white card, the note under it is light, and the small icon in the corner is the light one.

## One verdict card on five more screens (2026-11-27)
The author's second set of screenshots showed five places that were plain text, a raw dictionary or a table of technical labels. They now share one piece, the **verdict card** (`radar/ui.py`, `verdict_html`): a big number or a symbol, the level in words (act today, watch, all clear, for information), a headline, the sentence the page showed before, and a next step.

| Screen | Before | Now |
|---|---|---|
| **Alerts: the likely cause** | "price_increase (confidence 1.00)" and a table of labels | a card with the confidence, the cause in plain words ("The price went up"), what the data shows and a next step; every possible cause with a confidence bar (`CAUSES`, `cause_card`, `cause_frame`) |
| **Production desk** | two plain sentences | a verdict for the batches and one for the material: red with a number and a next step, or green "No batch looks bad" |
| **Planning desk: customers** | a sentence and two tables | a verdict that names the customer to start with, and an **Urgency** column in words, the most pressing first (`due_label`, `with_urgency`: within a week is urgent, within two weeks is soon) |
| **Approvals and audit** | three raw tables | tiles; each e-mail readable on its own, a dry run called a dry run; the share of helpful answers with a bar; the audit log with a **Kind** column (blocked, to check, done, hand-off) that shows only what needs a look unless asked for everything |
| **Upload a file: remembered mappings** | a raw dictionary | a table: the column in your file, and what the app reads it as |

Colour is never the only signal: every level is also a word, and the sentence each page showed before is still on the page inside its card.

## The Daily briefing and the steps under an answer (2026-11-27)
The author's screenshots showed two screens that were hard to read. **The Daily briefing** was a block of text and a table. It is now: a heading with the department and the day; three tiles (act today, watch this week, nothing to do); one sentence that says whether a decision is needed today; and **one card per line**, the most pressing first, with the number large, the level in words, the detail, the **next step** and a link to the page where that step is done. The levels are fixed rules in `radar/briefing.py` (`ADVICE`): "act" when something has already gone wrong or a person is waiting, "watch" when it is a forecast or a ranking. The plain text and the table are still there, folded away. **The steps under an answer** showed a tool's technical name, a raw dictionary and the result as code with its asterisks. Each step now has a title in plain words ("Asked the purchasing specialist"), its inputs as readable lines, and what came back as formatted text (`radar/ui.py`: `step_title`, `step_inputs`, `step_result`).

## The "What changed?" section of Delivery performance (2026-11-26)
The author's feedback: the chart's names were cut off and the explanation was a wall of text. The section now reads from top to bottom: **three tiles** (before, after, and the change with an arrow, green for better and red for worse); **a warning** when some changes could be chance, or an all-clear; **one bar per vendor or customer** with its number and its full name, the worst at the top (red = worse, green = better, pale grey = could be chance, soft violet = new or gone); **a table** with a trend symbol and word, the change split into its own part and its share part, before and after, the lines, and a marker for chance; **a download button**; and two folded parts, "How to read this" and "The same in words" (the exact text the assistant also uses). Files: `radar/charts.py` (`bridge_chart`), `radar/ui.py` (`change_table`), `views/radar_delivery.py`. In the default period all ten changes could be chance, so every bar is pale: that is the data's verdict, not a display fault.

## Added after the canvas: Delivery performance
The page `views/radar_delivery.py` (group **Performance**) is **not on the design canvas**. Its look follows the same Radian rules (tiles, violet series, status as a word plus a colour). It has not been mocked up or user-tested.

## Added after the canvas: the desks, the briefing and the demonstration warnings
The Production desk (`views/radar_production.py`), the Daily briefing (`views/radar_briefing.py`), the new sections of the Planning desk and the switch "Ask the team of specialists" on the Ask page are **not on the design canvas**. They follow the same rules. Anything built on invented demonstration data (machine downtime, safety) sits under a visible warning box that says "Demonstration data". The team switch sits above the chat box with a visible line under it (not only a hover help, which a bot, a touch screen or a screen reader may never see) that says the team can only read. The menu has **eleven pages** now.

## Added on 2026-12-02: document checks and texts for a person

No new page: three sections on the **Purchasing desk** ("Check a vendor's order confirmation", "Check a vendor's new price list", "Prepare for a meeting with this vendor"), a button inside the alert card on **Alerts** ("Explain what this means for a …") and a section at the bottom of the **Daily briefing** for managers ("This week, in words"). Each follows the same reading order: what the AI did (a caption above), the result in one sentence, a table, then the e-mail written by code with its own approval button. An AI text sits in a bordered box with one line under it saying who wrote it and what was checked, and the facts it came from in a closed expander.

## What is NOT applied yet
- **The design's right-hand panels** (the alert detail beside the table, the scenario list beside the what-if). Streamlit shows them below, in the page flow.
- **A global approvals queue.** A pending approval still lives inside the chat that raised it. The design's "Waiting for you" list needs a small backend change.
- **The upload stepper and badges inside table cells.** Streamlit's tables cannot draw badges in cells and have no stepper.
- **Radian's exact look** (12 px radius cards with a 1 px inset ring, the real component library). A React front end could reproduce it exactly; Streamlit only approximates it.
