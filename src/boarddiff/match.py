import math
from dataclasses import dataclass

from boarddiff.model import Component


@dataclass
class Pair:
    old: int | None
    new: int | None
    method: str


def match_components(old: list[Component], new: list[Component]) -> list[Pair]:
    pairs: list[Pair] = []
    unmatched_old = set(range(len(old)))
    unmatched_new = set(range(len(new)))

    _match_unique_key(
        old,
        new,
        unmatched_old,
        unmatched_new,
        pairs,
        key=lambda component: component.designator.strip(),
        method="designator",
    )
    _match_unique_key(
        old,
        new,
        unmatched_old,
        unmatched_new,
        pairs,
        key=lambda component: component.lcsc.strip() or component.uuid.strip(),
        method="lcsc",
    )
    _match_by_position(old, new, unmatched_old, unmatched_new, pairs)

    pairs.extend(Pair(old=index, new=None, method="unmatched") for index in sorted(unmatched_old))
    pairs.extend(Pair(old=None, new=index, method="unmatched") for index in sorted(unmatched_new))
    return pairs


def _match_unique_key(
    old: list[Component],
    new: list[Component],
    unmatched_old: set[int],
    unmatched_new: set[int],
    pairs: list[Pair],
    key,
    method: str,
) -> None:
    old_groups = _group_by_key(old, unmatched_old, key)
    new_groups = _group_by_key(new, unmatched_new, key)

    for value, old_indices in old_groups.items():
        new_indices = new_groups.get(value)
        if len(old_indices) != 1 or not new_indices or len(new_indices) != 1:
            continue
        old_index = old_indices[0]
        new_index = new_indices[0]
        pairs.append(Pair(old=old_index, new=new_index, method=method))
        unmatched_old.remove(old_index)
        unmatched_new.remove(new_index)


def _group_by_key(components: list[Component], indices: set[int], key) -> dict[str, list[int]]:
    groups: dict[str, list[int]] = {}
    for index in indices:
        value = key(components[index])
        if value:
            groups.setdefault(value, []).append(index)
    return groups


def _match_by_position(
    old: list[Component],
    new: list[Component],
    unmatched_old: set[int],
    unmatched_new: set[int],
    pairs: list[Pair],
) -> None:
    while True:
        candidates = _position_candidates(old, new, unmatched_old, unmatched_new)
        best = _nearest_mutual_pair(candidates)
        if best is None:
            return
        old_index, new_index, _ = best
        pairs.append(Pair(old=old_index, new=new_index, method="position"))
        unmatched_old.remove(old_index)
        unmatched_new.remove(new_index)


def _position_candidates(
    old: list[Component],
    new: list[Component],
    unmatched_old: set[int],
    unmatched_new: set[int],
) -> list[tuple[int, int, float]]:
    old_positions = {index: _coordinates(old[index]) for index in unmatched_old}
    new_positions = {index: _coordinates(new[index]) for index in unmatched_new}
    candidates = []
    for old_index, old_position in old_positions.items():
        if old_position is None:
            continue
        for new_index, new_position in new_positions.items():
            if new_position is None:
                continue
            distance = abs(old_position[0] - new_position[0]) + abs(
                old_position[1] - new_position[1]
            )
            if distance <= 500:
                candidates.append((old_index, new_index, distance))
    return candidates


def _nearest_mutual_pair(
    candidates: list[tuple[int, int, float]],
) -> tuple[int, int, float] | None:
    nearest_old: dict[int, tuple[float, int]] = {}
    nearest_new: dict[int, tuple[float, int]] = {}
    ambiguous_old: set[int] = set()
    ambiguous_new: set[int] = set()

    for old_index, new_index, distance in candidates:
        _update_nearest(nearest_old, ambiguous_old, old_index, new_index, distance)
        _update_nearest(nearest_new, ambiguous_new, new_index, old_index, distance)

    mutual = [
        (old_index, new_index, distance)
        for old_index, new_index, distance in candidates
        if old_index not in ambiguous_old
        and new_index not in ambiguous_new
        and nearest_old[old_index] == (distance, new_index)
        and nearest_new[new_index] == (distance, old_index)
    ]
    return min(mutual, key=lambda item: (item[2], item[0], item[1]), default=None)


def _update_nearest(
    nearest: dict[int, tuple[float, int]],
    ambiguous: set[int],
    index: int,
    counterpart: int,
    distance: float,
) -> None:
    current = nearest.get(index)
    if current is None:
        nearest[index] = (distance, counterpart)
    elif distance < current[0]:
        nearest[index] = (distance, counterpart)
        ambiguous.discard(index)
    elif distance == current[0]:
        ambiguous.add(index)


def _coordinates(component: Component) -> tuple[float, float] | None:
    try:
        x = float(component.attrs["x"])
        y = float(component.attrs["y"])
    except (KeyError, OverflowError, TypeError, ValueError):
        return None
    if not math.isfinite(x) or not math.isfinite(y):
        return None
    return x, y
