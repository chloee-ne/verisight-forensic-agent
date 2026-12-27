from __future__ import annotations

import unittest
from html.parser import HTMLParser
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs" / "index.html"


class PageInspector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.elements: list[tuple[str, dict[str, str | None]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.elements.append((tag, dict(attrs)))


class WorkspaceAccessibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.html = PAGE.read_text(encoding="utf-8")
        parser = PageInspector()
        parser.feed(cls.html)
        cls.elements = parser.elements

    def test_tabs_expose_selected_state_and_labelled_tabpanel(self) -> None:
        tabs = [
            attrs
            for tag, attrs in self.elements
            if tag == "button" and attrs.get("role") == "tab"
        ]
        self.assertEqual(5, len(tabs), "Expected five investigation tabs.")
        self.assertEqual(1, sum(attrs.get("aria-selected") == "true" for attrs in tabs))
        for attrs in tabs:
            self.assertTrue(attrs.get("id"))
            self.assertEqual("tabContent", attrs.get("aria-controls"))
            self.assertIn(attrs.get("aria-selected"), {"true", "false"})
            self.assertIn(attrs.get("tabindex"), {"0", "-1"})

        panels = [
            attrs
            for tag, attrs in self.elements
            if attrs.get("id") == "tabContent"
        ]
        self.assertEqual(1, len(panels))
        self.assertEqual("tabpanel", panels[0].get("role"))
        self.assertEqual("tab-checklist", panels[0].get("aria-labelledby"))
        self.assertEqual("0", panels[0].get("tabindex"))

    def test_tabs_support_arrow_home_and_end_navigation(self) -> None:
        self.assertIn('event.key === "ArrowRight"', self.html)
        self.assertIn('event.key === "ArrowLeft"', self.html)
        self.assertIn('event.key === "Home"', self.html)
        self.assertIn('event.key === "End"', self.html)
        self.assertIn("button.tabIndex = selected ? 0 : -1;", self.html)

    def test_run_dialog_has_description_and_keyboard_focus_management(self) -> None:
        dialogs = [
            attrs
            for tag, attrs in self.elements
            if attrs.get("id") == "startRunModal"
        ]
        self.assertEqual(1, len(dialogs))
        self.assertEqual("true", dialogs[0].get("aria-modal"))
        self.assertEqual("startRunTitle", dialogs[0].get("aria-labelledby"))
        self.assertEqual("startRunDescription", dialogs[0].get("aria-describedby"))
        self.assertIn('document.getElementById("turnsInput").focus()', self.html)
        self.assertIn('event.key === "Escape"', self.html)
        self.assertIn("focusIsOutside", self.html)
        self.assertIn("returnFocusTarget.focus()", self.html)

    def test_toast_messages_use_a_polite_live_region(self) -> None:
        toasts = [
            attrs
            for tag, attrs in self.elements
            if attrs.get("id") == "toastContainer"
        ]
        self.assertEqual(1, len(toasts))
        self.assertEqual("status", toasts[0].get("role"))
        self.assertEqual("polite", toasts[0].get("aria-live"))

    def test_keyboard_focus_and_visual_filter_state_are_exposed(self) -> None:
        self.assertIn("button:focus-visible", self.html)
        filters = [
            attrs
            for tag, attrs in self.elements
            if tag == "button" and "filter-btn" in (attrs.get("class") or "").split()
        ]
        self.assertEqual(4, len(filters))
        self.assertEqual(1, sum(attrs.get("aria-pressed") == "true" for attrs in filters))
        for attrs in filters:
            self.assertIn(attrs.get("aria-pressed"), {"true", "false"})
        self.assertIn('b.setAttribute("aria-pressed", String(selected))', self.html)

    def test_narrow_viewports_keep_toasts_within_the_viewport(self) -> None:
        self.assertIn("@media (max-width: 640px)", self.html)
        self.assertIn(
            ".toast-container { left: 12px; right: 12px; bottom: 12px; max-width: none; }",
            self.html,
        )
        self.assertIn("overflow-wrap: anywhere;", self.html)

    def test_preview_actions_remain_explicitly_simulated(self) -> None:
        self.assertIn("Simulate Run (Preview Only)", self.html)
        self.assertIn("Simulate Answer", self.html)
        self.assertIn("Simulate Approval", self.html)
        self.assertIn("Simulate Rejection", self.html)
        self.assertIn("not sent to the agent and is not saved", self.html)
        self.assertIn("no real memo sign-off was recorded", self.html)


if __name__ == "__main__":
    unittest.main()
