# SPIE Medical Imaging 2027

**Multi-Agentic Risk-Stratification and Resource-Routing Mammography Screening Workflow to Enable Same-Day Diagnostic Workup: A Framework and Outcome Analysis**

## Simulation scope

This simulation focuses on the radiologist-sharing component of the project at Site 1. It assumes that clinical and imaging risk models have already flagged high-risk patients and that a screening radiologist has confirmed the need for same-day diagnostic workup. The simulation represents these confirmed cases as screening recalls. All recalled patients receive same-day workup, regardless of their simulated risk category.

For each confirmed case, the model assumes that cross-site sharing has secured a radiologist who can interpret the diagnostic images as soon as they are acquired. The simulation includes interpretation time and local equipment queues. It does not simulate the search for an available radiologist.

<img width="5646" height="4803" alt="agentic 1ss drawio" src="https://github.com/user-attachments/assets/e46aa0aa-63f8-468f-a588-0d1637ebca06" />


![Uploading agentic 1ss.drawio.png…]()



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

The default command simulates 500 reported workdays for each of 10 seeds. Each seed includes 29 additional warm-up days to establish cancellations.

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

The command runs only the same-day workflow. The separate baseline file is not invoked.
