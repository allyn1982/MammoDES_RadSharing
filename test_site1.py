import unittest

import simpy
from numpy.random import default_rng

from run_simulation import (build_schedule, simulate_day, PlannedVisit, RecallLink,
                            MammoClinic_1SS, STAFFING, get_exam_1ss)
from post_simulation_analysis import outcomes, matched_rvu_weights


class SiteOne(unittest.TestCase):
    def test_schedule(self):
        days, links, canceled = build_schedule(826, 40)
        self.assertEqual(len(links), sum(map(len, canceled.values())))
        groups = set()
        for day, visits in enumerate(days):
            moved = canceled.get(day, set())
            records = simulate_day(826, day, visits, links, moved)
            by_id = {r['patient_id']: r for r in records}
            for slot, v in enumerate(visits, 1):
                self.assertEqual(slot in by_id, v.will_attend and slot not in moved)
                eligible = v.recalled
                self.assertEqual((day, slot) in links, eligible)
                if eligible:
                    self.assertTrue(v.will_attend and v.exam_type == 'screen')
                    groups.add(v.rss)
                    self.assertEqual(by_id[slot]['patient_type'],
                                     'screen + ' + links[day, slot].visit.exam_type)
                elif slot in by_id:
                    self.assertEqual(by_id[slot]['patient_type'], v.exam_type)
        self.assertEqual(groups, {1, 2, 3})

    def test_assigned_reader_and_duration(self):
        env = simpy.Environment()
        clinic = MammoClinic_1SS(env, rg=default_rng(1), service_sd_multiplier=0, **STAFFING)
        for _ in range(STAFFING['num_radiologist']):
            clinic.radiologist.request()
        screen = PlannedVisit(0, 0, 1, 'screen', 3, True, 0)
        followup = RecallLink(20, 20, 1, screen._replace(exam_type='dx mammo us', arrival=2))
        env.process(get_exam_1ss(env, 1, clinic, False, planned_visit=screen,
                                 planned_recall=followup))
        env.run()
        row, = clinic.timestamps_list
        self.assertAlmostEqual(row['exit_system_ts'], .05+.17+.03+.017+.17+1+.03)
        self.assertEqual(row['wait_minutes'], 0)
        result = outcomes([row, dict(row, exit_system_ts=10)])
        self.assertEqual(result['patient_visit_volume'], 1)
        self.assertEqual(result['exam_volume'], 3)
        weights = matched_rvu_weights()
        self.assertAlmostEqual(result['total_rvu'], weights[7]['screen'] + weights[9]['dx mammo us'])

    def test_queue(self):
        v = PlannedVisit(0, 0, 1, 'screen', 1, False, 0)
        records = simulate_day(123, 0, [v]*10, {}, set())
        self.assertGreater(outcomes(records)['mean_wait_minutes'], 0)
