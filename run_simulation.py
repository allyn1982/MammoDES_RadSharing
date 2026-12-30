import argparse
import math
from functools import partial
from pathlib import Path
from typing import NamedTuple

import pandas as pd
import simpy
from numpy.random import default_rng

from params import exam_type_prob, load_no_show_rates, recall_diagnostic_type
from resources import MammoClinic_1SS
from clinic_wf_1ss import get_exam_1ss
from post_simulation_analysis import outcomes

PROJECT_DIR = Path(__file__).resolve().parent
DATA_DIR = PROJECT_DIR / "data"
OUTPUT_DIR = PROJECT_DIR / "output"
SEEDS = (826, 164, 715, 433, 349, 42, 1234, 2024, 0, 999)
RSS_DISTRIBUTION = (0.44, 0.28, 0.28)
RECALL_RATES = (0.06, 0.12, 0.18)

STAFFING = {
        "num_checkin_staff": 3,
        "num_public_wait_room": 20,
        "num_consent_staff": 1,
        "num_change_room": 3,
        "num_gowned_wait_room": 5,
        "num_scanner": 3,
        "num_us_machine": 2,
        "num_radiologist": 4,
}

class PlannedVisit(NamedTuple):
    arrival: float
    exam_draw: float
    attendance_draw: float
    exam_type: str
    rss: int
    recalled: bool
    no_show_rate: float
    @property
    def will_attend(self):
        return self.attendance_draw >= self.no_show_rate


class RecallLink(NamedTuple):
    target_day: int
    day: int
    slot: int
    visit: PlannedVisit


DIAGNOSTIC_TYPES = {"dx mammo us", "dx mammo", "dx us"}
ARRIVAL_STOP = 9.5


def site_hourly_rates():
    rates = pd.read_csv(DATA_DIR / f"num_pt_per_hour_Site_1.csv")["avg"].tolist()
    rates[-1] *= 2
    return rates


def arrival_times(rng, hourly_rates):
    for hour, rate in enumerate(hourly_rates):
        hour_end = min(hour + 1, ARRIVAL_STOP)
        if hour >= hour_end:
            break
        if rate <= 0:
            continue
        arrival = float(hour) + rng.exponential(1.0 / rate)
        while arrival < hour_end:
            yield arrival
            arrival += rng.exponential(1.0 / rate)



def build_schedule(seed, days):
    """Match each pretriaged workup to a future Site 1 diagnostic appointment."""
    historical_rates = load_no_show_rates()
    rates = site_hourly_rates()
    mix = [list(exam_type_prob(hour + 0.5).items()) for hour in range(10)]
    rss_edges = (RSS_DISTRIBUTION[0], sum(RSS_DISTRIBUTION[:2]))
    visits_by_day = []
    open_diagnostic_slots = []

    # Plan beyond the last simulated day to preserve the follow-up horizon.
    for day in range(days + 60):
        arrivals = default_rng([seed, day, 1])
        appointments = default_rng([seed, day, 2])
        visits = []
        available = {exam_type: [] for exam_type in DIAGNOSTIC_TYPES}
        for slot, arrival in enumerate(arrival_times(arrivals, rates), 1):
            exam_draw, attendance, rss_draw, recall_draw = appointments.random(4)
            running_total = 0.0
            for exam_type, probability in mix[math.floor(arrival)]:
                running_total += probability
                if exam_draw <= running_total:
                    break
            attendance_rate = historical_rates.get((math.floor(arrival) + 7, exam_type), 0.0)
            rss = 1 + int(rss_draw > rss_edges[0]) + int(rss_draw > rss_edges[1])
            recalled = (
                exam_type == "screen" and attendance >= attendance_rate
                and recall_draw <= RECALL_RATES[rss - 1]
            )
            visit = PlannedVisit(
                arrival, exam_draw, attendance, exam_type, rss, recalled,
                attendance_rate,
            )
            visits.append(visit)
            if exam_type in DIAGNOSTIC_TYPES:
                available[exam_type].append(slot)
        visits_by_day.append(visits)
        open_diagnostic_slots.append(available)

    links = {}
    linked_slots = {}
    recall_rng = default_rng([seed, 3])
    diagnostic_type_rng = default_rng([seed, 8])
    for day, visits in enumerate(visits_by_day[:days]):
        for slot, visit in enumerate(visits, 1):
            if visit.recalled:
                target_day = day + max(1, int(recall_rng.normal(20, 4)))
                exam_type = recall_diagnostic_type(diagnostic_type_rng.random())
                for followup_day in range(target_day, len(visits_by_day)):
                    available = open_diagnostic_slots[followup_day][exam_type]
                    if available:
                        followup_slot = available.pop(int(recall_rng.integers(len(available))))
                        followup = visits_by_day[followup_day][followup_slot - 1]
                        links[day, slot] = RecallLink(target_day, followup_day, followup_slot, followup)
                        linked_slots.setdefault(followup_day, set()).add(followup_slot)
                        break
                else:
                    raise ValueError(
                        f"Site_1: no available {exam_type} recall slot on or after day {target_day + 1}"
                    )
    return visits_by_day[:days], links, linked_slots


def run_clinic(env, visits, links, day, schedule_exam, recall_slots):
    scheduled = ((patient, visit) for patient, visit in enumerate(visits, 1) if visit is not None)
    for patient, visit in sorted(scheduled, key=lambda item: item[1].arrival):
        yield env.timeout(visit.arrival - env.now)
        env.process(schedule_exam(
            patient=patient,
            recall_dx=patient in recall_slots,
            planned_visit=visit,
            planned_recall=links.get((day, patient)),
        ))
    if env.now < ARRIVAL_STOP:
        yield env.timeout(ARRIVAL_STOP - env.now)


def simulate_day(seed, day, visits, links, canceled):
    env = simpy.Environment()
    clinic = MammoClinic_1SS(env, rg=default_rng([seed, day, 4]), **STAFFING)
    process = partial(get_exam_1ss, env=env, clinic=clinic)
    env.process(run_clinic(env, visits, links, day, process, canceled))
    env.run()
    expected = sum(v.will_attend and slot not in canceled
                   for slot, v in enumerate(visits, 1))
    if len(clinic.timestamps_list) != expected:
        raise RuntimeError("A visit did not finish")
    return clinic.timestamps_list


def simulate(seed, days=500, warmup=29):
    schedule, links, canceled = build_schedule(seed, days + warmup)
    # Cancellations are determined by the schedule, including the warm-up.
    for day in range(warmup, len(schedule)):
        records = simulate_day(seed, day, schedule[day], links, canceled.get(day, set()))
        yield dict(seed=seed, day=day - warmup + 1, **outcomes(records))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Site 1 pretriaged same-day simulation')
    parser.add_argument('--days', type=int, default=500, help='reported days per seed')
    parser.add_argument('--warmup', type=int, default=29)
    parser.add_argument('--seeds', type=int, nargs='+', default=SEEDS)
    parser.add_argument('--output', type=Path, default=OUTPUT_DIR)
    args = parser.parse_args()
    if args.days < 1 or args.warmup < 0 or min(args.seeds) < 0 or len(set(args.seeds)) != len(args.seeds):
        parser.error('Use positive days, nonnegative warmup and unique nonnegative seeds')
    daily = pd.DataFrame([row for seed in args.seeds
                          for row in simulate(seed, args.days, args.warmup)])
    means = daily.drop(columns=['seed', 'day']).mean().to_frame().T
    args.output.mkdir(parents=True, exist_ok=True)
    daily.to_csv(args.output / 'daily.csv', index=False)
    means.to_csv(args.output / 'mean_daily.csv', index=False)
    print(means.to_string(index=False))

