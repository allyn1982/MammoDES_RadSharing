# SPIE Medical Imaging 2027

**Multi-Agentic Risk-Stratification and Resource-Routing Mammography Screening Workflow to Enable Same-Day Diagnostic Workup: A Framework and Outcome Analysis**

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

The default command simulates 500 reported workdays for each of 10 seeds. Each seed includes 29 additional warm-up days to establish cancellations. This command replaces `output/daily.csv` and `output/mean_daily.csv`.

```powershell
python run_simulation.py
```

The full run produces 5,000 rows in `output/daily.csv`. For each outcome, the runner averages the 500 daily values within each seed, then computes the sample standard deviation of those 10 means (denominator 9). The terminal shows the overall daily mean and the replication SD. The summary file `output/mean_daily.csv` retains the four mean columns and adds four columns ending in `_replication_sd`.

```text
                           mean  replication_sd
patient_visit_volume  53.582200        0.289334
exam_volume           70.693800        0.422865
mean_wait_minutes     10.797963        0.309458
total_rvu            232.588898        1.348238
```

Both examples run the same-day workflow only. The runner does not invoke the separate baseline file.

## Assumptions

- Retain the source hourly arrivals, exam mix, historical no-shows, staffing, service distributions and 44/28/28 risk distribution. The NC recall probabilities for attending screening mammography patients are 6%, 12% and 18% for RSS 1, 2 and 3 respectively. Every recalled screener receives same-day diagnostics regardless of RSS. Unrecalled screeners receive screening alone.
- Draw diagnostic mammography plus ultrasound (70%), mammography alone (15%) or ultrasound alone (15%). Match and remove the corresponding future visit without refill, using the original follow-up timing and original scheduled hour for RVU weighting. No new triage, acceptance or reader-search delay is sampled.
- An assigned reader starts each same-day read immediately after acquisition. Reading time still occupies the machine. Other pathways compete for four local radiologists. Equipment and other queues remain constrained. No remote site or routing algorithm is simulated.
- Each day starts at 07:00. Arrivals stop at 16:30. Processes finish even after hours, but all four outcomes use only attended, uncanceled visits exiting before 17:00. A visit ending after cutoff contributes no components to the reported day.

## Outcomes

1. Patient visit volume counts completed encounters, including a combined visit once. Unlike the source volume reports, no-shows do not count.
2. Exam volume counts screening and each diagnostic modality separately. Biopsy bundles follow the original counting convention.
3. Mean wait in minutes sums actual SimPy resource queue delays per visit and averages across completed visits. This replaces the source estimate based on expected service durations. Modeled time spent using public and gowned waiting rooms is excluded from queue delay. The summary gives equal weight to each day with completed visits.
4. Total RVU sums the source work, practice expense and malpractice RVUs using Site 1 hourly weights. No dollar conversion or geographic adjustment is applied.

The scenario does not estimate an effect of sharing versus local-only coverage. The results depend on the assumed recall rates and cannot be equated with five-site study results.
