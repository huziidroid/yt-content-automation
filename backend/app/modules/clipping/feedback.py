"""Offline experiment only. No access to stored reports."""

from collections import defaultdict
from statistics import mean


def adjustments(rows):
    # Average repeats within each recording. One prolific recording gets one vote per hook.
    samples = defaultdict(list)
    for hook, retention, asset in rows:
        if hook:
            samples[hook, asset].append(min(retention, 100))
    groups = defaultdict(dict)
    for (hook, asset), values in samples.items():
        groups[hook][asset] = mean(values)
    changes = {}
    for hook, group in groups.items():
        if len(group) < 3:
            continue
        others = defaultdict(list)
        for name, alternative in groups.items():
            if name != hook:
                for asset, value in alternative.items():
                    others[asset].append(value)
        if len(others) >= 3:
            baseline = mean(mean(values) for values in others.values())
            changes[hook] = max(-4, min(4, round((mean(group.values()) - baseline) / 6)))
    return changes
