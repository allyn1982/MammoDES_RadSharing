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

@lru_cache(maxsize=None)
def matched_rvu_weights():
    mix = pd.read_csv(PROJECT_DIR / "data" / f"exam_percent_rvu_Site_1.csv").set_index("exam_type_rvu")
    amounts = exam_type_rvu_dict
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


def outcomes(records):
    """Same completed-visit cohort for all four outcomes, 07:00 to 17:00."""
    weights = matched_rvu_weights()
    visits = exams = 0
    wait = rvu = 0.0
    for row in records:
        if row['exit_system_ts'] >= 10:
            continue
        visits += 1
        wait += row['wait_minutes']
        exam = row['patient_type']
        exams += len(EXAM_COMPONENTS.get(exam, (exam,)))
        hour = int(row['arrival_ts']) + 7
        if exam.startswith('screen + '):
            rvu += weights[hour]['screen']
            hour = row['dx_hour']
            exam = exam[len('screen + '):]
        rvu += weights[hour][exam]
    return dict(patient_visit_volume=visits, exam_volume=exams,
                mean_wait_minutes=wait / visits if visits else float('nan'),
                total_rvu=rvu)

