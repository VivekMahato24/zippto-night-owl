"""Run: streamlit run app.py. All filters use cleaned delivered orders."""
from pathlib import Path
import duckdb
import pandas as pd
import streamlit as st
ROOT=Path(__file__).resolve().parent; OUT=ROOT/'outputs'
st.set_page_config(page_title='Zippto | Night Owl',page_icon='🌙',layout='wide')
@st.cache_data
def load():
    return duckdb.read_parquet(
        str(OUT / 'orders_clean.parquet')
    ).df()
d=load()
st.title('Zippto | Night Owl')
st.caption('Launch analysis · 28 Sep 2026 · IST · delivered orders only')
period=st.sidebar.radio('Period',['Since launch','All 16 weeks'])
d=d[d.post_launch.eq(1)] if period=='Since launch' else d
cities=st.sidebar.multiselect('City',sorted(d.city.unique()),default=sorted(d.city.unique()))
bands=st.sidebar.multiselect('Hour band',['Night','Day'],default=['Night','Day'])
weeks=st.sidebar.multiselect('Launch-relative week',sorted(d.week.unique()),default=sorted(d.week.unique()))
groups=st.sidebar.multiselect('Experiment group',sorted(d.experiment_group.unique()),default=sorted(d.experiment_group.unique()))
f=d[d.city.isin(cities)&d.band.isin(bands)&d.week.isin(weeks)&d.experiment_group.isin(groups)]
if f.empty:
    st.warning('No delivered orders match the filters.'); st.stop()
repeat=f.groupby('customer_id').size().ge(2).mean()*100
n=f[f.band.eq('Night')]; nr=n.groupby('customer_id').size().ge(2).mean()*100 if len(n) else None
c=st.columns(3)
c[0].metric('Delivered orders',f'{len(f):,}'); c[1].metric('GMV',f'₹{f.gmv.sum():,.0f}'); c[2].metric('AOV',f'₹{f.gmv.mean():,.2f}')
c=st.columns(3)
c[0].metric('Contribution / order',f'₹{f.cm.mean():,.2f}'); c[1].metric('Repeat rate (filtered cohort)',f'{repeat:.2f}%'); c[2].metric('On-time',f'{f.on_time.mean()*100:.2f}%')
st.caption(f'Net GMV ₹{f.net_gmv.sum():,.0f} · night repeat: {nr:.2f}%' if nr is not None else 'No night orders in the filtered slice.')
st.caption('Store cost includes empty nights; empty-night cost is allocated across other night orders in the same city/week. Experiment-group slices are accounting allocations, not avoidable fixed costs.')
tab,ops,exp,audit=st.tabs(['Economics','City & store drill-down','Experiment','Data quality'])
with tab:
    col1,col2=st.columns(2)
    with col1:
        st.subheader('Weekly order volume'); st.line_chart(f.groupby(['week','band']).size().unstack(fill_value=0))
    with col2:
        st.subheader('Contribution per order by hour'); st.bar_chart(f.groupby(['hour']).cm.mean())
    st.subheader('Revenue → costs → contribution')
    bridge=pd.DataFrame({'INR':[f.revenue.sum(),-f.rider_cost_per_order.sum(),-f.packaging.sum(),-f.store_alloc.sum(),f.cm.sum()]},index=['Net revenue','Rider','Packaging','Night store','Contribution'])
    st.bar_chart(bridge)
    st.dataframe(f.groupby(['city','band']).agg(orders=('order_id','size'),gmv=('gmv','sum'),aov=('gmv','mean'),cm_per_order=('cm','mean'),on_time=('on_time','mean')).round(2),width="stretch")
with ops:
    city=st.selectbox('Drill into city',sorted(f.city.unique())); cityf=f[f.city.eq(city)]
    store=st.selectbox('Store', ['All stores']+sorted(cityf.store_id.unique()))
    detail=cityf if store=='All stores' else cityf[cityf.store_id.eq(store)]
    st.subheader('Hourly metrics')
    st.dataframe(detail.groupby('hour').agg(orders=('order_id','size'),gmv=('gmv','sum'),aov=('gmv','mean'),cm_per_order=('cm','mean'),on_time_pct=('on_time',lambda x:100*x.mean())).round(2))
    st.line_chart(detail.groupby('hour').size())
    st.download_button('Download store/hour summary',detail.groupby('hour').agg(orders=('order_id','size'),gmv=('gmv','sum'),margin=('cm','sum')).to_csv(),file_name='zippto-drill.csv')
    cal=pd.read_csv(OUT/'store_nights.csv'); cal=cal[cal.city.eq(city)&cal.week.isin(weeks)]
    if store!='All stores': cal=cal[cal.store_id.eq(store)]
    st.write('Actual scheduled night store costs (independent of experiment group):')
    st.dataframe(cal)
with exp:
    st.caption('Experiment readout uses all assigned users including zero orders; independent of sidebar filters.')
    e=pd.read_csv(OUT/'experiment.csv',dtype={'week':str}); st.dataframe(e[e.week.eq('All')].round(5),width="stretch")
    st.subheader('Weekly frequency per assigned user')
    w=e[(e.metric=='orders')&(e.week!='All')].copy(); w.week=w.week.astype(int)
    st.line_chart(w.set_index('week')[['free','control']])
    st.dataframe(pd.read_csv(OUT/'randomization.csv'))
    st.dataframe(pd.read_csv(OUT/'novelty.csv'))
with audit:
    st.dataframe(pd.read_csv(OUT/'quality_audit.csv'),width="stretch")
    st.subheader('Four-week forecast')
    st.dataframe(pd.read_csv(OUT/'forecast.csv'))
    st.subheader('Ask the data')
    question=st.selectbox('Choose an audited business question',[a['question'] for a in __import__('json').loads((OUT/'answers.json').read_text())])
    result=next(a for a in __import__('json').loads((OUT/'answers.json').read_text()) if a['question']==question)
    st.dataframe(pd.DataFrame(result['answer'])); st.code(result['query'],language='sql')
    st.caption('Curated question lookup, not a generative AI chatbot.')
