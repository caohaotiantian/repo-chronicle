from repo_chronicle.platforms.detect import parse_remote_url


def test_github_https() -> None:
    ref = parse_remote_url("https://github.com/acme/demo.git")
    assert ref is not None
    assert ref.platform == "github"
    assert ref.owner == "acme"
    assert ref.name == "demo"


def test_github_ssh() -> None:
    ref = parse_remote_url("git@github.com:acme/demo.git")
    assert ref is not None
    assert ref.platform == "github"


def test_gitcode() -> None:
    ref = parse_remote_url("https://gitcode.com/org/proj.git")
    assert ref is not None
    assert ref.platform == "gitcode"
    assert ref.owner == "org"
    assert ref.name == "proj"


def test_atomgit_as_gitcode_family() -> None:
    ref = parse_remote_url("https://atomgit.com/openJiuwen/jiuwenswarm.git")
    assert ref is not None
    assert ref.platform == "gitcode"
    assert ref.owner == "openJiuwen"
    assert ref.name == "jiuwenswarm"


def test_unknown() -> None:
    assert parse_remote_url("https://example.com/a/b.git") is None
