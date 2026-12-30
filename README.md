# SPIE Medical Imaging 2027

**Multi-Agentic Risk-Stratification and Resource-Routing Mammography Screening Workflow to Enable Same-Day Diagnostic Workup: A Framework and Outcome Analysis**

## Simulation scope

This project evaluates radiologist sharing across five breast imaging centers. Clinical and imaging risk models are assumed to have triaged high-risk patients, and a screening radiologist has confirmed the need for diagnostic workup. The simulation represents confirmed cases as recalls, regardless of simulated risk category.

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

Open PowerShell in the `SPIE_2027_github` folder or any parent directory. If you start in a parent directory, first change to the project folder. Replace the example path with the relative or absolute path to your copy.

```powershell
Set-Location -LiteralPath "./SPIE_2027_github"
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

Results are saved in `output_remote_30min_3slots/`. Each of 10 replications starts with 29 warm-up days followed by 500 reported workdays (days 30–529). Each daily CSV has 10,000 rows covering 5,000 matched network days and two workflows. Day 1 in the CSV corresponds to simulation day 30. Use `--workers 1` to run sequentially.

The 10-hour analysis counts visits completed before 17:00. Serve-all includes patients who finish at or after closing, with the same arrivals and staffing. Both exclude no-shows and canceled visits. A combined visit counts once, with each screening or diagnostic modality counted separately.

For every day and workflow, the simulation totals visits, exams and RVUs across all five sites. Mean queue time equals total minutes waiting for resources divided by completed visits across the network. Each replication averages these daily results.

Operating time (`operating_hours`) measures hours from 07:00 to the last included patient exit across all five sites. The 10-hour report uses the last exit before 17:00. Use serve-all to measure the actual finish, including overtime. For example, a final exit at 17:30 gives 10.5 hours in serve-all. A day with no eligible exits contributes zero hours.

| Files per run | 10 hours | Serve all |
| --- | --- | --- |
| Combined daily records | `daily.csv` | `daily_serve_all.csv` |
| Sharing minus no sharing | `sharing.csv` | `sharing_serve_all.csv` |

The sharing comparison measures the effect of access to finite reader pools at other sites. Change equals the result with sharing minus the result without sharing. Each SD is the sample standard deviation of the 10 replication means. Percentage change uses the no-sharing workflow as the denominator. The 95% t interval and exact two-sided Wilcoxon signed-rank test use paired replication differences.

## Routing audit

`remote_windows.csv` records calendar bounds for each seed, day, reader site and reader number. `reader_assignments.csv` records same-day component times. The clock uses hours from 07:00. A different reader site from the home site indicates a remote assignment. The run automatically checks for overlaps, calendar violations and mismatched cases. Use `python summarize_routing.py` to recheck the default run.

The routing matrix uses patient sites as rows and reader sites as columns. The same_day_waits_by_site.csv report counts matched visits completed in both scenarios and compares daily mean waits on days with observations in both arms. The 10-hour analysis and serve-all analysis are reported separately. Positive seconds saved indicate shorter waits with sharing.

| Same-day reads | Remote reads | Visits with a remote read | Reads queued without sharing | Reads queued with sharing |
| ---: | ---: | ---: | ---: | ---: |
| 68,653 | 511 | 487 | 1,389 | 1,169 |

## Full-run results

### 10 hours

| Outcome | Without sharing ± SD | With sharing ± SD | Change | Change (%) | 95% CI | p |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Visits | 147.6140 ± 0.5935 | 147.6142 ± 0.5914 | +0.0002 | +0.0001 | [-0.0023, 0.0027] | 0.9609 |
| Exams | 195.9346 ± 0.7900 | 195.9354 ± 0.7863 | +0.0008 | +0.0004 | [-0.0050, 0.0066] | 0.7734 |
| Wait (min) | 8.6049 ± 0.1531 | 8.5908 ± 0.1526 | -0.0141 | -0.1640 | [-0.0168, -0.0114] | 0.0020 |
| Total RVU | 595.3374 ± 3.0900 | 595.3407 ± 3.0849 | +0.0032 | +0.0005 | [-0.0121, 0.0186] | 0.6406 |
| Operating time (h) | 9.919718 ± 0.003895 | 9.919732 ± 0.003786 | +0.000014 | +0.000144 | [-0.000136, 0.000165] | 0.8457 |

### Serve all

| Outcome | Without sharing ± SD | With sharing ± SD | Change | Change (%) | 95% CI | p |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Visits | 151.8314 ± 0.5692 | 151.8314 ± 0.5692 | +0.0000 | +0.0000 | [0.0000, 0.0000] | 1.0000 |
| Exams | 204.0300 ± 0.7914 | 204.0300 ± 0.7914 | +0.0000 | +0.0000 | [0.0000, 0.0000] | 1.0000 |
| Wait (min) | 9.7448 ± 0.1772 | 9.7308 ± 0.1762 | -0.0140 | -0.1435 | [-0.0166, -0.0114] | 0.0020 |
| Total RVU | 617.3816 ± 3.1816 | 617.3816 ± 3.1816 | +0.0000 | +0.0000 | [0.0000, 0.0000] | 1.0000 |
| Operating time (h) | 10.737911 ± 0.024001 | 10.737917 ± 0.023712 | +0.000006 | +0.000053 | [-0.000323, 0.000335] | 1.0000 |

### Annual change over 260 workdays

The `annual_change_260d` column in both comparison CSVs multiplies each unrounded daily change (sharing minus no sharing) by 260. The CSV uses hours for operating time. The table converts hours to minutes. Fractional counts represent expected changes.

| Measure | 10 hours | Serve all |
| --- | ---: | ---: |
| Patient visits | +0.052 | +0.000 |
| Exams | +0.208 | +0.000 |
| Sum of daily mean waits (min) | -3.668 | -3.635 |
| Total RVU | +0.845 | +0.000 |
| Operating time (min) | +0.222 | +0.089 |
| Total patient waiting (patient-min) | -548.996 | -560.742 |

The last row accounts for patient volume. For each workflow, multiply each day's mean wait by its completed visits, then average the daily totals and multiply the difference between workflows by 260.

## Medicare fee estimates

Estimated allowed amounts use the [January 2025 CMS Physician Fee Schedule](https://www.cms.gov/medicare/payment/fee-schedules/physician/pfs-relative-value-files/rvu25a) and assume [Los Angeles locality 18](https://www.cgm.com/usa_en/magazine/articles/2025-gpci-geographic-practice-cost-indices.html) at all five centers. The model applies the [CMS geographic adjustment](https://www.cms.gov/medicare/physician-fee-schedule/search/overview) to each component before combining exams.

`Adjusted RVU = 1.042 × work RVU + 1.194 × practice expense RVU + 0.690 × malpractice RVU`

`Estimated fee = adjusted RVU × $32.3465` using the [2025 conversion factor](https://med.noridianmedicare.com/web/jeb/article-detail/-/view/10525/updated-medicare-2025-physician-fee-schedule-now-available).

The simulation uses the existing procedure bundles and hourly exam mix at each center. A moved diagnostic exam retains its original scheduled hour for pricing. All eligible simulated exams are valued at the Medicare rate, with no adjustment for actual payer mix, claim-specific reductions or collections. These are modeled full allowed amounts including patient cost sharing. They do not measure hospital revenue or Medicare-only payments.

The daily and comparison files include `gpci_adjusted_rvu` and `medicare_fee_usd`. The annual report `output_remote_30min_3slots/medicare_annual.csv` scales daily means and paired confidence limits by 260 workdays.

| Scenario | Without sharing per day | With sharing per day | Annual change | Annual 95% CI | p |
| --- | ---: | ---: | ---: | ---: | ---: |
| 10 hours | $21,978.30 | $21,978.42 | $31.40 | [-$116.20, $179.00] | 0.6406 |
| Serve all | $22,794.08 | $22,794.08 | $0.00 | [$0.00, $0.00] | 1.0000 |
