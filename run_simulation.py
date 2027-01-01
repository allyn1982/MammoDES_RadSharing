import argparse
import math
from functools import partial
from pathlib import Path
from typing import NamedTuple

import pandas as pd
import simpy
from numpy.random import default_rng

from params import exam_type_prob, load_no_show_rates, recall_diagnostic_type
from resources import MammoClinic_1SS, ReaderRouter
from clinic_wf_1ss import get_exam_1ss
from post_simulation_analysis import outcomes, compare_workflows, print_tables

PROJECT_DIR = Path(__file__).resolve().parent
DATA_DIR = PROJECT_DIR / "data"
REMOTE_SLOTS = 3
SLOT_MINUTES = 10
OUTPUT_DIR = PROJECT_DIR / "output_rss3_3x10min"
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
    """Reserve a future slot for every recall. Move only recalled RSS 3 cases."""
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
                        # RSS 1/2 keep this reserved visit, including its usual no-show risk.
                        # Only a same-day workup cancels the future visit.
                        if visit.rss != 3:
                            break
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


def remote_windows(seed, day, sites):
    """Uniform nonoverlapping slots per reader, measured in hours from 07:00."""
    width = SLOT_MINUTES / 60
    windows = {}
    for site in sites:
        count = STAFFING_BY_SITE[site]['num_radiologist']
        # Sort random points in the free time, then insert each slot's width.
        starts = stream(seed, site, day, 97).uniform(0, 10-REMOTE_SLOTS*width, size=(count, REMOTE_SLOTS))
        for reader, points in enumerate(starts, 1):
            windows[site,reader] = tuple(
                (float(x)+i*width, float(x)+(i+1)*width)
                for i,x in enumerate(sorted(points)))
    return windows


def network_day(seed, day, plans, sharing, trace=None, windows=None):
    """All clinics on one clock, with one finite reader pool per site."""
    env = simpy.Environment()
    clinics = {site: MammoClinic_1SS(env, rg=stream(seed, site, day, 4),
                                   **STAFFING_BY_SITE[site]) for site in plans}
    if sharing and windows is None:
        windows = remote_windows(seed,day,plans)
    router = ReaderRouter(env, {s: c.radiologist for s, c in clinics.items()}, windows) if sharing else None
    for site, (visits, links, canceled) in plans.items():
        process = partial(get_exam_1ss, env=env, clinic=clinics[site], sharing=sharing,
                          router=router, site=site, trace=trace)
        env.process(run_clinic(env, visits, links, day, process, canceled))
    env.run()
    for site, (visits, _, canceled) in plans.items():
        expected = sum(v.will_attend and slot not in canceled
                       for slot, v in enumerate(visits, 1))
        pool = clinics[site].radiologist
        if len(clinics[site].timestamps_list) != expected or pool.count or pool.queue:
            raise RuntimeError(f'Unfinished visits or reader reservations at {site}')
    return {s: c.timestamps_list for s, c in clinics.items()}


def simulate_day(seed, day, visits, links, canceled, *, site='Site_1', sharing=False):
    return network_day(seed, day, {site: (visits, links, canceled)}, sharing)[site]


def simulate(seed, days=365, warmup=29, sites=SITES, routing_log=None, audit=None):
    schedules = {site: build_schedule(seed, days + warmup, site) for site in sites}
    for day in range(days + warmup):
        report = day >= warmup
        plans = {}
        for site, (schedule, links, canceled) in schedules.items():
            # A same-day workup leaves its linked future appointment empty.
            plans[site] = schedule[day], links, canceled.get(day, set())
            if report and audit is not None:
                for rss in (1, 2, 3):
                    attended = [v for v in schedule[day] if v.exam_type == 'screen'
                                and v.will_attend and v.rss == rss]
                    recalls = sum(v.recalled for v in attended)
                    moved = sum((day, i) in links for i, v in enumerate(schedule[day], 1)
                                if v.rss == rss)
                    if moved != (recalls if rss == 3 else 0):
                        raise ValueError('Same-day eligibility mismatch')
                    audit.setdefault('triage', []).append(
                        (seed, day-warmup+1, site, rss, len(attended),
                         len(attended) if rss == 3 else 0, recalls, moved, recalls-moved))
        windows = remote_windows(seed,day,plans)
        if report and audit is not None:
            audit['windows'].extend((seed,day-warmup+1,s,n,a,b) for (s,n),calendar in windows.items() for a,b in calendar)
        for mode in ('no_sharing', 'sharing'):
            trace = [] if report and routing_log is not None else None
            results = network_day(seed, day, plans, mode == 'sharing', trace, windows)
            if not report:
                continue
            if trace is not None:
                routing_log.extend((seed, day-warmup+1, mode, *entry) for entry in trace)
            for site, records in results.items():
                if report and audit is not None:
                    audit['visits'].extend((seed,day-warmup+1,mode,site,v['patient_id'],
                                            v['exit_system_ts'],v['wait_minutes'])
                                           for v in records if v['patient_type'].startswith('screen + '))
                yield dict(site=site, seed=seed, day=day-warmup+1, workflow=mode,
                           **outcomes(records, site=site))


def network_run(job):
    seed, days, warmup = job
    audit=dict(windows=[],visits=[])
    trace = []
    rows = list(simulate(seed, days, warmup, routing_log=trace, audit=audit))
    return rows, trace, audit


def combine_sites(site_rows):
    """Pool matched clinic days before calculating replication statistics."""
    keys = ['seed', 'day', 'workflow']
    if set(site_rows.site) != set(SITES) or site_rows.duplicated(keys + ['site']).any():
        raise ValueError('Expected one record from each of the five sites')
    if not site_rows.groupby(keys).size().eq(len(SITES)).all():
        raise ValueError('Incomplete five-site day')
    if (site_rows.mean_wait_minutes.isna() & (site_rows.patient_visit_volume > 0)).any():
        raise ValueError('Missing queue time for completed visits')
    weighted = site_rows.assign(wait_sum=site_rows.mean_wait_minutes.fillna(0)
                                * site_rows.patient_visit_volume)
    totals = weighted.groupby(keys, sort=False)[
        ['patient_visit_volume', 'exam_volume', 'wait_sum', 'total_rvu', 'gpci_adjusted_rvu', 'medicare_fee_usd']].sum()
    # The five clinics open together. Use the last exit before closing.
    totals['operating_hours'] = weighted.groupby(keys, sort=False).operating_hours.max()
    totals['mean_wait_minutes'] = totals.pop('wait_sum') / totals.patient_visit_volume
    return totals.reset_index()[keys + ['patient_visit_volume', 'exam_volume',
                                        'mean_wait_minutes', 'total_rvu', 'operating_hours',
                                        'gpci_adjusted_rvu', 'medicare_fee_usd']]


def save_summary(daily, output):
    daily.to_csv(output / 'daily.csv', index=False)
    table = compare_workflows(daily)
    table.to_csv(output / 'sharing.csv', na_rep='NA')
    fee = table.loc['medicare_fee_usd']
    annual = dict(window='10 hours', workdays=260, no_sharing_usd=260*fee.local_mean,
                  sharing_usd=260*fee.shared_mean, change_usd=fee.annual_change_260d,
                  ci_low_usd=260*fee.ci_low, ci_high_usd=260*fee.ci_high,
                  p_value=fee.p_value)
    pd.DataFrame([annual]).to_csv(output / 'medicare_annual.csv', index=False)
    print('Five sites | 10 hours | Change = sharing minus no sharing')
    print(table.to_string(na_rep='NA', float_format='{:.4f}'.format))

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Five-site paired mammography simulation')
    parser.add_argument('--days', type=int, default=365, help='reported days per seed')
    parser.add_argument('--warmup', type=int, default=29)
    parser.add_argument('--seeds', type=int, nargs='+', default=SEEDS)
    parser.add_argument('--output', type=Path, default=OUTPUT_DIR, help='Output folder')
    parser.add_argument('--workers', type=int, default=4, help='Parallel simulation processes')
    args = parser.parse_args()
    if args.workers < 1:
        parser.error('Workers must be positive')
    if args.days < 1 or args.warmup < 0 or min(args.seeds) < 0 or len(set(args.seeds)) != len(args.seeds):
        parser.error('Use positive days, nonnegative warmup and unique nonnegative seeds')
    from concurrent.futures import ProcessPoolExecutor
    jobs = [(seed, args.days, args.warmup) for seed in args.seeds]
    with ProcessPoolExecutor(max_workers=min(len(jobs), args.workers)) as pool:
        frames, routes = [], []
        windows,visits,triage = [],[],[]
        for job, (records, trace, audit) in zip(jobs, pool.map(network_run, jobs)):
            triage.extend(audit['triage'])
            windows.extend(audit['windows'])
            visits.extend(audit['visits'])
            routes.extend(trace)
            frames.append(pd.DataFrame(records))
            print(f'Five sites, seed {job[0]} complete', flush=True)
    daily = combine_sites(pd.concat(frames, ignore_index=True))
    args.output.mkdir(parents=True, exist_ok=True)
    log = pd.DataFrame(routes, columns=['seed','day','workflow','visit','modality',
                                        'home_site','reader_site','reader_number',
                                        'ready_hour','start_hour','end_hour'])
    log.to_csv(args.output / 'reader_assignments.csv', index=False)
    print('Remote reads:', (log.home_site != log.reader_site).sum())
    pd.DataFrame(windows,columns='seed day reader_site reader_number open_hour close_hour'.split()).to_csv(args.output/'remote_windows.csv',index=False)
    pd.DataFrame(visits,columns='seed day workflow site patient_id exit_hour wait_minutes'.split()).to_csv(args.output/'same_day_visits.csv',index=False)
    pd.DataFrame(triage, columns='seed day site rss screened prioritized recalled same_day deferred'.split()).to_csv(
        args.output / 'triage.csv', index=False)
    save_summary(daily, args.output)
    from summarize_routing import summarize
    summarize(args.output)
    from patient_report import summarize_visits
    summarize_visits(args.output)
    print_tables(args.output)
