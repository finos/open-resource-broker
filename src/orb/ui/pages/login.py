"""Login page for the local admin account."""

from __future__ import annotations

import reflex as rx

from ..state import AuthState


def login_page() -> rx.Component:
    """Render the password form. The password is sent to the backend, never stored in state."""
    return rx.center(
        rx.card(
            rx.form(
                rx.vstack(
                    rx.heading("Log in to ORB", size="6"),
                    rx.text("Sign in with the admin password.", size="2", color_scheme="gray"),
                    rx.input(
                        name="password",
                        type="password",
                        placeholder="Admin password",
                        custom_attrs={"autoComplete": "current-password"},
                        required=True,
                        max_length=1024,
                        width="100%",
                    ),
                    rx.cond(
                        AuthState.login_error != "",
                        rx.callout(AuthState.login_error, color_scheme="red", width="100%"),
                    ),
                    rx.button(
                        "Log in",
                        type="submit",
                        loading=AuthState.login_busy,
                        width="100%",
                    ),
                    spacing="4",
                    width="100%",
                ),
                on_submit=AuthState.login,
                reset_on_submit=True,
            ),
            width="22rem",
        ),
        min_height="100vh",
    )
