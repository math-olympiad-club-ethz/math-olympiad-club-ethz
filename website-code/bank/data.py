"""Site data for the problem bank: the problem index and the tag catalogue, which the pages carry inline.

Visibility rule: every problem with a final number is published.  One without `review: human` is proposed
(is_proposed): its index row says so, the origin line of its PDF heading ends with PROPOSED_NOTE (the `note` of its
stitch source, stitch.origin_line), the Problems page lists it only behind "Show the proposed problems", and its
solution is masked (mask_solutions): it stays in the .tex file until reviewed.  A preview build (build.py --preview)
shows every problem with its solution and its review status, none marked proposed, and new-*.tex files under a
provisional number.
"""
import re

from .colours import topic_colours
from .sources import source


PROPOSED_NOTE = "proposed, not reviewed yet"
# What a solutions PDF prints instead of the solution of a proposed problem (defined in problem-bank/preamble.tex).
MASKED_SOLUTION = r"\bankunderreview"


def is_proposed(p):
    """A problem nobody has reviewed yet: no `review: human` (an unknown value counts as unreviewed)."""
    return p.get("review") != "human"


def mask_solutions(source, proposed_ids):
    """In the stitch sources `source` (stitch.bank_sources) of the IDs `proposed_ids` ("0042"), the solution becomes
    MASKED_SOLUTION and the problem cites no shared result (one that only masked solutions cite is not published
    either)."""
    for s in source:
        if s["id"] in proposed_ids and s.get("solution") is not None:
            s["solution"] = MASKED_SOLUTION
            s["cites"] = []


def visible_problems(problems, preview=False):
    """The problems that go to the site: those with an ID; one with a provisional ID (new-*.tex) only in preview.
    Unreviewed problems are among them (is_proposed)."""
    return [p for p in problems if p.get("id") is not None and (preview or not p.get("provisional"))]


def origin_year(p):
    m = re.match(r"^(\d{4})", p.get("origin_date") or "")
    return int(m.group(1)) if m else None


def index_entry(p, tags=None):
    """One row of the index.  With tags (bank/tags.py) the row says where the problem comes from, `source`, and where
    that can be read, `link` (bank/sources.py): the Problems page prints them under the statement."""
    src = source(p, tags) if tags else {"label": "", "url": None}
    return {
        "id": p["id"],
        "title": p["title"],
        "area": list(p["area"]),
        "methods": list(p["methods"]),
        "difficulty": p["difficulty_effective"],                     # human, else AI, else "unrated"
        "difficultySource": "human" if p["difficulty"] else ("ai" if p["difficulty_ai"] else ""),
        "origin": p["origin"] or "",
        "alsoIn": list(p["also_in"]),
        "originYear": origin_year(p),
        "source": src["label"],
        "link": src["url"],
        "hasSolution": bool(p["has_solution"]),
        "partial": p["status"] == "partial",
        "review": p["review"],
        "provisional": bool(p.get("provisional")),                   # new-*.tex shown under its future number (preview only)
    }


def build_index(problems, preview=False, tags=None):
    rows = []
    for p in visible_problems(problems, preview):
        row = dict(index_entry(p, tags), proposed=not preview and is_proposed(p), solutionMasked=False)
        if row["proposed"] and row["hasSolution"]:            # the site has no solution to show: see mask_solutions
            row.update(hasSolution=False, partial=False, solutionMasked=True)
        rows.append(row)
    rows.sort(key=lambda r: r["id"])
    return {"preview": bool(preview), "count": len(rows), "problems": rows}


def _tag_public(t):
    return {"slug": t["slug"], "name": t["name"], "description": t.get("description") or "",
            "aliases": list(t.get("aliases") or [])}


def build_tag_catalogue(tags):
    """The tag catalogue: the four tag types as the browser needs them (area keeps parent/children, and a first-level
    topic its colours, light and dark: colours.py)."""
    area, colours = [], topic_colours(tags)
    for slug, t in tags["area"].items():
        e = _tag_public(t)
        e.update(parent=t["parent"], children=list(t["children"]), depth=t["depth"])
        if slug in colours:
            e["colour"] = list(colours[slug])
        area.append(e)
    methods = [dict(_tag_public(t), group=t["group"]) for t in tags["methods"].values()]
    difficulty = [_tag_public(t) for t in tags["difficulty"].values()]
    origin = [dict(_tag_public(t), kind=t.get("kind")) for t in tags["origin"].values()]
    return {"area": area, "methods": methods, "difficulty": difficulty, "origin": origin}
