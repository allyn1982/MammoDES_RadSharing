# SPIE 2027 | Site 1 same-day diagnostics

Adapted from the neighboring Cost_benefit_paper_github project. Only the Site 1 input CSVs are used. This single-scenario simulation assumes completed triage and an available reader for each same-day diagnostic component.

## Run

From this folder, run the following commands in an environment with Python 3.7 or later and compatible versions of NumPy, pandas and SimPy.

```
python -m pip install -r requirements.txt
python -m unittest -v
python run_simulation.py
```

For a short separate run use `python run_simulation.py --days 10 --seeds 826 --output trial`. The default run replaces output/daily.csv and output/mean_daily.csv. The former has seed and day identifiers plus the four outcomes. The latter averages the daily values over 500 reported workdays per seed and 10 seeds. Each seed starts with 29 additional schedule days to establish cancellations.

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
