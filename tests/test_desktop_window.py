"""The Linux desktop window: a loading page stays hidden until it is drawn.

GTK isn't installed where the tests run, so it is replaced by mocks.
"""

import importlib.util
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest.mock import MagicMock

import pytest

SCRIPT = Path(__file__).parent.parent / "release" / "linux" / "notebook-plus-window"


@pytest.fixture
def module(monkeypatch):
    repository = MagicMock()
    repository.Gtk.ApplicationWindow = type("ApplicationWindow", (), {})
    repository.Gtk.Application = type("Application", (), {})
    repository.GLib.get_user_special_dir.return_value = "/tmp"
    repository.GLib.timeout_add_seconds.return_value = 7
    monkeypatch.setitem(sys.modules, "gi", MagicMock())
    monkeypatch.setitem(sys.modules, "gi.repository", repository)
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    loader = SourceFileLoader("notebook_plus_window", str(SCRIPT))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec
    loaded = importlib.util.module_from_spec(spec)
    loader.exec_module(loaded)
    return loaded


@pytest.fixture
def window(module):
    window = module.NotebookWindow.__new__(module.NotebookWindow)
    for name in ("web", "stack", "spinner", "headline", "detail", "retry"):
        setattr(window, name, MagicMock())
    window.web.get_uri.return_value = "about:blank"
    window.pending_page = None
    window.ready_timer = 0
    return window


def shown(window):
    calls = window.stack.set_visible_child_name.call_args_list
    return [call.args[0] for call in calls]


def test_the_first_page_shows_only_once_it_is_ready(module, window):
    window.show_notebook()
    window.web.load_uri.assert_called_once_with(module.START_PAGE)
    assert shown(window) == []

    window.on_page_ready(None, MagicMock())
    assert shown(window) == ["web"]
    window.web.set_background_color.assert_called_once()

    # Later pages (a reload, a link) don't touch what is shown.
    window.on_page_ready(None, MagicMock())
    assert shown(window) == ["web"]


def test_a_page_that_never_reports_ready_is_shown_after_a_while(module, window):
    window.show_notebook()
    seconds, callback = module.GLib.timeout_add_seconds.call_args.args
    assert seconds == module.READY_TIMEOUT
    assert callback() is False
    assert shown(window) == ["web"]


def test_an_error_while_waiting_stays_on_screen(module, window):
    window.show_notebook()
    window.show_status("It isn't answering", error=True)
    module.GLib.source_remove.assert_called_once_with(7)
    window.on_page_ready(None, MagicMock())
    assert shown(window) == ["status"]


def test_a_page_that_is_already_loaded_shows_at_once(window):
    window.web.get_uri.return_value = "http://127.0.0.1:8502/notebooks"
    window.show_notebook()
    window.web.load_uri.assert_not_called()
    assert shown(window) == ["web"]
