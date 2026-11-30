"""Risk–coverage metrics for keep-on-a-cheaper-model routing decisions (stdlib only).

A router scores each prompt with P(the cheaper model's answer is correct) and keeps the
highest-scored prompts on the cheaper model. Coverage is the share kept; risk is the error
rate among kept prompts. Thresholds can only fall between distinct scores, so tied scores
are kept or escalated together; inside a tie, errors are spread evenly (the expectation over
random tie-breaking).
"""


def _groups(scores, correct):
    """(group size, errors) per distinct score, highest score first."""
    if len(scores) != len(correct) or not scores:
        raise ValueError('scores and outcomes must be non-empty and the same length')
    by = {}
    for s, c in zip(scores, correct):
        size, errors = by.get(s, (0, 0))
        by[s] = (size + 1, errors + (not c))
    return [(s, *by[s]) for s in sorted(by, reverse=True)]


def aurc(scores, correct):
    """Area under the risk–coverage curve: mean risk over coverage steps 1/n .. n/n (lower is better)."""
    n = len(scores)
    total, kept, errors = 0.0, 0, 0
    for _, size, err in _groups(scores, correct):
        for j in range(1, size + 1):
            total += (errors + err * j / size) / (kept + j)
        kept += size
        errors += err
    return total / n


def oracle_aurc(correct):
    """Best achievable AURC: every correct prompt ranked first."""
    return aurc([1.0 if c else 0.0 for c in correct], correct)


def boundary_points(scores, correct):
    """Achievable operating points: (threshold, coverage, risk) after each distinct score."""
    n, kept, errors, out = len(scores), 0, 0, []
    for score, size, err in _groups(scores, correct):
        kept += size
        errors += err
        out.append((score, kept / n, errors / kept))
    return out


def coverage_at_accuracy(scores, correct, target):
    """Largest achievable coverage whose kept accuracy >= target, with its threshold (or None)."""
    best = None
    for threshold, coverage, risk in boundary_points(scores, correct):
        if 1 - risk >= target - 1e-12:
            best = {'coverage': coverage, 'threshold': threshold, 'kept_accuracy': 1 - risk}
    return best or {'coverage': 0.0, 'threshold': None, 'kept_accuracy': None}


def summary(scores, correct, targets=(0.90, 0.95)):
    base_risk = sum(not c for c in correct) / len(correct)
    value = aurc(scores, correct)
    best = oracle_aurc(correct)
    return {'n': len(correct), 'overall_accuracy': 1 - base_risk,
            'aurc': value, 'random_aurc': base_risk, 'oracle_aurc': best,
            # 0 = no better than random ordering, 1 = perfect ordering.
            'aurc_skill': (base_risk - value) / (base_risk - best) if base_risk > best else None,
            'coverage_at_accuracy': {f'{t:.2f}': coverage_at_accuracy(scores, correct, t) for t in targets}}
