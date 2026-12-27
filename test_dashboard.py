"""Smoke-test the Streamlit dashboard locally without opening a browser."""
from pathlib import Path
from streamlit.testing.v1 import AppTest
app=AppTest.from_file(str(Path(__file__).resolve().parent/'app.py'),default_timeout=60).run()
assert not app.exception
assert app.metric[0].value=='173,726'
app.multiselect[0].set_value(['Hyderabad'])
app.multiselect[1].set_value(['Night'])
app.run()
assert not app.exception and app.metric[0].value=='5,061'
assert app.metric[3].value=='₹-52.14'
app.multiselect[2].set_value([1])
app.multiselect[3].set_value(['free_delivery'])
app.run()
assert not app.exception
print('PASS: dashboard initial results, city and hour-band filter, week and experiment-group filter.')
