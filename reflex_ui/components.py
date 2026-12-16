"""
components.py - Reusable "Apple Bento" building blocks for the HydroSight UI.

Every function returns an ``rx.Component``. Visual styling lives in
``assets/hydrosight.css`` (CSS variables for light/dark mode), so these
functions only describe structure.
"""

from __future__ import annotations

from typing import Any

import reflex as rx

from reflex_ui.state import AppState

NAV_ITEMS: tuple[tuple[str, str], ...] = (
    ("Overview", "/"),
    ("Analytics", "/analytics"),
    ("Data Records", "/records"),
    ("Export Reports", "/reports"),
)

MAX_WIDTH: str = "1200px"


def brand() -> rx.Component:
    """
    The HydroSight brand mark (droplet tile + word mark).

    Returns:
        The brand component.
    """
    return rx.link(
        rx.hstack(
            rx.center(
                rx.icon("droplets", size=16, color="white"),
                width="28px", height="28px", border_radius="8px",
                background="linear-gradient(135deg, #0A84FF 0%, #0071E3 55%, #30B0C7 100%)",
            ),
            rx.text("HydroSight", weight="bold", size="4", letter_spacing="-0.02em", color="var(--hs-text)"),
            align="center", spacing="2",
        ),
        href="/", underline="none",
    )


def nav_tab(label: str, href: str, active: str) -> rx.Component:
    """
    One segment of the pill navigation.

    Args:
        label: Tab text.
        href: Route.
        active: Label of the current page.

    Returns:
        A link styled as a segmented-control tab.
    """
    css = "hs-tab hs-tab-active" if label == active else "hs-tab"
    return rx.link(rx.box(label, class_name=css), href=href, underline="none")


def theme_toggle() -> rx.Component:
    """
    Light/Dark mode toggle button.

    Returns:
        An icon button that flips the colour mode.
    """
    return rx.el.button(
        rx.color_mode_cond(light=rx.icon("moon", size=17), dark=rx.icon("sun", size=17)),
        on_click=rx.toggle_color_mode, class_name="hs-icon-btn", aria_label="Toggle dark mode",
        width="34px", height="34px",
    )


def navbar(active: str) -> rx.Component:
    """
    Sticky frosted-glass top navigation bar.

    Args:
        active: Label of the current page.

    Returns:
        The navigation bar.
    """
    return rx.box(
        rx.hstack(
            brand(),
            rx.box(
                rx.hstack(*[nav_tab(label, href, active) for label, href in NAV_ITEMS],
                          class_name="hs-segment", spacing="0", flex_shrink="0"),
                class_name="hs-scroll-x", display="flex", flex="1 1 auto",
                justify_content=rx.breakpoints(initial="flex-start", md="center"),
                order=rx.breakpoints(initial="3", md="0"), width=rx.breakpoints(initial="100%", md="auto"),
            ),
            theme_toggle(),
            align="center", justify="between", wrap="wrap", gap="10px 16px",
            max_width=MAX_WIDTH, margin="0 auto", padding="10px 24px",
        ),
        class_name="hs-nav",
    )


def page_header(title: str, subtitle: str, *actions: rx.Component) -> rx.Component:
    """
    Large page title in the Apple keynote style.

    Args:
        title: Page title.
        subtitle: One-line description.
        *actions: Optional components shown on the right.

    Returns:
        The header row.
    """
    return rx.flex(
        rx.vstack(
            rx.heading(title, size="8", weight="bold", letter_spacing="-0.035em", color="var(--hs-text)"),
            rx.text(subtitle, size="3", color="var(--hs-muted)"),
            spacing="1",
        ),
        rx.hstack(*actions, spacing="2", align="center", wrap="wrap"),
        justify="between", align="end", wrap="wrap", gap="16px", width="100%",
    )


def layout(active: str, *children: rx.Component) -> rx.Component:
    """
    Shared page frame: navbar, centred content column and footer.

    Args:
        active: Label of the current page.
        *children: Page sections.

    Returns:
        The full page.
    """
    return rx.box(
        navbar(active),
        rx.vstack(
            *children,
            rx.text("HydroSight · River Quality & Pollution Monitor · SIM2011 Structured Programming · "
                    "Simulated demo data based on DOE Malaysia NWQS",
                    size="1", color="var(--hs-muted)", padding_top="24px", text_align="center", width="100%"),
            spacing="5", max_width=MAX_WIDTH, margin="0 auto", padding="32px 24px 48px", width="100%",
        ),
        min_height="100vh", background="var(--hs-bg)", color="var(--hs-text)",
    )


def card(*children: rx.Component, static: bool = False, **props: Any) -> rx.Component:
    """
    A rounded Bento card.

    Args:
        *children: Card content.
        static: If True the card does not lift on hover (for big tables/forms).
        **props: Extra style props (e.g. grid_column).

    Returns:
        The card.
    """
    props.setdefault("width", "100%")
    return rx.box(*children, class_name="hs-card hs-static" if static else "hs-card", **props)


def card_title(title: str, subtitle: str = "", icon: str = "") -> rx.Component:
    """
    Small title row used at the top of a card.

    Args:
        title: Card title.
        subtitle: Optional caption.
        icon: Optional Lucide icon name.

    Returns:
        The title row.
    """
    return rx.hstack(
        *([rx.icon(icon, size=16, color="var(--hs-blue)")] if icon else []),
        rx.vstack(
            rx.text(title, weight="bold", size="3", letter_spacing="-0.01em", color="var(--hs-text)"),
            *([rx.text(subtitle, size="1", color="var(--hs-muted)")] if subtitle else []),
            spacing="0",
        ),
        align="center", spacing="2", margin_bottom="12px",
    )


def pill(text: Any, tone: Any) -> rx.Component:
    """
    A coloured status pill.

    Args:
        text: Pill label (str or Var).
        tone: "good", "info", "warn" or "bad" (str or Var).

    Returns:
        The pill.
    """
    return rx.box(rx.box(class_name=f"hs-dot hs-dot-{tone}", width="6px", height="6px"), text,
                  class_name=f"hs-pill hs-tone-{tone}")


def kpi_card(item: Any) -> rx.Component:
    """
    One KPI metric card (big tabular number with tight tracking).

    Args:
        item: Dictionary Var with title, value, unit, caption, pill and tone.

    Returns:
        The KPI card.
    """
    return card(
        rx.vstack(
            rx.hstack(
                rx.text(item["title"], size="2", weight="medium", color="var(--hs-muted)"),
                pill(item["pill"], item["tone"]),
                justify="between", align="center", width="100%", spacing="2",
            ),
            rx.hstack(
                rx.text(item["value"], class_name="hs-num", font_size="44px", font_weight="700",
                        letter_spacing="-0.045em", line_height="1", color="var(--hs-text)"),
                rx.text(item["unit"], size="2", color="var(--hs-muted)", padding_bottom="4px"),
                align="end", spacing="2",
            ),
            rx.text(item["caption"], size="1", color="var(--hs-muted)", class_name="hs-num"),
            spacing="3", width="100%",
        ),
    )


def stat_card(item: Any) -> rx.Component:
    """
    Compact statistic card used on the Analytics page.

    Args:
        item: Dictionary Var with title, value and caption.

    Returns:
        The stat card.
    """
    return card(
        rx.vstack(
            rx.text(item["title"], size="1", weight="medium", color="var(--hs-muted)", text_transform="uppercase",
                    letter_spacing="0.04em"),
            rx.text(item["value"], class_name="hs-num", font_size="26px", font_weight="700",
                    letter_spacing="-0.03em", color="var(--hs-text)", line_height="1.1"),
            rx.text(item["caption"], size="1", color="var(--hs-muted)", class_name="hs-num"),
            spacing="1",
        ),
        padding="18px 20px",
    )


def chart(figure: Any) -> rx.Component:
    """
    Responsive Plotly chart with the toolbar hidden.

    Args:
        figure: Plotly figure Var from the state.

    Returns:
        The chart component.
    """
    return rx.plotly(data=figure, width="100%", config={"displayModeBar": False, "responsive": True},
                     use_resize_handler=True)


def table(headers: list[str], rows: Any, render_row: Any) -> rx.Component:
    """
    Minimal Apple-style table.

    Args:
        headers: Column titles.
        rows: List Var of row dictionaries.
        render_row: Function row -> ``rx.el.tr``.

    Returns:
        A horizontally scrollable table.
    """
    return rx.box(
        rx.el.table(
            rx.el.thead(rx.el.tr(*[rx.el.th(h) for h in headers])),
            rx.el.tbody(rx.foreach(rows, render_row)),
            class_name="hs-table",
        ),
        class_name="hs-scroll-x",
    )


def primary_button(label: str, icon: str, **props: Any) -> rx.Component:
    """
    Rounded Ocean Blue call-to-action button.

    Args:
        label: Button text.
        icon: Lucide icon name.
        **props: Event handlers and extra props.

    Returns:
        The button.
    """
    return rx.button(rx.icon(icon, size=15), label, radius="full", size="2",
                     style={"background": "var(--hs-blue)", "cursor": "pointer", "font_weight": "500"}, **props)


def secondary_button(label: str, icon: str, **props: Any) -> rx.Component:
    """
    Quiet grey pill button.

    Args:
        label: Button text.
        icon: Lucide icon name.
        **props: Event handlers and extra props.

    Returns:
        The button.
    """
    return rx.button(rx.icon(icon, size=15), label, radius="full", size="2", variant="soft", color_scheme="gray",
                     style={"cursor": "pointer", "font_weight": "500"}, **props)


def loading_guard(*children: rx.Component) -> rx.Component:
    """
    Show a spinner until the state has loaded data from SQLite.

    Args:
        *children: Content to show once loaded.

    Returns:
        The guarded content.
    """
    return rx.cond(
        AppState.loaded,
        rx.fragment(*children),
        rx.center(rx.spinner(size="3"), padding="80px", width="100%"),
    )
