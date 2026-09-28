from pathlib import Path

import lint
from conftest import GOOD_SKILL, write

FACTS = lint.Facts(
    provider_types={"stripe", "paypal", "sendgrid"},
    field_types={"string", "integer", "float", "boolean", "email"},
    env_vars={"OPENAI_API_KEY"},
)


def codes(problems):
    return sorted(p.code for p in problems if p.severity == lint.ERROR)


def skill(kit: Path, text: str, name: str = "kirak-example") -> None:
    write(kit / "src" / "skills" / name / "SKILL.md", text)


def test_valid_kit_has_no_errors(kit):
    assert codes(lint.lint(kit, FACTS)) == []


def test_missing_facts_is_a_warning(kit):
    problems = lint.lint(kit, None)
    assert codes(problems) == []
    assert "facts_unchecked" in [p.code for p in problems]


def test_frontmatter_missing(kit):
    skill(kit, GOOD_SKILL.split("---\n", 2)[2])
    assert "frontmatter_missing" in codes(lint.lint(kit, FACTS))


def test_name_must_match_folder_and_prefix(kit):
    skill(kit, GOOD_SKILL.replace("name: kirak-example", "name: example"))
    assert {"name_mismatch", "name_format"} <= set(codes(lint.lint(kit, FACTS)))


def test_unknown_frontmatter_key(kit):
    skill(kit, GOOD_SKILL.replace("name: kirak-example", "name: kirak-example\nmodel: opus"))
    assert "frontmatter_key" in codes(lint.lint(kit, FACTS))


def test_description_required_and_bounded(kit):
    skill(kit, GOOD_SKILL.replace("description: Use when testing the kit. Shows the expected skill shape.", "description:"))
    assert "description_missing" in codes(lint.lint(kit, FACTS))
    skill(kit, GOOD_SKILL.replace("Shows the expected skill shape.", "x" * 1100))
    assert "description_length" in codes(lint.lint(kit, FACTS))


def test_verify_section_required(kit):
    skill(kit, GOOD_SKILL.replace("## Verify", "## Check"))
    assert "verify_missing" in codes(lint.lint(kit, FACTS))


def test_required_includes(kit):
    skill(kit, GOOD_SKILL.replace("<!-- kirak:include kirak-first -->", ""))
    assert "include_missing" in codes(lint.lint(kit, FACTS))


def test_unknown_include(kit):
    skill(kit, GOOD_SKILL.replace("# Example", "# Example\n\n<!-- kirak:include nope -->"))
    assert "include_unknown" in codes(lint.lint(kit, FACTS))


def test_non_ascii(kit):
    skill(kit, GOOD_SKILL.replace("# Example", "# Example \u2014 dash"))
    assert "ascii" in codes(lint.lint(kit, FACTS))


def test_raw_sql_only_in_guardrail_snippet(kit):
    assert codes(lint.lint(kit, FACTS)) == []  # kirak-first.md names it to forbid it
    skill(kit, GOOD_SKILL.replace("# Example", "# Example\n\nUse `kirak.execute_query()` for reports."))
    assert "raw_sql" in codes(lint.lint(kit, FACTS))


def test_pointing_into_kirak_code(kit):
    skill(kit, GOOD_SKILL.replace("# Example", "# Example\n\nOpen .venv/Lib/site-packages/kirak/core/access.py."))
    assert "kirak_edit" in codes(lint.lint(kit, FACTS))


def test_copied_env_var(kit):
    skill(kit, GOOD_SKILL.replace("# Example", "# Example\n\nSet KIRAK_PAYMENT_MAIN_SECRET_KEY."))
    assert "copied_env_var" in codes(lint.lint(kit, FACTS))
    skill(kit, GOOD_SKILL.replace("# Example", "# Example\n\nSet OPENAI_API_KEY."))
    assert "copied_env_var" in codes(lint.lint(kit, FACTS))


def test_copied_provider_table(kit):
    table = "| Provider | Use |\n|---|---|\n| stripe or paypal | cards |\n"
    skill(kit, GOOD_SKILL.replace("# Example", f"# Example\n\n{table}"))
    assert "copied_provider_table" in codes(lint.lint(kit, FACTS))


def test_one_provider_name_in_prose_is_fine(kit):
    skill(kit, GOOD_SKILL.replace("# Example", "# Example\n\nFor example, the developer asks for Stripe."))
    assert codes(lint.lint(kit, FACTS)) == []


def test_copied_field_types(kit):
    skill(kit, GOOD_SKILL.replace("# Example", "# Example\n\nTypes: `string`, `integer`, `float`, `boolean`."))
    assert "copied_field_types" in codes(lint.lint(kit, FACTS))


def test_facts_from_catalog():
    data = {
        "modules": [{"provider_kinds": [{"providers": [{"type": "stripe"}, {"type": "paypal"}]}]},
                    {"provider_kinds": []}],
        "core": {"field_types": ["string", "integer"]},
        "ai_model_providers": [{"api_key_env": ["OPENAI_API_KEY"]}],
    }
    facts = lint.facts_from_catalog(data)
    assert facts.provider_types == {"stripe", "paypal"}
    assert facts.field_types == {"string", "integer"}
    assert facts.env_vars == {"OPENAI_API_KEY"}


def test_json_output_and_exit_code(kit, capsys):
    skill(kit, GOOD_SKILL.replace("## Verify", "## Check"))
    exit_code = lint.main(["--root", str(kit), "--json", "--kirak", "no-such-kirak-command"])
    out = capsys.readouterr().out
    assert exit_code == 1
    assert '"ok": false' in out and "verify_missing" in out


def test_commands_must_not_be_model_invocable(kit):
    write(kit / "src" / "commands" / "x.md", "---\ndescription: X\n---\nDo x.\n")
    assert "command_model_invocable" in codes(lint.lint(kit, FACTS))
    write(kit / "src" / "commands" / "x.md", "---\ndisable-model-invocation: true\ndescription: X\n---\nDo x.\n")
    assert codes(lint.lint(kit, FACTS)) == []
