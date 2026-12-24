"""Pop-up messages: a title and what happened. (Given a `title`, rx.toast shows only that and drops
the message, so the reason of a failure was never seen.)"""
from __future__ import annotations

import reflex as rx


def _show(kind: str, message: str, title: str = "", **options):
    show = getattr(rx.toast, kind)
    return show(title, description=message, **options) if title and message else show(title or message, **options)


def success(message: str, title: str = "", **options):
    return _show("success", message, title, **options)


def info(message: str, title: str = "", **options):
    return _show("info", message, title, **options)


def warning(message: str, title: str = "", **options):
    return _show("warning", message, title, **options)


def error(message: str, title: str = "", **options):
    return _show("error", message, title, **{"duration": 10000, **options})
