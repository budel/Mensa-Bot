"""Tests for message.Message (Teams webhook wrapper)."""

import message as message_module
from message import Message


class TestValidity:
    def test_empty_or_missing_hook_is_invalid(self):
        assert not Message(None).isValid()
        assert not Message("").isValid()

    def test_hook_is_valid(self):
        assert Message("https://example.org/hook").isValid()


class TestSections:
    def test_add_section_appends(self):
        msg = Message("https://example.org/hook")
        msg.addSection("erster")
        msg.addSection("zweiter")
        assert msg.text == "ersterzweiter"

    def test_sections_are_not_shared_between_instances(self):
        a = Message("https://a.example.org")
        a.addSection("nur a")
        b = Message("https://b.example.org")
        b.addSection("nur b")
        assert a.text == "nur a"
        assert b.text == "nur b"


class TestSend:
    def test_send_posts_text_as_json(self, monkeypatch):
        calls = {}

        class FakeResponse:
            status_code = 200
            content = b"ok"

        def fake_post(url, json=None, headers=None, timeout=None):
            calls.update(url=url, json=json, headers=headers, timeout=timeout)
            return FakeResponse()

        monkeypatch.setattr(message_module.requests, "post", fake_post)
        msg = Message("https://example.org/hook")
        msg.addSection("Speiseplan")
        msg.send()
        assert calls["url"] == "https://example.org/hook"
        assert calls["json"] == {"text": "Speiseplan"}
        assert calls["headers"] == {"Content-Type": "application/json"}
