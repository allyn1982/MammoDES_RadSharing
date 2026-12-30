import numpy as np
from scipy import stats
from pathlib import Path
from functools import lru_cache
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parent

# January 2025 CMS Physician Fee Schedule (RVU25A), before GPCI adjustment.
# Biopsy uses facility practice expense and includes the post-biopsy mammogram.
EXAM_RVU_COMPONENTS = {
    "Screen Mammo 0.76": (0.76, 3.04, 0.05),
    "Screen Mammo 0.6": (0.60, 0.94, 0.03),
    "Dx Mammo 1.68": (1.00 + 0.68, 3.69 + 1.81, 0.06 + 0.05),
    "Dx Mammo 0": (0.0, 0.0, 0.0),
    "Dx Mammo 1": (1.00, 3.69, 0.06),
    "Dx Mammo 0.81": (0.81, 2.90, 0.06),
    "Dx US 0.68": (0.68, 1.81, 0.05),
    "Screen US 0.73": (0.73, 2.28, 0.05),
    "Bx US 3.91": (3.10 + 0.81, 1.13 + 2.90, 0.30 + 0.06),
    "Bx Mammo 4.1": (3.29 + 0.81, 1.20 + 2.90, 0.33 + 0.06),
    "Bx MRI 4.45": (3.64 + 0.81, 1.33 + 2.90, 0.33 + 0.06),
    "MRI 1.6": (1.60, 4.96, 0.09),
    "MRI 1.45": (1.45, 4.92, 0.08),
    "MRI 2.3": (2.30, 7.95, 0.16),
    "MRI 2.1": (2.10, 7.97, 0.15),
}
exam_type_rvu_dict = {exam: sum(parts) for exam, parts in EXAM_RVU_COMPONENTS.items()}

# CY 2025, locality 18. Order: physician work, practice expense, malpractice.
LA_GPCI_2025 = (1.042, 1.194, 0.690)
CONVERSION_FACTOR_2025 = 32.3465
adjusted_rvus = {
    exam: sum(rv * index for rv, index in zip(parts, LA_GPCI_2025))
    for exam, parts in EXAM_RVU_COMPONENTS.items()
}


@lru_cache(maxsize=None)
def matched_rvu_weights(site='Site_1', *, adjusted=False):
    mix = pd.read_csv(PROJECT_DIR / "data" / f"exam_percent_rvu_{site}.csv").set_index("exam_type_rvu")
    amounts = adjusted_rvus if adjusted else exam_type_rvu_dict
    values = pd.Series(amounts)
    result = {}
    for hour in range(7, 17):
        weights = mix[f"h_{hour}"]
        expected = {}
        for exam, prefix in (("screen", "Screen Mammo "), ("dx mammo", "Dx Mammo "), ("mri", "MRI ")):
            variants = values.loc[values.index.str.startswith(prefix)]
            variant_weights = weights.reindex(variants.index)
            total = variant_weights.sum()
            expected[exam] = (variants * variant_weights).sum() / total if total > 0 else variants.mean()
        expected.update({
            "dx us": amounts["Dx US 0.68"],
            "screen us": amounts["Screen US 0.73"],
            "us bx": amounts["Bx US 3.91"],
            "mammo bx": amounts["Bx Mammo 4.1"],
            "mri-guided bx": amounts["Bx MRI 4.45"],
        })
        expected["dx mammo us"] = expected["dx mammo"] + expected["dx us"]
        result[hour] = expected
    return result

EXAM_COMPONENTS = {
    "dx mammo us": ("dx mammo", "dx us"),
    "screen + dx mammo": ("screen", "dx mammo"),
    "screen + dx us": ("screen", "dx us"),
    "screen + dx mammo us": ("screen", "dx mammo", "dx us"),
}


def outcomes(records, *, site="Site_1", serve_all=False):
    """Count visits completed before 17:00 or all completed visits including overtime."""
    weights = matched_rvu_weights(site)
    geographic = matched_rvu_weights(site, adjusted=True)
    adjusted_total = 0.0
    visits = exams = 0
    wait = rvu = operating_hours = 0.0
    for row in records:
        if not serve_all and row['exit_system_ts'] >= 10:
            continue
        operating_hours = max(operating_hours, row['exit_system_ts'])
        visits += 1
        wait += row['wait_minutes']
        exam = row['patient_type']
        exams += len(EXAM_COMPONENTS.get(exam, (exam,)))
        hour = int(row['arrival_ts']) + 7
        if exam.startswith('screen + '):
            rvu += weights[hour]['screen']
            adjusted_total += geographic[hour]['screen']
            hour = row['dx_hour']
            exam = exam[len('screen + '):]
        rvu += weights[hour][exam]
        adjusted_total += geographic[hour][exam]
    return dict(patient_visit_volume=visits, exam_volume=exams,
                mean_wait_minutes=wait / visits if visits else float('nan'),
                total_rvu=rvu, operating_hours=operating_hours,
                gpci_adjusted_rvu=adjusted_total,
                medicare_fee_usd=adjusted_total * CONVERSION_FACTOR_2025)



def exact_paired_wilcoxon(differences):
    # Same two-sided signed-rank test as NC. Count rank sums without
    # enumerating all sign assignments. Doubled ranks handle ties exactly.
    delta = np.round(np.asarray(differences, dtype=float), 9)
    delta = delta[delta != 0]
    if not len(delta):
        return 1.0
    ranks = (2 * stats.rankdata(abs(delta))).astype(int)
    observed = min(ranks[delta > 0].sum(), ranks[delta < 0].sum())
    counts = {0: 1}
    for rank in ranks:
        for total, count in list(counts.items()):
            if total + rank <= observed:
                counts[total + rank] = counts.get(total + rank, 0) + count
    return min(1.0, 2 * sum(counts.values()) / (2 ** len(delta)))


def compare_workflows(daily):
    if set(daily.workflow) != {'sharing', 'no_sharing'}:
        raise ValueError('Expected only sharing and no_sharing')
    paired = daily.set_index(['seed', 'day', 'workflow'], verify_integrity=True)
    local = paired.xs('no_sharing', level='workflow').sort_index()
    shared = paired.xs('sharing', level='workflow').sort_index()
    if not local.index.equals(shared.index):
        raise ValueError('Sharing and no sharing must have matching seeds and days')
    rows = []
    for metric in local:
        # Exclude an undefined daily wait from both sides of that pair.
        matched = pd.concat([local[metric], shared[metric]], axis=1).dropna()
        means = matched.groupby(level='seed').mean()
        b, s = means.iloc[:, 0], means.iloc[:, 1]
        diff = s - b
        n = len(diff)
        change = diff.mean()
        margin = stats.t.ppf(.975, n - 1) * diff.std(ddof=1) / np.sqrt(n) if n > 1 else np.nan
        rows.append(dict(outcome=metric, local_mean=b.mean(), local_sd=b.std(ddof=1),
                         shared_mean=s.mean(), shared_sd=s.std(ddof=1),
                         change=change, change_pct=100 * change / b.mean() if b.mean() else np.nan,
                         ci_low=change - margin, ci_high=change + margin,
                         p_value=exact_paired_wilcoxon(diff) if n > 1 else np.nan))
    table = pd.DataFrame(rows).set_index('outcome')
    # For mean_wait_minutes this sums daily means, not total patient minutes.
    table['annual_change_260d'] = 260 * table['change']
    return table
