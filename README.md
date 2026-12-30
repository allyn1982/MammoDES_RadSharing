# SPIE Medical Imaging 2027

**Multi-Agentic Risk-Stratification and Resource-Routing Mammography Screening Workflow to Enable Same-Day Diagnostic Workup: A Framework and Outcome Analysis**

## Simulation scope

This project evaluates radiologist sharing across five breast imaging centers. Clinical and imaging risk models are assumed to have triaged high-risk patients, and a screening radiologist has confirmed the need for diagnostic workup. The simulation represents confirmed cases as recalls, regardless of simulated risk category.

Each center uses its own staffing, equipment, hourly arrivals, exam mix, no-show rates and RVU weights. Both same-day workflows use the same underlying schedule at each site.

| Workflow | Diagnostic workup |
| --- | --- |
| Without sharing (`no_sharing`) | The patient stays for same-day imaging and waits for a local radiologist. |
| With sharing (`sharing`) | Cross-site sharing is assumed to secure a radiologist as soon as the diagnostic images are ready. |

Both same-day workflows retain interpretation time and local equipment queues. They cancel the later appointment without refilling it. The model assumes successful reader assignment and does not simulate the routing search or deduct capacity from a specific remote center.

## Setup

Open PowerShell in the `MammoDES_RadSharing` folder or any parent directory. If you start in a parent directory, first change to the project folder. Replace the example path with the relative or absolute path to your copy.

```powershell
Set-Location -LiteralPath "./MammoDES_RadSharing"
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

Each of 10 replications starts with 29 warm-up days followed by 500 reported workdays (days 30–529). Each daily CSV has 10,000 rows covering 5,000 matched network days and two workflows. Day 1 in the CSV corresponds to simulation day 30. Use `--workers 1` to run sequentially.

The 10-hour analysis counts visits completed before 17:00. Serve-all includes patients who finish at or after closing, with the same arrivals and staffing. Both exclude no-shows and canceled visits. A combined visit counts once, with each screening or diagnostic modality counted separately.

For every day and workflow, the simulation totals visits, exams and RVUs across all five sites. Mean queue time equals total minutes waiting for resources divided by completed visits across the network. Each replication averages these daily results.

| Files in `output/` | 10 hours | Serve all |
| --- | --- | --- |
| Combined daily records | `daily.csv` | `daily_serve_all.csv` |
| Sharing minus no sharing | `sharing.csv` | `sharing_serve_all.csv` |

The sharing comparison isolates the modeled effect of immediate reader availability. Change equals the result with sharing minus the result without sharing. Each SD is the sample standard deviation of the 10 replication means. Percentage change uses the no-sharing workflow as the denominator. The 95% t interval and exact two-sided Wilcoxon signed-rank test use paired replication differences.

## Full-run results

### 10 hours

| Outcome | Without sharing ± SD | With sharing ± SD | Change | Change (%) | 95% CI | p |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Visits | 147.6138 ± 0.5960 | 147.6170 ± 0.5941 | +0.0032 | +0.0022 | [-0.0022, 0.0086] | 0.2578 |
| Exams | 195.9336 ± 0.7967 | 195.9444 ± 0.7906 | +0.0108 | +0.0055 | [-0.0004, 0.0220] | 0.0625 |
| Wait (min) | 8.6082 ± 0.1535 | 8.5694 ± 0.1522 | -0.0388 | -0.4502 | [-0.0446, -0.0329] | 0.0020 |
| Total RVU | 595.3375 ± 3.1098 | 595.3681 ± 3.0989 | +0.0306 | +0.0051 | [0.0002, 0.0611] | 0.0645 |

### Serve all

| Outcome | Without sharing ± SD | With sharing ± SD | Change | Change (%) | 95% CI | p |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Visits | 151.8314 ± 0.5692 | 151.8314 ± 0.5692 | +0.0000 | +0.0000 | [0.0000, 0.0000] | 1.0000 |
| Exams | 204.0300 ± 0.7914 | 204.0300 ± 0.7914 | +0.0000 | +0.0000 | [0.0000, 0.0000] | 1.0000 |
| Wait (min) | 9.7478 ± 0.1778 | 9.7108 ± 0.1745 | -0.0370 | -0.3799 | [-0.0425, -0.0315] | 0.0020 |
| Total RVU | 617.3816 ± 3.1816 | 617.3816 ± 3.1816 | +0.0000 | +0.0000 | [0.0000, 0.0000] | 1.0000 |

