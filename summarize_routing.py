"""Check logged same-day reads and summarize reader assignments."""

import pandas as pd

from run_simulation import OUTPUT_DIR, SITES, STAFFING_BY_SITE, REMOTE_SLOTS, SLOT_MINUTES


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


def summarize(root=OUTPUT_DIR):
    report = pd.DataFrame([routing_counts(root)])
    report.to_csv(root / 'routing_counts.csv', index=False)
    print(report.to_string(index=False))


if __name__ == '__main__':
    summarize()
