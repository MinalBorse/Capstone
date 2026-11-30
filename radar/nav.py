# ruff: noqa: E501  (long lines are kept on purpose: every line is explained in plain words)
"""
radar/nav.py - which Risk Radar pages each person sees in the sidebar (the design's grouped navigation).

PLAIN CODE, NO STREAMLIT: this returns a list of page descriptions. streamlit_app.py turns each one into an st.Page.
Keeping the RULES here makes them testable.

THE RULES (from the design canvas)
    Monitor      Alerts and Ask the radar: everyone who has a department (a user without one sees only Alerts,
                 which tells them to ask an admin).
    Performance  Delivery performance (OTIF, schedule and volume compliance): Purchasing, Logistics and admins.
                 The customers' numbers inside it are for Logistics and admins only.
    Desks        Purchasing desk and Upload a file: Purchasing and admins. Planning desk: Logistics and admins.
    Governance   Approvals and audit: managers, stewards and admins. Admin (people, AI model, data, safety): admins only.
    Help         How it works: everybody.
Hiding a page is the FIRST lock. Each page checks again by itself, because someone can type a page address.
"""

from radar import guests
from radar.context import RadarContext

PAGES = {
    "alerts": {
        "group": "Monitor",
        "title": "Alerts",
        "path": "views/radar_alerts.py",
        "icon": ":material/notifications:",
    },
    "briefing": {
        "group": "Monitor",
        "title": "Daily briefing",
        "path": "views/radar_briefing.py",
        "icon": ":material/today:",
    },
    "ask": {
        "group": "Monitor",
        "title": "Ask the radar",
        "path": "views/radar_ask.py",
        "icon": ":material/forum:",
    },
    "delivery": {
        "group": "Performance",
        "title": "Delivery performance",
        "path": "views/radar_delivery.py",
        "icon": ":material/local_shipping:",
    },
    "purchasing": {
        "group": "Desks",
        "title": "Purchasing desk",
        "path": "views/radar_purchasing.py",
        "icon": ":material/inventory_2:",
    },
    "planning": {
        "group": "Desks",
        "title": "Planning desk",
        "path": "views/radar_planning.py",
        "icon": ":material/balance:",
    },
    "production": {
        "group": "Desks",
        "title": "Production desk",
        "path": "views/radar_production.py",
        "icon": ":material/precision_manufacturing:",
    },
    "upload": {
        "group": "Desks",
        "title": "Upload a file",
        "path": "views/radar_upload.py",
        "icon": ":material/upload_file:",
    },
    "approvals": {
        "group": "Governance",
        "title": "Approvals and audit",
        "path": "views/radar_approvals.py",
        "icon": ":material/checklist:",
    },
    "admin": {
        "group": "Governance",
        "title": "Admin",
        "path": "views/radar_admin.py",
        "icon": ":material/admin_panel_settings:",
    },
    "help": {
        "group": "Help",
        "title": "How it works",
        "path": "views/radar_help.py",
        "icon": ":material/help:",
    },
}
GROUP_ORDER = ("Monitor", "Performance", "Desks", "Governance", "Help")


def visible_page_keys(ctx: RadarContext | None, is_admin: bool) -> list[str]:
    """The keys of the pages this person sees, in menu order."""
    if ctx is None:  # nobody has given this user a department yet
        return ["alerts"] + (["admin"] if is_admin else []) + ["help"]
    keys = ["alerts", "briefing", "ask"]
    if ctx.department in ("Purchasing", "Logistics", "All"):
        keys += [
            "delivery"
        ]  # OTIF: suppliers for Purchasing and Logistics, customers for Logistics only (checked on the page)
    if ctx.department in ("Purchasing", "All"):
        keys += ["purchasing", "upload"]
    if ctx.department in ("Logistics", "All"):
        keys += ["planning"]
    if ctx.department in ("Production", "All"):
        keys += ["production"]
    if ctx.role in ("manager", "steward", "admin"):
        keys += ["approvals"]
    if is_admin:
        keys += ["admin"]
    if guests.is_guest(
        ctx.user_id
    ):  # a guest looks and asks: no page that uploads, approves or runs the app
        keys = [key for key in keys if key not in guests.BLOCKED_PAGES]
    return keys + ["help"]  # everybody may read how the radar works


def page_specs(ctx: RadarContext | None, is_admin: bool) -> list[dict]:
    """The pages for the sidebar: dictionaries with group, title, path, icon, url_path and key."""
    return [
        {"key": key, "url_path": "radar-" + key, **PAGES[key]}
        for key in visible_page_keys(ctx, is_admin)
    ]
