from pathlib import Path
import pandas as pd
from post_simulation_analysis import exact_paired_wilcoxon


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
    for label,cut in [('10 hours',10),('Serve all',float('inf'))]:
        paired=(a.exit_hour<cut)&(b.exit_hour<cut)
        saved=(a.wait_minutes-b.wait_minutes)[paired].reset_index(name='minutes')
        closed=visits[visits.exit_hour<cut]
        for site in ['All']+sorted(visits.site.unique()):
            cohort=closed if site=='All' else closed[closed.site==site]
            values=saved if site=='All' else saved[saved.site==site]
            daily=cohort.groupby(['seed','day','workflow']).wait_minutes.mean().unstack().reindex(columns=arms).dropna()
            reps=daily.groupby(level=0).mean()
            delta=reps.no_sharing-reps.sharing
            shorter=values.minutes[values.minutes>1e-8]
            longer=values.minutes[values.minutes< -1e-8]
            rows.append(dict(site=site,window=label,matched=len(values),shorter=len(shorter),
                unchanged=len(values)-len(shorter)-len(longer),longer=len(longer),
                shorter_mean_min=shorter.mean(),longer_mean_min=-longer.mean(),
                matched_days=len(daily),local_min=reps.no_sharing.mean(),
                shared_min=reps.sharing.mean(),seconds_saved=delta.mean()*60,
                p_value=exact_paired_wilcoxon(delta) if len(delta)>1 else None))
    pd.DataFrame(rows).to_csv(folder/'same_day_waits_by_site.csv',index=False)


if __name__=='__main__':
    import sys
    from run_simulation import OUTPUT_DIR
    summarize_visits(Path(sys.argv[1]) if len(sys.argv)>1 else OUTPUT_DIR)

