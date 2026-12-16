"""Reflex configuration for the HydroSight web UI (app package: reflex_ui/)."""

import reflex as rx

config = rx.Config(
    app_name="reflex_ui",
    plugins=[rx.plugins.RadixThemesPlugin(
            theme=rx.theme(appearance="light", accent_color="blue", gray_color="slate", radius="large"),
        ),
        rx.plugins.SitemapPlugin(),
    ],
)
