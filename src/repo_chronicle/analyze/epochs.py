"""Epoch segmentation — docs/contracts/analysis.md v1."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CommitLite:
    sha: str
    authored_at: int
    summary: str


@dataclass
class EpochDraft:
    id: str
    rank: int
    start_at: int
    end_at: int
    title: str | None = None


def segment_epochs(
    commits: list[CommitLite],
    *,
    gap_days: int = 45,
    tag_boundaries: list[int] | None = None,
) -> list[EpochDraft]:
    """Split commits into epochs by time gaps and optional tag timestamps.

    Commits must be sorted ascending by authored_at.
    """
    if not commits:
        return []

    ordered = sorted(commits, key=lambda c: (c.authored_at, c.sha))
    gap_sec = gap_days * 86400
    boundaries = set(tag_boundaries or [])

    # Find cut indices (start of new epoch)
    cuts = [0]
    for i in range(1, len(ordered)):
        prev_t = ordered[i - 1].authored_at
        cur_t = ordered[i].authored_at
        if cur_t - prev_t >= gap_sec:
            cuts.append(i)
        elif cur_t in boundaries or prev_t in boundaries:
            # tag on either side of edge
            if cur_t in boundaries:
                cuts.append(i)

    cuts = sorted(set(cuts))
    epochs: list[EpochDraft] = []
    for rank, start_i in enumerate(cuts):
        end_i = cuts[rank + 1] - 1 if rank + 1 < len(cuts) else len(ordered) - 1
        chunk = ordered[start_i : end_i + 1]
        if not chunk:
            continue
        epochs.append(
            EpochDraft(
                id=f"epoch-{rank}",
                rank=rank,
                start_at=chunk[0].authored_at,
                end_at=chunk[-1].authored_at,
            )
        )

    # Merge epochs with fewer than 3 commits into neighbor
    return _merge_tiny(epochs, ordered, min_commits=3)


def _merge_tiny(
    epochs: list[EpochDraft], ordered: list[CommitLite], *, min_commits: int
) -> list[EpochDraft]:
    if len(epochs) <= 1:
        return epochs

    def count(e: EpochDraft) -> int:
        return sum(1 for c in ordered if e.start_at <= c.authored_at <= e.end_at)

    changed = True
    while changed and len(epochs) > 1:
        changed = False
        for i, e in enumerate(epochs):
            if count(e) >= min_commits:
                continue
            # merge into next if possible else previous
            if i + 1 < len(epochs):
                nxt = epochs[i + 1]
                merged = EpochDraft(
                    id=epochs[i].id,
                    rank=epochs[i].rank,
                    start_at=min(e.start_at, nxt.start_at),
                    end_at=max(e.end_at, nxt.end_at),
                )
                epochs = epochs[:i] + [merged] + epochs[i + 2 :]
            else:
                prev = epochs[i - 1]
                merged = EpochDraft(
                    id=prev.id,
                    rank=prev.rank,
                    start_at=min(prev.start_at, e.start_at),
                    end_at=max(prev.end_at, e.end_at),
                )
                epochs = epochs[: i - 1] + [merged]
            changed = True
            break

    # re-id ranks
    out: list[EpochDraft] = []
    for rank, e in enumerate(epochs):
        out.append(
            EpochDraft(
                id=f"epoch-{rank}",
                rank=rank,
                start_at=e.start_at,
                end_at=e.end_at,
                title=e.title,
            )
        )
    return out
