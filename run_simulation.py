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
from post_simulation_analysis import outcomes, compare_workflows

PROJECT_DIR = Path(__file__).resolve().parent
DATA_DIR = PROJECT_DIR / "data"
OUTPUT_DIR = PROJECT_DIR / "output"
SEEDS = (826, 164, 715, 433, 349, 42, 1234, 2024, 0, 999)
RSS_DISTRIBUTION = (0.44, 0.28, 0.28)
RECALL_RATES = (0.06, 0.12, 0.18)

STAFFING_BY_SITE = {
    "Site_1": {
        "num_checkin_staff": 3,
        "num_public_wait_room": 20,
        "num_consent_staff": 1,
        "num_change_room": 3,
        "num_gowned_wait_room": 5,
        "num_scanner": 3,
        "num_us_machine": 2,
        "num_radiologist": 4,
    },
    "Site_2": {
        "num_checkin_staff": 4,
        "num_public_wait_room": 20,
        "num_consent_staff": 1,
        "num_change_room": 3,
        "num_gowned_wait_room": 5,
        "num_scanner": 3,
        "num_us_machine": 4,
        "num_radiologist": 2,
    },
    "Site_3":{
        "num_checkin_staff": 3,
        "num_public_wait_room": 20,
        "num_consent_staff": 1,
        "num_change_room": 2,
        "num_gowned_wait_room": 0,
        "num_scanner": 3,
        "num_us_machine": 1,
        "num_radiologist": 2,
    },
    "Site_4": {
        "num_checkin_staff": 2,
        "num_public_wait_room": 20,
        "num_consent_staff": 1,
        "num_change_room": 2,
        "num_gowned_wait_room": 5,
        "num_scanner": 2,
        "num_us_machine": 2,
        "num_radiologist": 2,
    },
    "Site_5": {
        "num_checkin_staff": 3,
        "num_public_wait_room": 20,
        "num_consent_staff": 1,
        "num_change_room": 3,
        "num_gowned_wait_room": 0,
        "num_scanner": 1,
        "num_us_machine": 1,
        "num_radiologist": 2,
        }
}


STAFFING = STAFFING_BY_SITE['Site_1']
SITES = tuple(STAFFING_BY_SITE)


def stream(seed, site, *parts):
    # Maintain the original Site 1 stream and separate the other sites.
    # Keep the site in a fixed position, including for schedule-wide draws.
    if len(parts) == 1:
        parts = (parts[0], 0)
    return default_rng([seed, *parts, SITES.index(site)])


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


def site_hourly_rates(site):
    rates = pd.read_csv(DATA_DIR / f"num_pt_per_hour_{site}.csv")["avg"].tolist()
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



def build_schedule(seed, days, site='Site_1'):
    """Match each pretriaged workup to a future local diagnostic appointment."""
    historical_rates = load_no_show_rates(site)
    rates = site_hourly_rates(site)
    mix = [list(exam_type_prob(hour + 0.5, site=site).items()) for hour in range(10)]
    rss_edges = (RSS_DISTRIBUTION[0], sum(RSS_DISTRIBUTION[:2]))
    visits_by_day = []
    open_diagnostic_slots = []

    # Plan beyond the last simulated day to preserve the follow-up horizon.
    for day in range(days + 60):
        arrivals = stream(seed, site, day, 1)
        appointments = stream(seed, site, day, 2)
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
    recall_rng = stream(seed, site, 3)
    diagnostic_type_rng = stream(seed, site, 8)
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
                        f"{site}: no available {exam_type} recall slot on or after day {target_day + 1}"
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


def simulate_day(seed, day, visits, links, canceled, *, site='Site_1', sharing=True):
    env = simpy.Environment()
    clinic = MammoClinic_1SS(env, rg=stream(seed, site, day, 4), **STAFFING_BY_SITE[site])
    process = partial(get_exam_1ss, env=env, clinic=clinic, sharing=sharing)
    env.process(run_clinic(env, visits, links, day, process, canceled))
    env.run()
    expected = sum(v.will_attend and slot not in canceled
                   for slot, v in enumerate(visits, 1))
    if len(clinic.timestamps_list) != expected:
        raise RuntimeError("A visit did not finish")
    return clinic.timestamps_list


def simulate(seed, days=500, warmup=29, site='Site_1'):
    schedule, links, canceled = build_schedule(seed, days + warmup, site)
    # Cancellations are determined by the schedule, including the warm-up.
    for day in range(warmup, len(schedule)):
        for mode in ('no_sharing', 'sharing'):
            records = simulate_day(seed, day, schedule[day], links, canceled.get(day, set()),
                                   site=site, sharing=mode == 'sharing')
            # env.run() has drained the queues. Score both cutoffs on this same event history.
            for serve_all in (False, True):
                yield dict(site=site, seed=seed, day=day - warmup + 1, workflow=mode,
                           serve_all=serve_all, **outcomes(records, site=site, serve_all=serve_all))


def site_run(job):
    site, seed, days, warmup = job
    return list(simulate(seed, days, warmup, site))


def combine_sites(site_rows):
    """Pool matched clinic days before calculating replication statistics."""
    keys = ['seed', 'day', 'workflow', 'serve_all']
    if set(site_rows.site) != set(SITES) or site_rows.duplicated(keys + ['site']).any():
        raise ValueError('Expected one record from each of the five sites')
    if not site_rows.groupby(keys).size().eq(len(SITES)).all():
        raise ValueError('Incomplete five-site day')
    if (site_rows.mean_wait_minutes.isna() & (site_rows.patient_visit_volume > 0)).any():
        raise ValueError('Missing queue time for completed visits')
    weighted = site_rows.assign(wait_sum=site_rows.mean_wait_minutes.fillna(0)
                                * site_rows.patient_visit_volume)
    totals = weighted.groupby(keys, sort=False)[
        ['patient_visit_volume', 'exam_volume', 'wait_sum', 'total_rvu']].sum()
    totals['mean_wait_minutes'] = totals.pop('wait_sum') / totals.patient_visit_volume
    return totals.reset_index()[keys + ['patient_visit_volume', 'exam_volume',
                                        'mean_wait_minutes', 'total_rvu']]


def save_summary(daily, output):
    for serve_all, rows in daily.groupby('serve_all'):
        rows = rows.drop(columns='serve_all')
        suffix = '_serve_all' if serve_all else ''
        label = 'Serve all' if serve_all else '10 hours'
        rows.to_csv(output / f'daily{suffix}.csv', index=False)
        table = compare_workflows(rows)
        table.to_csv(output / f'sharing{suffix}.csv', na_rep='NA')
        print(f'Five sites | {label} | Change = sharing minus no sharing')
        print(table.to_string(na_rep='NA', float_format='{:.4f}'.format))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Five-site paired mammography simulation')
    parser.add_argument('--days', type=int, default=500, help='reported days per seed')
    parser.add_argument('--warmup', type=int, default=29)
    parser.add_argument('--seeds', type=int, nargs='+', default=SEEDS)
    parser.add_argument('--output', type=Path, default=OUTPUT_DIR)
    parser.add_argument('--workers', type=int, default=4, help='Parallel simulation processes')
    args = parser.parse_args()
    if args.workers < 1:
        parser.error('Workers must be positive')
    if args.days < 1 or args.warmup < 0 or min(args.seeds) < 0 or len(set(args.seeds)) != len(args.seeds):
        parser.error('Use positive days, nonnegative warmup and unique nonnegative seeds')
    from concurrent.futures import ProcessPoolExecutor
    jobs = [(site, seed, args.days, args.warmup) for seed in args.seeds for site in SITES]
    with ProcessPoolExecutor(max_workers=min(len(jobs), args.workers)) as pool:
        frames = []
        for job, records in zip(jobs, pool.map(site_run, jobs)):
            frames.append(pd.DataFrame(records))
            print(f'{job[0]}, seed {job[1]} complete', flush=True)
    daily = combine_sites(pd.concat(frames, ignore_index=True))
    args.output.mkdir(parents=True, exist_ok=True)
    save_summary(daily, args.output)
