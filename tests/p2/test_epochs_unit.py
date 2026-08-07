from repo_chronicle.analyze.epochs import CommitLite, segment_epochs


def test_gap_splits_epochs() -> None:
    day = 86400
    commits = [
        CommitLite("a", 0, "one"),
        CommitLite("b", 10, "two"),
        CommitLite("b2", 20, "two-b"),
        CommitLite("c", 50 * day, "three"),
        CommitLite("d", 50 * day + 10, "four"),
        CommitLite("e", 50 * day + 20, "five"),
    ]
    epochs = segment_epochs(commits, gap_days=45)
    assert len(epochs) == 2
    assert epochs[0].id == "epoch-0"
    assert epochs[1].id == "epoch-1"


def test_tiny_epoch_merged() -> None:
    day = 86400
    commits = [
        CommitLite("a", 0, "one"),
        CommitLite("b", 10, "two"),
        CommitLite("c", 20, "three"),
        CommitLite("d", 50 * day, "lonely"),  # tiny epoch alone
    ]
    epochs = segment_epochs(commits, gap_days=45)
    # lonely single commit merges into previous
    assert len(epochs) == 1
