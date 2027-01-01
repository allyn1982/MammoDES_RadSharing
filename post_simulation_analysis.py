import numpy as np
from scipy import stats
from pathlib import Path
from functools import lru_cache
import pandas as pd

from params import (
    OUTPUT_DIR, PROJECT_DIR, REMOTE_SLOTS, SITES, SLOT_MINUTES, STAFFING_BY_SITE,
)

# January 2025 CMS Physician Fee Schedule (RVU25A), before GPCI adjustment.
# Biopsy uses facility practice expense and includes the post-biopsy mammogram.
EXAM_RVU_COMPONENTS = {
    "Screen Mammo 0.76": (0.76, 3.04, 0.05),
    "Screen Mammo 0.6": (0.60, 0.94, 0.03),
    "Dx Mammo 1.68": (1.00 + 0.68, 3.69 + 1.81, 0.06 + 0.05),
    "Dx Mammo 0": (0.0, 0.0, 0.0),
    "Dx Mammo 1": (1.00, 3.69, 0.06),
    "Dx Mammo 0.81": (0.81, 2.90, 0.06),
    "Dx US 0.68": (0.68, 1.81, 0.05),
    "Screen US 0.73": (0.73, 2.28, 0.05),
    "Bx US 3.91": (3.10 + 0.81, 1.13 + 2.90, 0.30 + 0.06),
    "Bx Mammo 4.1": (3.29 + 0.81, 1.20 + 2.90, 0.33 + 0.06),
    "Bx MRI 4.45": (3.64 + 0.81, 1.33 + 2.90, 0.33 + 0.06),
    "MRI 1.6": (1.60, 4.96, 0.09),
    "MRI 1.45": (1.45, 4.92, 0.08),
    "MRI 2.3": (2.30, 7.95, 0.16),
    "MRI 2.1": (2.10, 7.97, 0.15),
}
exam_type_rvu_dict = {exam: sum(parts) for exam, parts in EXAM_RVU_COMPONENTS.items()}

# CY 2025, locality 18. Order: physician work, practice expense, malpractice.
LA_GPCI_2025 = (1.042, 1.194, 0.690)
CONVERSION_FACTOR_2025 = 32.3465
adjusted_rvus = {
    exam: sum(rv * index for rv, index in zip(parts, LA_GPCI_2025))
    for exam, parts in EXAM_RVU_COMPONENTS.items()
}


@lru_cache(maxsize=None)
def matched_rvu_weights(site='Site_1', *, adjusted=False):
    mix = pd.read_csv(PROJECT_DIR / "data" / f"exam_percent_rvu_{site}.csv").set_index("exam_type_rvu")
    amounts = adjusted_rvus if adjusted else exam_type_rvu_dict
    values = pd.Series(amounts)
    result = {}
    for hour in range(7, 17):
        weights = mix[f"h_{hour}"]
        expected = {}
        for exam, prefix in (("screen", "Screen Mammo "), ("dx mammo", "Dx Mammo "), ("mri", "MRI ")):
            variants = values.loc[values.index.str.startswith(prefix)]
            variant_weights = weights.reindex(variants.index)
            total = variant_weights.sum()
            expected[exam] = (variants * variant_weights).sum() / total if total > 0 else variants.mean()
        expected.update({
            "dx us": amounts["Dx US 0.68"],
            "screen us": amounts["Screen US 0.73"],
            "us bx": amounts["Bx US 3.91"],
            "mammo bx": amounts["Bx Mammo 4.1"],
            "mri-guided bx": amounts["Bx MRI 4.45"],
        })
        expected["dx mammo us"] = expected["dx mammo"] + expected["dx us"]
        result[hour] = expected
    return result

EXAM_COMPONENTS = {
    "dx mammo us": ("dx mammo", "dx us"),
    "screen + dx mammo": ("screen", "dx mammo"),
    "screen + dx us": ("screen", "dx us"),
    "screen + dx mammo us": ("screen", "dx mammo", "dx us"),
}


CLOSING_HOUR = 10  # Hours after 07:00


def outcomes(records, *, site="Site_1"):
    """Count visits completed before 17:00."""
    weights = matched_rvu_weights(site)
    geographic = matched_rvu_weights(site, adjusted=True)
    adjusted_total = 0.0
    visits = exams = 0
    wait = rvu = operating_hours = 0.0
    for row in records:
        if row['exit_system_ts'] >= CLOSING_HOUR:
            continue
        operating_hours = max(operating_hours, row['exit_system_ts'])
        visits += 1
        wait += row['wait_minutes']
        exam = row['patient_type']
        exams += len(EXAM_COMPONENTS.get(exam, (exam,)))
        hour = int(row['arrival_ts']) + 7
        if exam.startswith('screen + '):
            rvu += weights[hour]['screen']
            adjusted_total += geographic[hour]['screen']
            hour = row['dx_hour']
            exam = exam[len('screen + '):]
        rvu += weights[hour][exam]
        adjusted_total += geographic[hour][exam]
    return dict(patient_visit_volume=visits, exam_volume=exams,
                mean_wait_minutes=wait / visits if visits else float('nan'),
                total_rvu=rvu, operating_hours=operating_hours,
                gpci_adjusted_rvu=adjusted_total,
                medicare_fee_usd=adjusted_total * CONVERSION_FACTOR_2025)



def exact_paired_wilcoxon(differences):
    # Same two-sided signed-rank test as NC. Count rank sums without
    # enumerating all sign assignments. Doubled ranks handle ties exactly.
    delta = np.round(np.asarray(differences, dtype=float), 9)
    delta = delta[delta != 0]
    if not len(delta):
        return 1.0
    ranks = (2 * stats.rankdata(abs(delta))).astype(int)
    observed = min(ranks[delta > 0].sum(), ranks[delta < 0].sum())
    counts = {0: 1}
    for rank in ranks:
        for total, count in list(counts.items()):
            if total + rank <= observed:
                counts[total + rank] = counts.get(total + rank, 0) + count
    return min(1.0, 2 * sum(counts.values()) / (2 ** len(delta)))


def compare_workflows(daily):
    if set(daily.workflow) != {'sharing', 'no_sharing'}:
        raise ValueError('Expected only sharing and no_sharing')
    paired = daily.set_index(['seed', 'day', 'workflow'], verify_integrity=True)
    local = paired.xs('no_sharing', level='workflow').sort_index()
    shared = paired.xs('sharing', level='workflow').sort_index()
    if not local.index.equals(shared.index):
        raise ValueError('Sharing and no sharing must have matching seeds and days')
    rows = []
    for metric in local:
        # Exclude an undefined daily wait from both sides of that pair.
        matched = pd.concat([local[metric], shared[metric]], axis=1).dropna()
        means = matched.groupby(level='seed').mean()
        b, s = means.iloc[:, 0], means.iloc[:, 1]
        diff = s - b
        n = len(diff)
        change = diff.mean()
        margin = stats.t.ppf(.975, n - 1) * diff.std(ddof=1) / np.sqrt(n) if n > 1 else np.nan
        rows.append(dict(outcome=metric, local_mean=b.mean(), local_sd=b.std(ddof=1),
                         shared_mean=s.mean(), shared_sd=s.std(ddof=1),
                         change=change, change_pct=100 * change / b.mean() if b.mean() else np.nan,
                         ci_low=change - margin, ci_high=change + margin,
                         p_value=exact_paired_wilcoxon(diff) if n > 1 else np.nan))
    table = pd.DataFrame(rows).set_index('outcome')
    # For mean_wait_minutes this sums daily means, not total patient minutes.
    table['annual_change_260d'] = 260 * table['change']
    return table


AGENT_NOTE = ("The proposed levels apply only to the tasks listed and follow Feng et al. (2025), "
              "Levels of Autonomy for AI Agents. The simulation assumes immediate screening review "
              "and automatic acceptance by eligible readers.")


def routing_counts(folder):
    log = pd.read_csv(folder / 'reader_assignments.csv', float_precision='round_trip')
    capacity = {k: v['num_radiologist'] for k, v in STAFFING_BY_SITE.items()}
    if not log.reader_number.between(1, log.reader_site.map(capacity)).all():
        raise ValueError('Unknown reader')
    if (log.ready_hour > log.start_hour).any() or (log.start_hour > log.end_hour).any():
        raise ValueError('Invalid interpretation times')
    keys = ['workflow', 'seed', 'day', 'reader_site', 'reader_number']
    ordered = log.sort_values(keys + ['start_hour', 'end_hour'])
    if (ordered.groupby(keys).end_hour.shift() > ordered.start_hour).any():
        raise ValueError('Overlapping diagnostic interpretations')
    local = log[log.workflow == 'no_sharing']
    shared = log[log.workflow == 'sharing']
    if (local.home_site != local.reader_site).any():
        raise ValueError('Remote read in local-only workflow')
    visits = ['seed', 'day', 'home_site', 'visit', 'modality']
    if local.duplicated(visits).any() or shared.duplicated(visits).any():
        raise ValueError('Duplicate interpretation')
    if not local.set_index(visits).sort_index().index.equals(shared.set_index(visits).sort_index().index):
        raise ValueError('Different diagnostic cases between workflows')
    counts = pd.crosstab(shared.home_site, shared.reader_site).reindex(
        index=SITES, columns=SITES, fill_value=0)
    counts.to_csv(folder / 'routing_matrix.csv')
    remote = shared[shared.reader_site != shared.home_site]
    window_path = folder / 'remote_windows.csv'
    windows = pd.read_csv(window_path,float_precision='round_trip')
    key = ['seed','day','reader_site','reader_number']
    windows = windows.sort_values(key+['open_hour'])
    counts_per_reader = windows.groupby(key).size()
    if not counts_per_reader.eq(REMOTE_SLOTS).all() or (windows.groupby(key).close_hour.shift() > windows.open_hour).any():
        raise ValueError('Missing or overlapping reader slots')
    if not windows.reader_number.between(1,windows.reader_site.map(capacity)).all():
        raise ValueError('Invalid reader calendar')
    lengths = windows.close_hour-windows.open_hour
    if not ((lengths*60-SLOT_MINUTES).abs()<1e-8).all():
        raise ValueError('Unexpected slot length')
    if (windows.open_hour < 0).any() or (windows.close_hour > 10).any() or (lengths < 0).any() or lengths.round(10).nunique()!=1:
        raise ValueError('Invalid remote window bounds')
    if not windows.groupby(['seed','day']).size().eq(REMOTE_SLOTS*sum(capacity.values())).all():
        raise ValueError('Incomplete reader calendar')
    check = remote.reset_index().merge(windows,on=key,how='left')
    fits = (check.start_hour>=check.open_hour)&(check.start_hour<check.close_hour)&(check.end_hour<=check.close_hour)
    if check.loc[fits,'index'].nunique() != len(remote):
        raise ValueError('Remote assignment outside reader window')
    return dict(reads=len(shared), remote_reads=len(remote),
                remote_visits=len(remote.drop_duplicates(visits[:-1])),
                queued_without_sharing=int((local.start_hour > local.ready_hour).sum()),
                queued_with_sharing=int((shared.start_hour > shared.ready_hour).sum()))


def summarize_visits(folder):
    visits=pd.read_csv(folder/'same_day_visits.csv')
    keys=['site','seed','day','patient_id']
    arms=['no_sharing','sharing']
    log=pd.read_csv(folder/'reader_assignments.csv').rename(columns={'home_site':'site','visit':'patient_id'})
    observed=visits.set_index(keys+['workflow'],verify_integrity=True).sort_index().index
    traced=log.drop_duplicates(keys+['workflow']).set_index(keys+['workflow']).sort_index().index
    if not observed.equals(traced):
        raise ValueError('Visit and reader logs disagree')
    a,b=[visits[visits.workflow==w].set_index(keys).sort_index() for w in arms]
    if not a.index.equals(b.index):
        raise ValueError('Patient sets differ across policies')
    rows=[]
    paired=(a.exit_hour < CLOSING_HOUR)&(b.exit_hour < CLOSING_HOUR)
    saved=(a.wait_minutes-b.wait_minutes)[paired].reset_index(name='minutes')
    closed=visits[visits.exit_hour < CLOSING_HOUR]
    for site in ['All']+sorted(visits.site.unique()):
        cohort=closed if site=='All' else closed[closed.site==site]
        values=saved if site=='All' else saved[saved.site==site]
        daily=cohort.groupby(['seed','day','workflow']).wait_minutes.mean().unstack().reindex(columns=arms).dropna()
        reps=daily.groupby(level=0).mean()
        delta=reps.no_sharing-reps.sharing
        shorter=values.minutes[values.minutes>1e-8]
        longer=values.minutes[values.minutes< -1e-8]
        rows.append(dict(site=site,window='10 hours',matched=len(values),shorter=len(shorter),
            unchanged=len(values)-len(shorter)-len(longer),longer=len(longer),
            shorter_mean_min=shorter.mean(),longer_mean_min=-longer.mean(),
            matched_days=len(daily),local_min=reps.no_sharing.mean(),
            shared_min=reps.sharing.mean(),seconds_saved=delta.mean()*60,
            p_value=exact_paired_wilcoxon(delta) if len(delta)>1 else None))
    pd.DataFrame(rows).to_csv(folder/'same_day_waits_by_site.csv',index=False)


def analyze_run(folder):
    """Validate saved assignments and regenerate the summaries, tables and heatmap."""
    folder = Path(folder)
    report = pd.DataFrame([routing_counts(folder)])
    report.to_csv(folder / 'routing_counts.csv', index=False)
    print(report.to_string(index=False))
    summarize_visits(folder)
    print_tables(folder)


def agent_summary():
    """Conceptual roles in Figure 2. These levels are not simulation outcomes."""
    return pd.DataFrame([
        ('Risk assessment', 'Level 5 (observer)',
         'Retrieves clinical history and screening images, obtains risk scores and sends them to the manager.',
         'The agent generates scores without approval. A radiologist determines whether diagnostic workup is needed.'),
        ('Availability checking', 'Level 5 (observer)',
         'Checks calendars across sites, reports reader availability and updates calendars after confirmation.',
         'Calendar checks are automatic. The selected radiologist accepts or declines the assignment.'),
        ('Manager', 'Level 4 (approver)',
         'Flags high-risk examinations, ranks available readers and contacts the next reader if a request is declined.',
         'Radiologists decide whether to recall the patient and whether to accept a remote read.')
    ], columns=['Agent', 'Autonomy level (human role)', 'Agent functions', 'Human oversight'])


def manuscript_tables(folder):
    """Read one completed run. Differences are shared minus not shared."""
    folder = Path(folder)
    metrics = pd.read_csv(folder / 'sharing.csv', index_col='outcome', float_precision='round_trip')
    rows = []
    for key, label in [('patient_visit_volume', 'Patients/day'), ('exam_volume', 'Exams/day'),
                       ('mean_wait_minutes', 'Wait (hours)'), ('total_rvu', 'RVU/day')]:
        r = metrics.loc[key]
        scale = 60 if key == 'mean_wait_minutes' else 1
        def pair(mean, sd):
            spread = f'{sd/scale:.2f}' if pd.notna(sd) else 'NA'
            return f'{mean/scale:.2f} ({spread})'
        rows.append([label, pair(r.local_mean, r.local_sd), pair(r.shared_mean, r.shared_sd),
                     r.change/scale, r.change_pct/100, r.p_value])
    t4 = pd.DataFrame(rows, columns=['Outcome', 'Not shared (SD)', 'Shared (SD)',
                                     'Difference', '% Change', 'p-value']).set_index('Outcome')

    # The routing matrix counts diagnostic components, including local reads.
    tx = pd.read_csv(folder / 'routing_matrix.csv', index_col='home_site')
    sites = list(tx.index)
    # Each row is a requesting site. Include local reads in the denominator.
    counts = tx[sites]
    totals = counts.sum(axis=1)
    remote = totals - np.diag(counts.to_numpy())
    t3 = pd.DataFrame({'Total same-day reads': totals, 'Remote reads': remote})
    t3.loc['Overall'] = t3.sum(axis=0)
    denominator = t3['Total same-day reads']
    t3['Remote reads (%)'] = t3['Remote reads'] / denominator.where(denominator > 0)
    t3.index = pd.Index([name.replace('_', ' ') for name in t3.index], name='Requesting site')
    tx = counts.astype(object)
    for site in sites:
        tx.loc[site, site] = '-'
    tx.index.name = 'Request site'

    # Reconstruct the visit-weighted mean, not the average of daily averages.
    summary = pd.read_csv(folder / 'same_day_waits_by_site.csv')
    summary = summary[summary.window == '10 hours'].set_index('site', verify_integrity=True)
    def cell(n, mean):
        if not n:
            return '0 (NA)'
        if pd.isna(mean):
            raise ValueError('Missing mean for a nonempty wait group')
        value = '0.00' if round(mean, 2) == 0 else f'{mean:+.2f}'
        return f'{int(n):,} ({value})'
    rows = []
    for site in sites:
        if site not in summary.index:
            rows.append([site] + [cell(0, 0)]*4)
            continue
        r = summary.loc[site]
        if r.matched != r.unchanged + r.shorter + r.longer:
            raise ValueError('Inconsistent matched visit counts')
        shorter = -r.shorter_mean_min if r.shorter else 0
        longer = r.longer_mean_min if r.longer else 0
        mean = (r.shorter*shorter + r.longer*longer)/r.matched if r.matched else 0
        rows.append([site, cell(r.matched, mean), cell(r.unchanged, 0),
                     cell(r.shorter, shorter), cell(r.longer, longer)])
    t5 = pd.DataFrame(rows, columns=['Site','All','Unchanged','Decreased','Increased']).set_index('Site')
    return t3, t4, t5, tx


def save_routing_heatmap(tx, folder):
    """Plot fulfilled remote interpretations from the same matrix as Table X."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.figure import Figure
    from matplotlib.ticker import MaxNLocator

    labels = [s.replace('_', ' ') for s in tx.index]
    n = len(labels)
    values = tx.to_numpy(dtype=object, copy=True)
    np.fill_diagonal(values, 0)
    values = values.astype(float)
    if not np.isfinite(values).all() or (values < 0).any() or (values % 1).any():
        raise ValueError('Remote counts must be nonnegative integers')
    counts = np.ma.array(values, mask=np.eye(n, dtype=bool))
    ticks = MaxNLocator(nbins=5, integer=True).tick_values(0, max(1, values.max()))
    colors = LinearSegmentedColormap.from_list(
        'remote', ['#eff7fa', '#9bd6df', '#469fbc', '#176093', '#092e59'])
    colors.set_bad('#e2e5e9')
    ink = '#142f48'
    fig = Figure(figsize=(7.2, 7.2), facecolor='white')
    FigureCanvasAgg(fig)
    ax = fig.add_axes([.205, .235, .635, .635])
    image = ax.imshow(counts, cmap=colors, vmin=0, vmax=ticks[-1], interpolation='nearest')
    ax.set_xticks(range(n))
    ax.set_yticks(range(n))
    ax.set_xticklabels(labels)
    ax.set_yticklabels(labels)
    ax.xaxis.tick_top()
    ax.xaxis.set_label_position('top')
    ax.tick_params(length=0, pad=9, labelsize=11, colors=ink)
    ax.set_xlabel('Reading site', fontsize=13, color=ink, weight='bold', labelpad=12)
    ax.set_ylabel('Requesting site', fontsize=13, color=ink, weight='bold', labelpad=12)
    for spine in ax.spines.values():
        spine.set_visible(False)
    for edge in np.arange(.5, n-1):
        ax.axhline(edge, color='white', lw=2)
        ax.axvline(edge, color='white', lw=2)
    for i, j in np.ndindex(values.shape):
        v = values[i,j]
        color = 'white' if v/ticks[-1] >= .59 else ink
        ax.text(j, i, '\u2014' if i == j else f'{v:,.0f}', ha='center', va='center',
                color='#657384' if i == j else color, fontsize=14, weight='bold')
    def total(x, y, label):
        ax.text(x, y, label, transform=ax.transAxes, ha='center', va='center',
                color=ink, fontsize=11, weight='bold', clip_on=False)
    total(1.115, 1.045, 'Total')
    total(-.10, -.072, 'Total')
    for i in range(n):
        total(1.115, 1-(i+.5)/n, f'{values[i,:].sum():,.0f}')
        total((i+.5)/n, -.072, f'{values[:,i].sum():,.0f}')
    total(1.115, -.072, f'{values.sum():,.0f}')
    bar = fig.colorbar(image, cax=fig.add_axes([.205, .104, .635, .022]),
                       orientation='horizontal', ticks=ticks)
    bar.outline.set_visible(False)
    bar.ax.tick_params(length=0, colors=ink, labelsize=10)
    bar.set_label('Completed remote interpretations', color=ink, fontsize=11)
    for ext in ('png', 'pdf'):
        path = Path(folder) / ('routing_heatmap.' + ext)
        fig.savefig(path, dpi=300, facecolor='white')
        print('Saved', path)


def print_tables(folder):
    t3, t4, t5, tx = manuscript_tables(folder)
    print('\nTable 2. Agent functions and proposed autonomy levels in the conceptual workflow.')
    for agent, level, functions, oversight in agent_summary().itertuples(index=False, name=None):
        print(f'{agent} | {level}')
        print(f'  Functions: {functions}')
        print(f'  Human oversight: {oversight}')
    print(AGENT_NOTE)
    print('\nTable 3. Remote interpretations among same-day diagnostic reads by requesting site.')
    print(t3.to_string(na_rep='NA', formatters={
        'Total same-day reads': '{:,.0f}'.format, 'Remote reads': '{:,.0f}'.format,
        'Remote reads (%)': '{:.2%}'.format}))
    print('\nTable 4. Five-site daily outcomes before 17:00, mean (SD). Shared minus not shared.')
    print(t4.to_string(na_rep='NA', formatters={
        'Difference': '{:+.4f}'.format, '% Change': '{:+.4%}'.format, 'p-value': '{:.4f}'.format}))
    print('\nTable 5. Same-day patients completing before 17:00 in both workflows.')
    print('Patient count (mean change in waiting minutes, shared minus not shared).')
    print(t5.to_string())
    print('\nTable X. Completed remote interpretations by requesting site (rows) and reading site (columns).')
    print(tx.to_string())
    save_routing_heatmap(tx, folder)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Print SPIE Tables 2, 3, 4, 5 and X from a completed simulation')
    parser.add_argument('--output', type=Path, default=OUTPUT_DIR)
    analyze_run(parser.parse_args().output)
