"""Reproduce cleaned data, SQL answers, experiment, and dashboard inputs."""
from pathlib import Path
import json, sqlite3
import numpy as np
import pandas as pd
from scipy import stats
ROOT=Path(__file__).resolve().parent
RAW=ROOT/'data/raw'; OUT=ROOT/'outputs'; OUT.mkdir(exist_ok=True)
LAUNCH=pd.Timestamp('2026-09-28'); END=LAUNCH+pd.Timedelta(weeks=8)
def load(name): return pd.read_csv(RAW/f'{name}.csv')
def save(df,name): df.to_csv(OUT/f'{name}.csv',index=False)
def run():
    raw=load('orders'); stores=load('stores'); riders=load('riders'); customers=load('customers'); assignment=load('experiment_assignment'); costs=load('cost_rider_by_hour')
    cost=json.loads((RAW/'cost_sheet.json').read_text())
    audit=[]
    def log(issue,before,affected,after,fix): audit.append(dict(issue=issue,before=int(before),affected=int(affected),after=int(after),fix=fix))
    cities={'bengaluru':'Bengaluru','bangalore':'Bengaluru','blr':'Bengaluru','mumbai':'Mumbai','bombay':'Mumbai','gurugram':'Gurugram','gurgaon':'Gurugram','hyderabad':'Hyderabad','hyd':'Hyderabad'}
    n=len(raw); utc=raw.created_at.str.endswith('Z'); assert (utc==(raw.source_system=='legacy_pos')).all()
    log('Raw UTC timestamps',n,utc.sum(),0,'Convert UTC to IST (+05:30); leave app timestamps unchanged. Row count unchanged.')
    log('Raw city aliases',n,(~raw.city.isin(stores.city)).sum(),0,'Map case and aliases to canonical cities. Row count unchanged.')
    d=raw.drop_duplicates().copy(); log('Exact duplicated rows',n,n-len(d),len(d),'Drop identical raw rows')
    d['city']=d.city.str.strip().str.lower().map(cities); assert d.city.notna().all()
    utc2=d.created_at.str.endswith('Z')
    ts=pd.to_datetime(d.created_at.str.replace('T',' ',regex=False).str.replace('Z','',regex=False),format='%Y-%m-%d %H:%M:%S')
    d['created_ist']=ts+pd.to_timedelta(utc2.astype(int)*330,unit='m')
    # Duplicates must agree on all business fields after normalization.
    keys=[c for c in d.columns if c not in ['created_at','source_system']]
    assert not d.loc[d.order_id.duplicated(False),keys].groupby('order_id').nunique(dropna=False).gt(1).any().any()
    before=len(d); d=d.drop_duplicates('order_id').copy()
    log('Normalized duplicate IDs',before,before-len(d),len(d),'One row per ID after checking normalized business fields agree')
    log('Test orders',len(d),d.is_test.sum(),(~d.is_test).sum(),'Exclude test rows before joining refunds')
    d=d[~d.is_test].copy()
    for name,dim,key in [('stores',stores,'store_id'),('riders',riders,'rider_id'),('customers',customers,'customer_id'),('assignment',assignment,'customer_id')]:
        assert dim[key].is_unique
        missing=(~d[key].isin(dim[key])).sum()
        log('Missing '+name+' key',len(d),missing,len(d),'Validate dimension coverage'); assert missing==0
        if 'city' in dim:
            mismatch=(d.city!=d[key].map(dim.set_index(key).city)).sum()
            log(name+' city mismatch',len(d),mismatch,len(d),'Validate canonical order city against dimension'); assert mismatch==0
    log('Blank promo code',len(d),d.promo_code.isna().sum(),len(d),'Retain as no promo')
    log('Missing delivered duration',len(d),d.delivered_minutes.isna().sum(),len(d),'Expected for cancelled/refunded; check delivered rows below')
    r=d[d.status.eq('REFUNDED')].copy(); assert (r.gmv<0).all(); assert r.order_id.str.endswith('-R').all()
    r['parent_id']=r.order_id.str.replace(r'-R$','',regex=True)
    delivery=d[d.status.eq('DELIVERED')].copy()
    orphan=~r.parent_id.isin(delivery.order_id)
    log('Refunds without valid delivered parent',len(r),orphan.sum(),(~orphan).sum(),'Exclude unmatched from delivered-order metrics')
    refund=r.loc[~orphan].groupby('parent_id').gmv.sum().mul(-1)
    log('Negative refund rows',len(d),len(r),len(d)-len(r),'Separate ledger; attach absolute amount to parent order, never count as an order')
    log('Cancelled rows',len(d)-len(r),d.status.eq('CANCELLED').sum(),len(delivery),'Exclude non-delivered rows')
    assert delivery.delivered_minutes.notna().all()
    delivery['refund']=delivery.order_id.map(refund).fillna(0)
    assert (delivery.refund<=delivery.gmv+0.01).all()
    delivery['net_gmv']=delivery.gmv-delivery.refund
    delivery['hour']=delivery.created_ist.dt.hour
    delivery['band']=np.where(delivery.hour<4,'Night','Day')
    delivery['date']=delivery.created_ist.dt.normalize()
    delivery['week']=((delivery.date-LAUNCH).dt.days//7+1).astype(int)
    delivery['post_launch']=(delivery.created_ist>=LAUNCH).astype(int)
    delivery['on_time']=(delivery.delivered_minutes<=delivery.promised_minutes).astype(int)
    delivery=delivery.merge(assignment[['customer_id','experiment_group']],on='customer_id',validate='many_to_one').merge(costs,on='hour',validate='many_to_one')
    delivery['revenue']=cost['gross_margin_on_goods']*(delivery.gmv-delivery.discount)+delivery.delivery_fee
    delivery['packaging']=cost['packaging_cost_per_order']
    delivery['variable_cm']=delivery.revenue-delivery.rider_cost_per_order-delivery.packaging
    delivery['refund_adjusted_variable_cm']=delivery.variable_cm-cost['gross_margin_on_goods']*delivery.refund
    post=delivery[delivery.post_launch.eq(1)].copy()
    night=post[post.band.eq('Night')]
    assert night.date.max()<END, (night.date.max(),END)
    assert night.store_id.isin(stores.loc[stores.night_enabled,'store_id']).all()
    calendar=stores[stores.night_enabled][['store_id','city']].merge(pd.DataFrame({'date':pd.date_range(LAUNCH,END-pd.Timedelta(days=1))}),how='cross')
    calendar=calendar.merge(night.groupby(['store_id','date']).size().rename('orders').reset_index(),how='left',on=['store_id','date'])
    calendar['orders']=calendar.orders.fillna(0).astype(int); calendar['store_cost']=cost['night_store_cost_per_store_per_night_inr']
    calendar['week']=((calendar.date-LAUNCH).dt.days//7+1).astype(int)
    # Equal amount per actual order in occupied store-night. For zero nights, retain separate calendar;
    # for dashboard segmentation allocate zero-night cost to other night orders in same city/week.
    # If no city/week orders exist, fail rather than silently lose costs.
    occupied=calendar[calendar.orders.gt(0)].copy(); occupied['actual_cost_per_order']=occupied.store_cost/occupied.orders
    delivery=delivery.merge(occupied[['store_id','date','actual_cost_per_order']],on=['store_id','date'],how='left',validate='many_to_one')
    delivery['store_alloc']=np.where(delivery.band.eq('Night')&delivery.post_launch.eq(1),delivery.actual_cost_per_order.fillna(0),0)
    zero=calendar[calendar.orders.eq(0)].groupby(['city','week']).store_cost.sum()
    group_n=night.groupby(['city','week']).size()
    assert zero.index.isin(group_n.index).all()
    extra=(zero/group_n).fillna(0).rename('zero_cost_per_order').reset_index()
    delivery=delivery.merge(extra,on=['city','week'],how='left')
    delivery['store_alloc']+=np.where(delivery.band.eq('Night')&delivery.post_launch.eq(1),delivery.zero_cost_per_order.fillna(0),0)
    delivery['cm']=delivery.variable_cm-delivery.store_alloc
    delivery['refund_adjusted_cm']=delivery.refund_adjusted_variable_cm-delivery.store_alloc
    assert np.isclose(delivery.store_alloc.sum(),calendar.store_cost.sum())
    assert delivery.order_id.is_unique
    assert len(delivery)+len(r)+d.status.eq('CANCELLED').sum()==len(d)
    log('Final delivered rows',len(delivery),0,len(delivery),'Unique non-test delivered order IDs; one row per order')
    log('Empty enabled store-nights',len(calendar),(calendar.orders==0).sum(),len(calendar),'Charge all enabled stores for all 56 launch nights')
    save(pd.DataFrame(audit),'quality_audit'); save(calendar,'store_nights')
    save(raw.city.value_counts().rename_axis('raw_city').reset_index(name='rows'),'city_aliases')
    cleaned=delivery[['order_id','customer_id','store_id','city','created_ist','date','week','hour','band','post_launch','experiment_group','gmv','discount','delivery_fee','refund','net_gmv','on_time','revenue','rider_cost_per_order','packaging','variable_cm','store_alloc','cm','refund_adjusted_cm']]
    cleaned.to_parquet(OUT/'orders_clean.parquet',index=False)
    post=cleaned[cleaned.post_launch.eq(1)]
    meta=pd.DataFrame([{'raw_rows':n,'duplicate_rows':n-len(raw.drop_duplicates('order_id')),'utc_rows':int(utc.sum()),'store_nights':len(calendar),'empty_store_nights':int(calendar.orders.eq(0).sum())}])
    save(meta,'metadata')
    with sqlite3.connect(OUT/'analysis.sqlite') as con:
        cleaned.to_sql('orders',con,index=False,if_exists='replace')
        assignment.to_sql('assignment',con,index=False,if_exists='replace')
        calendar.to_sql('store_nights',con,index=False,if_exists='replace')
        meta.to_sql('metadata',con,index=False,if_exists='replace')
        queries=(ROOT/'sql/business_questions.sql').read_text().split('-- QUESTION ')[1:]
        answers=[]
        for q in queries:
            title,sql=q.split('\n',1); result=pd.read_sql_query(sql,con)
            answers.append({'question':title,'answer':result.to_dict('records'),'query':sql.strip()})
        (OUT/'answers.json').write_text(json.dumps(answers,indent=2))
    unit=post.groupby(['city','band']).agg(orders=('order_id','size'),gmv=('gmv','sum'),refund=('refund','sum'),discount=('discount','sum'),fees=('delivery_fee','sum'),revenue=('revenue','sum'),rider=('rider_cost_per_order','sum'),packaging=('packaging','sum'),store=('store_alloc','sum'),cm=('cm','sum'),refund_adjusted_cm=('refund_adjusted_cm','sum')).reset_index()
    unit['cm_per_order']=unit.cm/unit.orders; unit['refund_adjusted_cm_per_order']=unit.refund_adjusted_cm/unit.orders
    save(unit,'unit_economics')
    hourly=post.groupby(['city','hour']).agg(orders=('order_id','size'),revenue=('revenue','sum'),rider=('rider_cost_per_order','sum'),packaging=('packaging','sum'),store=('store_alloc','sum'),cm=('cm','sum')).reset_index()
    hourly['cm_per_order']=hourly.cm/hourly.orders; save(hourly,'hourly_economics')
    experiment(cleaned,customers,assignment)
    bonus(cleaned,assignment)
    print(meta.to_string(index=False)); print(unit.to_string(index=False)); print(pd.DataFrame(audit).to_string(index=False))
def experiment(cleaned,customers,assignment):
    pre=cleaned[cleaned.post_launch.eq(0)]; post=cleaned[cleaned.post_launch.eq(1)]; n=post[post.band.eq('Night')]
    users=assignment.merge(customers,on='customer_id',validate='one_to_one')
    counts=users.experiment_group.value_counts()
    balance=[{'check':'50:50 sample ratio (chi-square)','statistic':stats.chisquare(counts).statistic,'p_value':stats.chisquare(counts).pvalue}]
    contingency=pd.crosstab(users.city,users.experiment_group)
    balance.append({'check':'City x group (chi-square)','statistic':stats.chi2_contingency(contingency).statistic,'p_value':stats.chi2_contingency(contingency).pvalue})
    save(contingency.reset_index(),'assignment_city')
    base=pre.groupby('customer_id').size().rename('pre_orders')
    u=users.merge(base,on='customer_id',how='left').fillna({'pre_orders':0})
    a=u[u.experiment_group.eq('free_delivery')].pre_orders; b=u[u.experiment_group.eq('control')].pre_orders
    tt=stats.ttest_ind(a,b,equal_var=False)
    balance.append({'check':'Prelaunch orders/user (Welch)','statistic':tt.statistic,'p_value':tt.pvalue})
    save(pd.DataFrame(balance),'randomization')
    save(u.groupby('experiment_group').pre_orders.agg(['size','mean','std']).reset_index(),'baseline')
    def aggregate(n):
        x=n.groupby('customer_id').agg(orders=('order_id','size'),gmv=('gmv','sum'),cm=('cm','sum'),variable_cm=('variable_cm','sum'))
        z=users[['customer_id','experiment_group']].merge(x,on='customer_id',how='left').fillna(0)
        z['conversion']=(z.orders>0).astype(int); return z
    def compare(z,week):
        a=z[z.experiment_group.eq('free_delivery')]; b=z[z.experiment_group.eq('control')]
        results=[]
        for metric in ['conversion','orders','gmv','variable_cm','cm','AOV','variable_cm_per_order','cm_per_order']:
            if metric in ['AOV','variable_cm_per_order','cm_per_order']:
                col={'AOV':'gmv','variable_cm_per_order':'variable_cm','cm_per_order':'cm'}[metric]
                # Ratio of sums and user-cluster delta-method influence function.
                def ratio(g):
                    mean=g[col].sum()/g.orders.sum()
                    influence=(g[col]-mean*g.orders)/g.orders.mean()
                    return mean,influence.var(ddof=1)/len(g)
                x,vx=ratio(a); y,vy=ratio(b); method='User-cluster delta method, normal CI'
            else:
                x=a[metric].mean(); y=b[metric].mean(); vx=a[metric].var(ddof=1)/len(a); vy=b[metric].var(ddof=1)/len(b); method='User-level difference, normal CI'
            diff=x-y; se=np.sqrt(vx+vy); p=2*stats.norm.sf(abs(diff/se)) if se else 1.
            results.append(dict(week=week,metric=metric,free=x,control=y,difference=diff,ci_low=diff-1.96*se,ci_high=diff+1.96*se,p_value=p,lift_pct=100*diff/y if y else np.nan,method=method))
        return results
    z=aggregate(n); results=compare(z,'All')
    save(z.groupby('experiment_group').agg(users=('customer_id','size'),buyers=('conversion','sum'),orders=('orders','sum'),gmv=('gmv','sum'),variable_cm=('variable_cm','sum'),cm=('cm','sum')).reset_index(),'experiment_totals')
    for w in range(1,9): results+=compare(aggregate(n[n.week.eq(w)]),str(w))
    save(pd.DataFrame(results),'experiment')
    # Difference in per-user weekly frequency in first 2 versus last 2 weeks, paired within users.
    early=aggregate(n[n.week.isin([1,2])]); late=aggregate(n[n.week.isin([7,8])])
    early['orders']=(late.orders-early.orders)/2
    save(pd.DataFrame(compare_novelty(early)),'novelty')
def compare_novelty(z):
    a=z[z.experiment_group.eq('free_delivery')].orders; b=z[z.experiment_group.eq('control')].orders
    diff=a.mean()-b.mean(); se=np.sqrt(a.var()/len(a)+b.var()/len(b))
    return [{'metric':'Change in weekly treatment frequency effect (weeks 7-8 minus 1-2)','difference':diff,'ci_low':diff-1.96*se,'ci_high':diff+1.96*se,'p_value':2*stats.norm.sf(abs(diff/se))}]
def bonus(cleaned,assignment):
    post=cleaned[cleaned.post_launch.eq(1)]; n=post[post.band.eq('Night')]; day=post[post.band.eq('Day')]; pre=cleaned[cleaned.post_launch.eq(0)]
    u=assignment[['customer_id','experiment_group']].copy(); u['night_buyer']=u.customer_id.isin(n.customer_id)
    u['day_orders']=u.customer_id.map(day.groupby('customer_id').size()).fillna(0)
    u['pre_day_orders']=u.customer_id.map(pre[pre.band.eq('Day')].groupby('customer_id').size()).fillna(0)
    save(u.groupby('night_buyer').agg(users=('customer_id','size'),day_per_user=('day_orders','mean'),pre_day_per_user=('pre_day_orders','mean')).reset_index(),'daytime_behavior')
    save(u.groupby('experiment_group').day_orders.agg(['size','mean','std']).reset_index(),'daytime_itt')
    weekly=n.groupby('week').size().reindex(range(1,9),fill_value=0)
    # Last-four-week mean baseline, checked on weeks 5-8 with rolling origin. Empirical errors, not guaranteed interval.
    errors=[weekly.loc[w]-weekly.loc[:w-1].tail(4).mean() for w in range(5,9)]
    pred=weekly.tail(4).mean(); rmse=np.sqrt(np.mean(np.square(errors)))
    save(pd.DataFrame({'week':range(9,13),'forecast':pred,'rough_low':max(0,pred-1.96*rmse),'rough_high':pred+1.96*rmse,'backtest_rmse':rmse}), 'forecast')
    save(weekly.rename('orders').reset_index(),'weekly_night')
if __name__=='__main__': run()
