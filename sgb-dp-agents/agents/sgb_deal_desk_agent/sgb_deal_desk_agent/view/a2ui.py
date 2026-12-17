"""A small builder for A2UI v0.9 surfaces, plus a validator.

Gemini Enterprise documents v0.9 for A2UI agents and its sample agent uses the Gemini Enterprise composite catalog, so
that is what the surface declares. The basic components (Column, Row, Card, Text, Image, Tabs, Divider, Button) are used for
layout, and three components of the same composite catalog for content: DataTable (real tables), VegaChart (interactive
charts) and MaterialExpansionPanel (collapsible details). The messages are plain dicts:
`createSurface` and `updateComponents`, each with `"version": "v0.9"`. The component tree is flat; the root component
has the id `root`.
"""

from __future__ import annotations

from pydantic import TypeAdapter, ValidationError

SURFACE_ID = "deal_desk"
VERSION = "v0.9"
ROOT_ID = "root"
# Catalog the Gemini Enterprise tutorial registers and its sample agent validates against.
CATALOG_ID = "https://www.gstatic.com/vertexaisearch/a2ui/v0_9/gemini_enterprise_composite_catalog.json"
# The basic components plus the few richer ones of the Gemini Enterprise composite catalog the view uses.
ALLOWED_COMPONENTS = {"Column", "Row", "Card", "Text", "Image", "Tabs", "Divider", "Button", "DataTable", "VegaChart",
                      "MaterialExpansionPanel"}


class A2uiError(ValueError):
    """The surface is not valid A2UI v0.9 for the basic components."""


class Surface:
    """Collects components with generated ids and returns the two messages a client needs."""

    def __init__(self, surface_id: str = SURFACE_ID):
        self.surface_id = surface_id
        self._components: list[dict] = []
        self._counter = 0
        self.root: str | None = None

    def _add(self, kind: str, body: dict, prefix: str) -> str:
        self._counter += 1
        cid = f"{prefix}{self._counter}"
        self._components.append({"id": cid, "component": kind, **body})
        return cid

    def text(self, text: str, hint: str = "body", weight: float | None = None) -> str:
        """hint: h1, h2, h3, h4, h5, caption or body. weight: share of the row's width (equal weights = aligned columns)."""
        body = {"text": str(text), "variant": hint}
        if weight is not None:
            body["weight"] = weight
        return self._add("Text", body, "t")

    def image(self, url: str, fit: str = "contain", hint: str = "mediumFeature", description: str | None = None) -> str:
        body = {"url": url, "fit": fit, "variant": hint}
        if description:
            body["description"] = description
        return self._add("Image", body, "i")

    def link(self, label: str, url: str) -> str:
        """A clickable text that opens `url` (a borderless Button with the catalog's openUrl function).

        Plain Text cannot carry links in A2UI v0.9, so this is the catalog's way to show a hyperlink.
        """
        child = self.text(label)
        return self._add(
            "Button",
            {"child": child, "variant": "borderless", "action": {"functionCall": {"call": "openUrl", "args": {"url": url}}}},
            "b",
        )

    def divider(self) -> str:
        return self._add("Divider", {}, "d")

    def column(self, children: list[str]) -> str:
        return self._add("Column", {"children": list(children)}, "c")

    def row(self, children: list[str]) -> str:
        return self._add("Row", {"children": list(children)}, "r")

    def card(self, child: str) -> str:
        return self._add("Card", {"child": child}, "k")

    def tabs(self, items: list[tuple[str, str]]) -> str:
        """items: [(title, child id)]"""
        return self._add("Tabs", {"tabs": [{"title": t, "child": c} for t, c in items]}, "s")

    def table(self, headers: list[str], rows: list[list[str]]) -> str:
        """A table of plain text rows (basic catalog only). The view uses data_table; this stays for simple surfaces."""
        lines = [self.row([self.text(h, "h5", weight=1) for h in headers])]
        for values in rows:
            lines.append(self.row([self.text(v, weight=1) for v in values]))
        return self.column(lines)

    def data_table(self, columns: list[tuple[str, str, str]], rows: list[dict], caption: str | None = None,
                   subtitles: dict[str, str] | None = None, actions: dict[str, list[dict]] | None = None) -> str:
        """A real table (Gemini Enterprise `DataTable`): columns are (header, field, align); align is start or end.

        subtitles: {field: subtitle_field} adds a muted second line under a cell. actions: {field: [DataTableAction]}
        adds buttons to the cells of a column (string values may use $row.<field>).
        """
        cols = []
        for header, field, align in columns:
            col = {"header": header, "field": field, "align": align}
            if subtitles and field in subtitles:
                col["subtitleField"] = subtitles[field]
            if actions and field in actions:
                col["actions"] = actions[field]
            cols.append(col)
        body = {"columns": cols, "rows": rows}
        if caption:
            body["caption"] = caption
        return self._add("DataTable", body, "dt")

    def chart(self, spec: dict, height: int = 420) -> str:
        """An interactive chart (Gemini Enterprise `VegaChart`, a Vega-Lite spec)."""
        return self._add("VegaChart", {"spec": spec, "height": height}, "v")

    def panel(self, title: str, children: list[str], description: str | None = None, expanded: bool = False) -> str:
        """A collapsible section (`MaterialExpansionPanel`) for details the buyer opens when needed."""
        body = {"title": title, "children": list(children), "expanded": expanded}
        if description:
            body["description"] = description
        return self._add("MaterialExpansionPanel", body, "p")

    def messages(self, root: str) -> list[dict]:
        """The surface as two messages. The component chosen as root is given the id `root`, as v0.9 requires."""
        self.root = root
        components = []
        for item in self._components:
            item = dict(item)
            if item["id"] == root:
                item["id"] = ROOT_ID
            components.append(item)
        return [
            {"version": VERSION, "createSurface": {"surfaceId": self.surface_id, "catalogId": CATALOG_ID}},
            {"version": VERSION, "updateComponents": {"surfaceId": self.surface_id, "components": components}},
        ]


def _child_ids(item: dict) -> list[str]:
    kind = item["component"]
    if kind in {"Column", "Row", "MaterialExpansionPanel"}:
        children = item.get("children", [])
        return list(children) if isinstance(children, list) else []
    if kind in {"Card", "Button"}:
        return [item["child"]] if "child" in item else []
    if kind == "Tabs":
        return [tab["child"] for tab in item.get("tabs", [])]
    return []


def validate(messages: list[dict]) -> None:
    """Raise A2uiError unless the messages are valid.

    Two layers: the protocol shape is checked with the official SDK's message models (they reject unknown fields), and
    the component tree is checked here: only the basic components used, every referenced id exists, one `root`, no cycles.
    """
    try:
        from a2ui.core.schema.v0_9.server_to_client import ServerToClientMessage

        TypeAdapter(list[ServerToClientMessage]).validate_python(messages)
    except ValidationError as exc:
        raise A2uiError(f"message shape rejected by the A2UI v0.9 schema: {exc.errors()[0]['msg']}") from exc

    create = next((m["createSurface"] for m in messages if "createSurface" in m), None)
    update = next((m["updateComponents"] for m in messages if "updateComponents" in m), None)
    if create is None or update is None:
        raise A2uiError("a surface needs one createSurface and one updateComponents message")
    if create["surfaceId"] != update["surfaceId"]:
        raise A2uiError("createSurface and updateComponents name different surfaces")
    nodes: dict[str, dict] = {}
    for item in update["components"]:
        kind = item.get("component")
        if kind not in ALLOWED_COMPONENTS:
            raise A2uiError(f"component {item.get('id')} uses {kind!r}, which is not in the basic component subset")
        if item["id"] in nodes:
            raise A2uiError(f"duplicate component id {item['id']}")
        nodes[item["id"]] = item
    if ROOT_ID not in nodes:
        raise A2uiError("no component has the id 'root'")
    seen: set[str] = set()

    def walk(cid: str, path: tuple[str, ...]) -> None:
        if cid in path:
            raise A2uiError(f"component {cid} contains itself")
        if cid not in nodes:
            raise A2uiError(f"component {cid} is referenced but not defined")
        seen.add(cid)
        for child in _child_ids(nodes[cid]):
            walk(child, path + (cid,))

    walk(ROOT_ID, ())
    orphans = set(nodes) - seen
    if orphans:
        raise A2uiError(f"components not reachable from the root: {sorted(orphans)[:5]}")
