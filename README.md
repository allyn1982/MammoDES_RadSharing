# SPIE Medical Imaging 2027

**Multi-Agentic Risk-Stratification and Resource-Routing Mammography Screening Workflow to Enable Same-Day Diagnostic Workup: A Framework and Outcome Analysis**

## Simulation scope

This simulation compares local interpretation with cross-site radiologist sharing at five breast imaging centers. Both workflows prioritize only RSS 3 screening mammograms for immediate review. Only a confirmed recall in that group leads to same-day diagnostic imaging. Screening interpretation and AI processing time are implicit. The simulation draws the risk category and recall decision when building the schedule.

| Risk category | Share of screenings | Recall probability | Pathway if recalled |
| --- | ---: | ---: | --- |
| RSS 1 | 44% | 6% | Later local appointment |
| RSS 2 | 28% | 12% | Later local appointment |
| RSS 3 | 28% | 18% | Same-day workup |

The expected recall rate is 11.04% across all screenings. The expected same-day workup rate is 5.04% (28% times 18%). For each recall, the model draws a target delay from a normal distribution with a mean of 20 workdays and SD of 4, truncates to an integer with a minimum of one day and reserves the first available matching diagnostic appointment on or after that date. RSS 1 and 2 retain that appointment and its usual no-show probability. RSS 3 recalls move to the screening visit.

Each center uses its own staffing, equipment, hourly arrivals, exam mix, no-show rates and RVU weights. Both same-day workflows use the same underlying schedule at each site.

| Workflow | Diagnostic workup |
| --- | --- |
| Without sharing (`no_sharing`) | The patient stays for same-day imaging and waits for a local radiologist. |
| With sharing (`sharing`) | The router checks local capacity first and searches the other four centers when local readers are busy. |

Both same-day workflows retain interpretation time and local equipment queues. Moving a diagnostic exam to the screening visit frees a future appointment. Both workflows leave that appointment empty. Only same-day diagnostic interpretations can move across sites. Scheduled diagnostics, biopsies and other local procedures retain their original resource requirements.

## How reader assignment works

All five sites run on one SimPy clock for each day and workflow. The network has 12 simulated readers. Site 1 has four readers, and Sites 2 through 5 have two each.

Each reader has three random, nonoverlapping 10-minute slots per day for remote interpretations between 07:00 and 17:00. The model draws three uniform times in the 570 free minutes, sorts them and adds 0, 10 and 20 minutes to obtain the starts. Slots may cluster and different readers can be available simultaneously. Each remote interpretation must fit inside one slot. Local duties take priority throughout the day.

1. Each ready mammography or ultrasound component requests a local reader immediately. Both arms draw its review duration once when the images become ready so the router can test whether the entire read fits. This assumes the router knows the required duration.
2. If local readers are occupied, the sharing arm searches the other four sites. An eligible reader is idle, has no queued local requests at the site and can finish inside the current window. Rank sites by the number of eligible readers, breaking ties by site number and then reader number.
3. While waiting, keep the local queue position. Recheck after reader releases and window openings. A remote reservation cancels the pending local request. Multiple sequential reads may fit in one window. Local duties may reduce usable time. No remote read may extend past 17:00.
4. The machine and patient remain at the originating site. Waiting for a reader counts toward in-clinic queue time. The machine and reader are released when interpretation ends.

The model represents remote availability through simulated windows. It does not simulate routine reading tasks or infer total reader utilization from the time outside those windows. It assumes all readers are qualified for remote interpretation.

## Setup

Open PowerShell in the GitHub repository folder that contains `run_simulation.py`. If you start in a parent directory, replace `<github-folder-name>` with the name or relative path of your local GitHub folder and run the following command.

```powershell
Set-Location -LiteralPath "./<github-folder-name>"
```

Install the dependencies and run the tests once.

```powershell
python -m pip install -r requirements.txt
python -m unittest -v
```

## Full five-site run

```powershell
python run_simulation.py
```

Results are saved in `output_rss3_3x10min/`. Each of 10 replications starts with 29 warm-up days followed by 365 reported workdays (days 30–394). The `daily.csv` file has 7,300 rows covering 3,650 matched network days and two workflows. Day 1 in the CSV corresponds to simulation day 30. Use `--workers 1` to run sequentially.

The 10-hour analysis counts visits completed before 17:00. Both workflows exclude no-shows and canceled visits. A combined visit counts once, with each screening or diagnostic modality counted separately.

For every day and workflow, the simulation totals visits, exams and RVUs across all five sites. Mean queue time equals total minutes waiting for resources divided by completed visits across the network. Each replication averages these daily results.

Operating time (`operating_hours`) measures hours from 07:00 to the last included patient exit across all five sites. The 10-hour report uses the last exit before 17:00. A day with no eligible exits contributes zero hours.

| Files per run | 10 hours |
| --- | --- |
| Combined daily records | `daily.csv` |
| Sharing minus no sharing | `sharing.csv` |

The sharing comparison measures the effect of access to finite reader pools at other sites. Change equals the result with sharing minus the result without sharing. Each SD is the sample standard deviation of the 10 replication means. Percentage change uses the no-sharing workflow as the denominator. The 95% t interval and exact two-sided Wilcoxon signed-rank test use paired replication differences.

## Post-simulation analysis

Run `python post_simulation_analysis.py` to print Tables 2, 3, 4, 5 and X and regenerate `routing_heatmap.png` and `routing_heatmap.pdf` from the saved run. The simulation runs this analysis automatically.

- Table 2 summarizes the three proposed agents, their functions and human oversight. The task-specific autonomy levels are proposed classifications using [Feng et al. (2025)](https://arxiv.org/abs/2506.12469). The simulation assumes automatic acceptance by eligible readers.
- Table 3 counts all diagnostic interpretations for recalled RSS 3 patients in the sharing workflow, including reads for visits finishing after closing. Mammography and ultrasound count separately. The overall percentage divides total remote reads by total reads.
- Table 4 includes all patients completing visits before 17:00. The manuscript reports waiting in hours. The daily files below use minutes.
- Table 5 compares individual same-day RSS 3 visits completed before 17:00 in both workflows. Parentheses show the mean change in minutes within each group, calculated as sharing minus no sharing. The table weights each visit equally. The daily summaries weight days equally within each replication.
- Table X and the heatmap count remote interpretations by requesting site and reading site. Dashes mark local reads.

## Routing audit

`triage.csv` records attendance, immediate review priority, recalls, same-day workups and deferred bookings by seed, day, site and RSS. Deferred bookings count referrals, not completed return visits. The schedule is shared between workflows. In the full run, 74,541 of 266,347 screening visits were prioritized. Of these, 13,504 were recalled for same-day imaging. RSS 1 and 2 accounted for 16,002 deferred recalls.

Of 23,042 same-day interpretations, 188 (0.82%) were remote, including 162 requested by Site 2. Among 11,488 matched visits, 186 had shorter waits, 11,286 were unchanged and 16 had longer waits. The daily same-day waiting time comparison used 3,500 days with eligible patients in both workflows. The all-patient analysis used all 3,650 days per workflow.

## Reader assignments

`remote_windows.csv` records calendar bounds for each seed, day, reader site and reader number. `reader_assignments.csv` records same-day component times. The clock uses hours from 07:00. A different reader site from the home site indicates a remote assignment. The run automatically checks for overlaps, calendar violations and mismatched cases. Use `python summarize_routing.py` to recheck the default run.

The routing matrix uses patient sites as rows and reader sites as columns. The 10-hour section of `same_day_waits_by_site.csv` counts matched visits completed in both scenarios and compares daily mean waits on days with observations in both arms. Positive seconds saved indicate shorter waits with sharing.

Use `routing_counts.csv` for assignment counts and `routing_matrix.csv` for cross-site assignments.

## 10-hour results

| Outcome | Without sharing ± SD | With sharing ± SD | Change | Change (%) | 95% CI | p |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Visits | 152.2721 ± 0.5189 | 152.2721 ± 0.5182 | +0.0000 | +0.0000 | [-0.0009, 0.0009] | 1.0000 |
| Exams | 197.1912 ± 0.7792 | 197.1915 ± 0.7782 | +0.0003 | +0.0001 | [-0.0017, 0.0022] | 1.0000 |
| Wait (min) | 8.5887 ± 0.1638 | 8.5817 ± 0.1647 | -0.0070 | -0.0810 | [-0.0099, -0.0040] | 0.0020 |
| Total RVU | 598.1295 ± 2.7988 | 598.1304 ± 2.7941 | +0.0009 | +0.0001 | [-0.0052, 0.0070] | 0.7500 |
| Operating time (h) | 9.917784 ± 0.002945 | 9.917761 ± 0.002949 | -0.000023 | -0.000233 | [-0.000118, 0.000072] | 0.5625 |

### Annual change over 260 workdays

The `annual_change_260d` column in `sharing.csv` multiplies each unrounded daily change (sharing minus no sharing) by 260. The CSV uses hours for operating time. The table converts hours to minutes. Fractional counts represent expected changes.

| Measure | 10 hours |
| --- | ---: |
| Patient visits | +0.000 |
| Exams | +0.071 |
| Sum of daily mean waits (min) | -1.810 |
| Total RVU | +0.229 |
| Operating time (min) | -0.360 |
| Total patient waiting (patient-min) | -276.996 |

The last row accounts for patient volume. For each workflow, multiply each day's mean wait by its completed visits, then average the daily totals and multiply the difference between workflows by 260.

## Medicare fee estimates

Estimated allowed amounts use the [January 2025 CMS Physician Fee Schedule](https://www.cms.gov/medicare/payment/fee-schedules/physician/pfs-relative-value-files/rvu25a) and assume [Los Angeles locality 18](https://www.cgm.com/usa_en/magazine/articles/2025-gpci-geographic-practice-cost-indices.html) at all five centers. The model applies the [CMS geographic adjustment](https://www.cms.gov/medicare/physician-fee-schedule/search/overview) to each component before combining exams.

`Adjusted RVU = 1.042 × work RVU + 1.194 × practice expense RVU + 0.690 × malpractice RVU`

`Estimated fee = adjusted RVU × $32.3465` using the [2025 conversion factor](https://med.noridianmedicare.com/web/jeb/article-detail/-/view/10525/updated-medicare-2025-physician-fee-schedule-now-available).

The simulation uses the existing procedure bundles and hourly exam mix at each center. A moved diagnostic exam retains its original scheduled hour for pricing. All eligible simulated exams are valued at the Medicare rate, with no adjustment for actual payer mix, claim-specific reductions or collections. These are modeled full allowed amounts including patient cost sharing. They do not measure hospital revenue or Medicare-only payments.

The daily and comparison files include `gpci_adjusted_rvu` and `medicare_fee_usd`. The annual report `output_rss3_3x10min/medicare_annual.csv` scales daily means and paired confidence limits by 260 workdays.

| Scenario | Without sharing per day | With sharing per day | Annual change | Annual 95% CI | p |
| --- | ---: | ---: | ---: | ---: | ---: |
| 10 hours | $22,081.56 | $22,081.59 | $8.44 | [-$50.61, $67.48] | 0.7500 |
