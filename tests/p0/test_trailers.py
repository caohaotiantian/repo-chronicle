from repo_chronicle.git.extractor import parse_trailers


def test_parse_trailers_basic() -> None:
    body = """Auth service returns inconsistent status.

Constraint: No token introspection
Rejected: Extend TTL | security
Confidence: high
"""
    clean, trailers = parse_trailers(body)
    assert "Auth service" in clean
    keys = {t.key for t in trailers}
    assert "Constraint" in keys
    assert "Rejected" in keys
    assert "Confidence" in keys
    assert any(t.value == "high" for t in trailers if t.key == "Confidence")


def test_parse_trailers_none() -> None:
    clean, trailers = parse_trailers("just a body\nwith lines")
    assert clean.startswith("just")
    assert trailers == []


def test_parse_trailers_requires_blank_line() -> None:
    # No blank line before Key: value → not trailers
    body = "See note below\nNote: this is prose not a trailer"
    clean, trailers = parse_trailers(body)
    assert trailers == []
    assert "Note:" in clean
