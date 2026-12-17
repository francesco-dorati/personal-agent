import reflex as rx

config = rx.Config(
    app_name="personal_agent_app",
    telemetry_enabled=False,
    show_built_with_reflex=False,
    # Only this computer can open it, never the local network.
    backend_host="127.0.0.1",
    plugins=[
        rx.plugins.RadixThemesPlugin(
            theme=rx.theme(appearance="dark", accent_color="orange", gray_color="sand",
                           radius="medium", has_background=True),
        ),
    ],
    disable_plugins=[rx.plugins.SitemapPlugin],
)
