from repo_chronicle.git.scale import plan_scale


def test_full_for_small_repo() -> None:
    plan = plan_scale(100, {"git": {}, "animation": {}})
    assert plan.mode == "full"
    assert plan.sample_every_n_commits == 1


def test_sampled_for_huge_repo() -> None:
    plan = plan_scale(
        100_000,
        {
            "git": {"auto_sample_threshold": 20_000},
            "animation": {"max_paths": 1500},
        },
    )
    assert plan.mode == "sampled"
    assert plan.sample_every_n_commits >= 5
    assert plan.max_paths == 1500


def test_capped_max_commits() -> None:
    plan = plan_scale(10_000, {"git": {"max_commits": 5000}, "animation": {}})
    assert plan.mode == "capped"
    assert plan.max_commits == 5000
