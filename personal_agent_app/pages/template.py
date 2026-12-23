"""The pages still to build, drawn from blueprint.py: every block with its title, a sketch of its
shape, what it will show and where the data comes from. Sketches only: no data."""
import reflex as rx

from ..blueprint import AREA_BOTTOM, AREA_TOP, KINDS, PAGES, Block
from ..layout import card, frame, page_header
from ..theme import C, TAB, soft

GREY, FAINT = "var(--gray-a4)", "var(--gray-a3)"


def bar(w: str, h: str = "8px", color: str = GREY, **kw) -> rx.Component:
    return rx.box(width=w, height=h, border_radius="4px", background=color, flex_shrink="0", **kw)


def dot(color: str = GREY, size: str = "10px", **kw) -> rx.Component:
    return rx.box(width=size, height=size, border_radius="50%", background=color, flex_shrink="0", **kw)


def lines(rows, lead) -> rx.Component:
    return rx.vstack(*[rx.hstack(lead(i), bar(w), rx.spacer(), bar("34px", "6px", FAINT), align="center", spacing="3",
                                 width="100%") for i, w in enumerate(rows)], spacing="3", width="100%")


def svg(body: str, h: int, w: int = 400) -> rx.Component:
    return rx.html(f'<svg viewBox="0 0 {w} {h}" width="100%" height="{h}" preserveAspectRatio="none" fill="none">{body}</svg>',
                   width="100%")


def sketch(shape: str, c: str) -> rx.Component:
    """A rough drawing of what goes there, in the tab's colour."""
    mid = soft(c, "66")
    if shape == "stats":
        return rx.hstack(*[rx.vstack(bar("44px", "20px", mid if i == 0 else GREY), bar("60px", "6px", FAINT), spacing="2")
                           for i in range(3)], spacing="5")
    if shape == "checks":
        return lines(["58%", "44%", "52%", "36%"], lambda i: rx.box(
            width="14px", height="14px", border_radius="4px", border=f"2px solid {C['red'] if i == 0 else c}", flex_shrink="0"))
    if shape == "list":
        return lines(["62%", "48%", "55%"], lambda i: dot(mid))
    if shape == "log":
        return lines(["70%", "58%", "66%", "49%", "61%"], lambda i: bar("26px", "14px", mid if i == 0 else GREY))
    if shape == "people":
        return rx.hstack(*[rx.vstack(dot(mid if i < 2 else GREY, "36px"), bar("38px", "6px", FAINT), spacing="2", align="center")
                           for i in range(5)], spacing="4", wrap="wrap")
    if shape == "tags":
        return rx.hstack(*[bar(w, "22px", mid if i % 3 == 0 else GREY, style={"borderRadius": "999px"}) for i, w in
                           enumerate(["70px", "96px", "58px", "84px", "110px", "64px", "78px"])], spacing="2", wrap="wrap")
    if shape == "bars":
        return rx.hstack(*[rx.box(flex="1", height=f"{h}px", border_radius="4px", background=mid if i > 5 else GREY) for i, h in
                           enumerate([26, 44, 34, 58, 40, 66, 52, 74])], spacing="2", align="end", width="100%", height="78px")
    if shape == "limit":
        return svg("".join(
            f'<rect x="{i * 50 + 6}" y="{78 - h}" width="34" height="{h}" rx="4" fill="{soft(C["red"], "80") if h > 52 else mid}"/>'
            for i, h in enumerate([30, 44, 62, 36, 28, 48, 58, 22]))
            + f'<line x1="0" x2="400" y1="26" y2="26" stroke="{C["red"]}" stroke-dasharray="6 5" stroke-width="1.5"/>', 78)
    if shape == "line":
        return svg(f'<path d="M0 60 L57 46 L114 54 L171 30 L228 38 L285 20 L342 28 L400 10" stroke="{c}" stroke-width="2.5"/>'
                   f'<path d="M0 40 L57 52 L114 34 L171 48 L228 56 L285 44 L342 50 L400 36" stroke="#6d6963" stroke-width="2"/>', 78)
    if shape == "ring":
        return rx.hstack(rx.html(
            f'<svg width="84" height="84" viewBox="0 0 84 84" fill="none"><circle cx="42" cy="42" r="33" stroke="#4a4945" '
            f'stroke-width="11"/><circle cx="42" cy="42" r="33" stroke="{c}" stroke-width="11" stroke-dasharray="125 208" '
            f'transform="rotate(-90 42 42)"/></svg>'),
            rx.vstack(*[rx.hstack(dot(k, "8px"), bar(w, "6px", FAINT), align="center", spacing="2")
                        for k, w in ((c, "64px"), (GREY, "48px"), (FAINT, "56px"))], spacing="3"), spacing="5", align="center")
    if shape == "heat":
        return rx.grid(*[rx.box(height="13px", border_radius="3px", background=soft(c, ["1f", "4d", "80", "33", "b3"][(i * 7 + i // 5) % 5]))
                         for i in range(75)], columns="15", gap="4px", width="100%")
    if shape == "progress":
        return rx.hstack(*[rx.box(flex="1", height="22px", border_radius="4px",
                                  background=mid if i < 12 else c if i == 12 else GREY) for i in range(26)],
                         spacing="1", width="100%")
    if shape == "timeline":
        return rx.box(rx.box(height="2px", background=GREY, width="100%", position="absolute", top="8px"),
                      rx.hstack(*[rx.vstack(dot(c if i in (1, 4) else C["muted"], "16px", border=f"3px solid {C['box']}"),
                                            bar("70%", "6px", GREY), bar("50%", "6px", FAINT), spacing="2", flex="1")
                                  for i in range(6)], width="100%", position="relative"), position="relative", width="100%")
    if shape in ("roadmap", "gantt"):
        spans = [(0, 46), (18, 34), (40, 38), (58, 40)] if shape == "gantt" else [(0, 30), (0, 48), (0, 66), (0, 88)]
        return rx.box(rx.box(width="2px", height="100%", background=C["amber"], position="absolute", left="38%", top="0"),
                      rx.vstack(*[rx.hstack(bar(f"{w}%", "16px", mid if i % 2 == 0 else GREY, margin_left=f"{x}%"),
                                            dot(c, "10px") if shape == "roadmap" else rx.fragment(), align="center", spacing="2",
                                            width="100%") for i, (x, w) in enumerate(spans)], spacing="3", width="100%"),
                      position="relative", width="100%")
    if shape == "columns":
        return rx.hstack(*[rx.vstack(bar("60%", "6px", c), *[bar("100%", "22px", GREY) for _ in range(n)], spacing="2", flex="1")
                           for n in (3, 4, 2, 1)], spacing="3", width="100%", align="start")
    if shape == "balance":
        return rx.vstack(*[rx.hstack(bar("84px", "7px", FAINT), rx.box(bar(w, "14px", mid), flex="1"), align="center",
                                     spacing="3", width="100%") for w in ("82%", "64%", "46%", "22%", "0%")],
                         spacing="3", width="100%")
    if shape == "options":
        return rx.grid(*[rx.box(rx.vstack(bar("70%", "10px"), rx.hstack(*[
            rx.box(rx.vstack(bar("60%", "7px"), bar("85%", "6px", FAINT), bar("70%", "6px", FAINT), spacing="2"), flex="1",
                   padding="10px", border_radius="8px",
                   border=f"1px solid {c if i == 0 else C['line']}", background=soft(c, "1a") if i == 0 else "transparent")
            for i in range(n)], spacing="2", width="100%"), spacing="3"), padding="12px", border_radius="10px",
            background=FAINT) for n in (3, 2)], columns=rx.breakpoints(initial="1", md="2"), gap="var(--space-3)", width="100%")
    if shape == "graph":
        pts = [(200, 44), (90, 20), (70, 72), (320, 18), (330, 74), (250, 92), (150, 90)]
        return rx.html('<svg viewBox="0 0 400 104" width="100%" height="104">'
                       + "".join(f'<line x1="200" y1="44" x2="{x}" y2="{y}" stroke="#5a5852" stroke-width="1.5"/>' for x, y in pts[1:])
                       + "".join(f'<circle cx="{x}" cy="{y}" r="{13 if i == 0 else 8}" fill="{c if i in (0, 3) else "#6d6963"}"/>'
                                 for i, (x, y) in enumerate(pts)) + "</svg>", width="100%")
    if shape == "flags":
        return rx.hstack(*[rx.vstack(bar("38px", "26px", mid if i < 3 else GREY), bar("24px", "6px", FAINT), align="center",
                                     spacing="2") for i in range(6)], spacing="4", wrap="wrap")
    raise ValueError(f"no sketch for {shape}")


def block(b: Block, colour: str) -> rx.Component:
    new = b.source.startswith("new: ")
    return card(rx.vstack(
        rx.text(b.title, size="3", weight="bold"),
        rx.center(sketch(b.shape, colour), width="100%", min_height="84px", padding_y="4px", opacity="0.85",
                  aria_hidden="true", justify_content="start"),
        rx.text(b.text, size="2", color="var(--gray-11)"), rx.spacer(),
        rx.hstack(rx.icon("circle-plus" if new else "database", size=12, color=C["amber"] if new else "var(--gray-9)"),
                  rx.text(("Not in Notion yet: " + b.source[5:]) if new else b.source, size="1",
                          color=C["amber"] if new else "var(--gray-9)"), align="center", spacing="1"),
        spacing="3", width="100%", height="100%"),
        border=f"1px dashed {C['line']}", min_width="0", grid_column=rx.breakpoints(initial="span 12", md=f"span {b.cols}"))


def grid(blocks, colour: str) -> rx.Component:
    return rx.grid(*[block(b, colour) for b in blocks], grid_template_columns="repeat(12, minmax(0, 1fr))",
                   gap="var(--space-4)", width="100%")


def ask_box(tab_id: str, examples) -> rx.Component:
    """Where the assistant goes on every page, with what it's good for here."""
    colour = TAB[tab_id].color
    return card(rx.vstack(
        rx.hstack(rx.icon("message-circle", size=16, color=colour),
                  rx.text(f"Ask about {TAB[tab_id].label.lower()}…", size="2", color="var(--gray-9)"), align="center", spacing="2"),
        rx.hstack(*[rx.box(rx.text(e, size="1", color="var(--gray-11)"), padding="4px 12px", border_radius="999px",
                           background=GREY) for e in examples], spacing="2", wrap="wrap"),
        spacing="3", width="100%"), width="100%", border=f"1px dashed {soft(colour, '80')}")


def area_kinds(colour: str) -> rx.Component:
    """The slot that changes: try each kind of area."""
    return rx.tabs.root(
        rx.vstack(
            rx.hstack(rx.text("Its own graphs", size="3", weight="bold"),
                      rx.text("this part changes with the kind of area", size="1", color="var(--gray-10)"),
                      align="baseline", spacing="2", wrap="wrap"),
            rx.tabs.list(*[rx.tabs.trigger(rx.hstack(rx.icon(k.icon, size=14), rx.text(k.label, size="2"), spacing="2",
                                                     align="center"), value=k.key) for k in KINDS],
                         width="100%", style={"flexWrap": "wrap"}),
            *[rx.tabs.content(rx.vstack(rx.text("Used when: " + k.when, size="1", color="var(--gray-9)"),
                                        grid(k.blocks, colour), spacing="3", width="100%", padding_top="4px"),
                              value=k.key, width="100%") for k in KINDS],
            spacing="3", width="100%"),
        default_value=KINDS[0].key, width="100%", padding="16px", border_radius="var(--radius-4)",
        background=soft(colour, "0f"), border=f"1px solid {soft(colour, '40')}")


def area_cards(colour: str) -> rx.Component:
    """The way in: all your areas, one chosen."""
    return rx.grid(*[card(rx.vstack(
        rx.hstack(dot(colour if i == 0 else GREY, "22px"), bar("60%", "10px"), align="center", spacing="2", width="100%"),
        bar("80%", "6px", FAINT), bar(f"{30 + i * 12}%", "5px", soft(colour, "66")), spacing="3", width="100%"),
        padding="14px", border=f"1px dashed {colour if i == 0 else C['line']}") for i in range(5)],
        grid_template_columns="repeat(auto-fit, minmax(min(45%, 150px), 1fr))", gap="var(--space-3)", width="100%")


def profile_link() -> rx.Component:
    """What was the About me tab, whole, from here."""
    return rx.link(card(rx.hstack(
        rx.icon("id-card", size=18, color=C["sand"]),
        rx.vstack(rx.text("About me", size="3", weight="bold"),
                  rx.text("Who you are, your four directions, priorities, limits, preferences and rules: this part works",
                          size="2", color="var(--gray-11)"), spacing="0"),
        rx.spacer(), rx.icon("chevron-right", size=16, color="var(--gray-9)"), align="center", spacing="3", width="100%"),
        _hover={"border_color": C["sand"]}), href="/about", underline="none", color="var(--gray-12)", width="100%")


def template(tab_id: str):
    p, colour = PAGES[tab_id], TAB[tab_id].color

    def page() -> rx.Component:
        body = ([rx.vstack(area_cards(colour), rx.text("Pick an area: the page below is that area.", size="1",
                                                       color="var(--gray-9)"), spacing="2", width="100%"),
                 grid(AREA_TOP, colour), area_kinds(colour), grid(AREA_BOTTOM, colour)]
                if tab_id == "areas" else [grid(p.blocks, colour)])
        return frame(tab_id,
                     page_header(tab_id, p.question, rx.badge("Template", color_scheme="gray", variant="soft",
                                                              radius="full", size="2")),
                     *([profile_link()] if tab_id == "direction" else []), *body, ask_box(tab_id, p.ask))
    page.__name__ = f"{tab_id}_page"
    return page
