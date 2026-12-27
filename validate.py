"""Independent reconciliation of SQL, calendar, cleaned data and source rows."""
import json, sqlite3
import pandas as pd
import numpy as np
from pathlib import Path
P=Path(__file__).resolve().parent; O=P/'outputs'
r=pd.read_csv(P/'data/raw/orders.csv'); d=pd.read_parquet(O/'orders_clean.parquet'); cal=pd.read_csv(O/'store_nights.csv'); a=pd.read_csv(P/'data/raw/experiment_assignment.csv')
assert len(r)-r.order_id.nunique()==3702
assert r.created_at.str.endswith('Z').sum()==102224
assert len(d)==r.query("status=='DELIVERED' and not is_test").order_id.nunique()
assert d.created_ist.dt.hour.eq(d.hour).all()
assert d.band.eq(np.where(d.hour<4,'Night','Day')).all()
assert d.post_launch.eq(d.created_ist.ge(pd.Timestamp('2026-09-28')).astype(int)).all()
p=d[d.post_launch.eq(1)]; n=p[p.band.eq('Night')]
assert len(cal)==16*56 and cal.store_cost.sum()==16*56*2300
assert cal.orders.sum()==len(n)
assert np.isclose(n.cm.sum(),n.variable_cm.sum()-cal.store_cost.sum())
assert np.isclose(p.groupby('city').net_gmv.sum().sum(),p.gmv.sum()-p.refund.sum())
assert np.isclose(d.refund.sum(),-r.drop_duplicates('order_id').query("status=='REFUNDED' and not is_test").gmv.sum())
assert set(a.customer_id)==set(pd.read_csv(P/'data/raw/customers.csv').customer_id)
assert n.query("experiment_group=='free_delivery'").delivery_fee.eq(0).all()
assert n.query("experiment_group=='control'").delivery_fee.eq(25).all()
with sqlite3.connect(O/'analysis.sqlite') as c:
    for q in json.loads((O/'answers.json').read_text()):
        got=pd.read_sql_query(q['query'],c).to_dict('records')
        assert got==q['answer'],q['question']
print('PASS: raw counts, exact order uniqueness, timestamps, refund reconciliation, full store-night calendar, financial reconciliation, assignments, treatment compliance, all 12 SQL results.')
