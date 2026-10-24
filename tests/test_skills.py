import pytest

from agent_project.tools.skills import list_skills, load_skill


def test_list_skills() -> None:
    assert set(list_skills()) == {"complaints", "order_inquiries", "reply_style"}


def test_load_known_skill() -> None:
    result = load_skill("reply_style")
    assert result["ok"]
    assert "Best regards" in result["instructions"]


@pytest.mark.parametrize("name", ["unknown", "../.env", "reply_style.md"])
def test_load_skill_rejects_names_outside_allowlist(name: str) -> None:
    assert load_skill(name)["code"] == "not_found"
