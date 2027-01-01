
# SPIE Medical Imaging 2027

**Multi-Agentic Risk-Stratification and Resource-Routing Mammography Screening Workflow to Enable Same-Day Diagnostic Workup: A Framework and Outcome Analysis**

The paper proposes a conceptual framework in which three AI agents assess breast cancer risk, check radiologist availability, and coordinate same-day diagnostic workup. The agents have yet to be implemented or clinically validated.

To inform future implementation, we developed a simplified discrete-event simulation of risk-stratified screening and cross-site radiologist sharing at five breast imaging centers. The model simulates risk categories and recall decisions. Both scenarios use the same screening strategy, so the comparison isolates the effect of allowing radiologists to interpret diagnostic images across sites.

<img width="3764" height="2714" alt="agentic 1ss drawio (7)" src="https://github.com/user-attachments/assets/c7561c30-1fc3-4d84-94e3-3a08f4df16cf" />

## Run the simulation

From the repository folder containing `run_simulation.py`, run these commands in PowerShell.

```powershell
python -m pip install -r requirements.txt
python -m unittest -v
python run_simulation.py
```

The full run prints the manuscript tables and saves CSVs and the routing heatmap (PNG and PDF) in `output_rss3_3x10min/`. To regenerate the tables and heatmap from saved results, run `python post_simulation_analysis.py`.

## Study design

- Both scenarios use the same appointments and the risk-stratified screening (RSS) categories described by [Lin et al., JACR (2025)](https://pubmed.ncbi.nlm.nih.gov/40044308/). All high-risk (RSS 3) screenings receive immediate review. Only recalled RSS 3 patients receive same-day workup. Recalled RSS 1 and 2 patients are scheduled for a later visit.
- Without sharing, patients wait for a local reader. With sharing, patients keep their local queue position while the model checks other sites. Each radiologist has three random 10-minute remote reading windows per day. Local work takes priority, and each remote read must fit in one window.
- Each scenario includes 10 paired replications of 365 observation days after 29 warm-up days per replication, for 3,650 observation days across the network.

## Results

### Table 3. Remote interpretations by requesting site

With sharing, 178 of 13,504 same-day visits (1.32%) involved at least one remote read. Mammography and ultrasound count as separate reads. The table includes visits ending after closing.

| Requesting site | Total same-day reads | Remote reads | Remote reads (%) |
| --- | ---: | ---: | ---: |
| 1 | 7,274 | 1 | 0.01% |
| 2 | 6,276 | 162 | 2.58% |
| 3 | 4,701 | 10 | 0.21% |
| 4 | 2,492 | 15 | 0.60% |
| 5 | 2,299 | 0 | 0.00% |
| **Overall** | **23,042** | **188** | **0.82%** |

### Table 4. Daily outcomes across five sites

Only visits completed before 5 PM are included. Values are means (SD) across 10 replications. Two-sided Wilcoxon signed-rank tests compare replication means paired by seed.

| Outcome | Without sharing | With sharing | Change | p-value |
| --- | ---: | ---: | ---: | ---: |
| Patient visits | 152.27 (0.52) | 152.27 (0.52) | 0.0000 | 1.000 |
| Examinations | 197.19 (0.78) | 197.19 (0.78) | +0.0003 | 1.000 |
| Waiting time per visit (min) | 8.59 (0.16) | 8.58 (0.16) | −0.0070 | 0.002 |
| Total unadjusted RVUs | 598.13 (2.80) | 598.13 (2.79) | +0.0009 | 0.750 |

### Table 5. Waiting time changes for same-day diagnostic patients

Each cell shows the visit count and mean change in minutes (with sharing minus without sharing). Only visits completed before 5 PM in both scenarios are included. Waiting time excludes service time. NA means the group had no visits.

| Site | All visits | Unchanged | Shorter wait | Longer wait |
| --- | ---: | ---: | ---: | ---: |
| 1 | 3,401 (0.00) | 3,398 (0.00) | 1 (−0.82) | 2 (+1.93) |
| 2 | 3,291 (−0.44) | 3,115 (0.00) | 162 (−9.37) | 14 (+5.14) |
| 3 | 2,459 (−0.04) | 2,449 (0.00) | 10 (−8.95) | 0 (NA) |
| 4 | 1,333 (−0.04) | 1,320 (0.00) | 13 (−4.59) | 0 (NA) |
| 5 | 1,004 (0.00) | 1,004 (0.00) | 0 (NA) | 0 (NA) |
| **Overall** | **11,488 (−0.14)** | **11,286 (0.00)** | **186 (−8.97)** | **16 (+4.74)** |
