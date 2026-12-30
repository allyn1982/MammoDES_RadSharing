# SPIE Medical Imaging 2027

**Multi-Agentic Risk-Stratification and Resource-Routing Mammography Screening Workflow to Enable Same-Day Diagnostic Workup: A Framework and Outcome Analysis**

## Simulation scope

This simulation compares conventional care with same-day diagnostic workup supported by radiologist sharing at Site 1. It assumes that clinical and imaging risk models have already flagged high-risk patients and that a screening radiologist has confirmed the need for same-day diagnostic workup. The simulation represents these confirmed cases as screening recalls. In the baseline workflow, recalled patients return for a separate diagnostic appointment subject to attendance. In the same-day workflow (1SS), all recalled patients receive diagnostic imaging during the screening visit, regardless of risk category. Their later appointments are canceled without refill.

For each confirmed case in 1SS, the model assumes that cross-site sharing has secured a radiologist who can interpret the diagnostic images as soon as they are acquired. The simulation includes interpretation time and local equipment queues. It does not simulate the search for an available radiologist.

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

## Full Site 1 run

Run both workflows on the same appointment schedules, with the same patient attendance draws and recall decisions. Each of 10 seeds includes 29 warm-up days followed by 500 reported workdays (simulation days 30–529).

```powershell
python run_simulation.py
```

The runner writes 5,000 matched days (10,000 rows) to `output/daily.csv`. Each seed and day has a `baseline` row and a `1ss` row. Day 1 is the first reported day. Only attended visits completed before 17:00 count. A combined visit counts once, with each screening or diagnostic modality counted separately. Waiting time measures minutes in resource queues.

The terminal and `output/mean_daily.csv` report the following comparison.

```text
                      baseline_mean  baseline_sd  same_day_mean  same_day_sd  change  change_pct  ci_low  ci_high  p_value
outcome                                                                                                                   
patient_visit_volume        56.4224       0.2572        53.5822       0.2893 -2.8402     -5.0338 -2.9325  -2.7479   0.0020
exam_volume                 71.7156       0.3724        70.6938       0.4229 -1.0218     -1.4248 -1.1099  -0.9337   0.0020
mean_wait_minutes           11.0089       0.3231        10.7980       0.3095 -0.2109     -1.9161 -0.2510  -0.1709   0.0020
total_rvu                  235.1746       1.1927       232.5889       1.3482 -2.5857     -1.0995 -2.8180  -2.3534   0.0020
```

Each SD is the sample standard deviation across 10 replication means. Change equals 1SS minus baseline. Percentage change uses the baseline mean as the denominator. The 95% t interval and two-sided exact Wilcoxon signed-rank test use paired differences between seed means. The comparison combines same-day workup and reader sharing, so it cannot isolate the effect of sharing alone.
