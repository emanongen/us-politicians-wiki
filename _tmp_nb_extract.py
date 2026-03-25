import json
p = 'Step 1 Data Exploration.ipynb'
with open(p, encoding='utf-8') as f:
    nb = json.load(f)
keys = [
    'century_choropleth_altair',
    'population_vs_notables_altair',
    'Log scales reduce right-skew',
    'states represented',
    'births_per_million',
    'notables_per_million',
    'choropleth = alt.Chart'
]
for i, c in enumerate(nb['cells']):
    src = ''.join(c.get('source', []))
    hits = [k for k in keys if k in src]
    if hits:
        print('CELL_INDEX=' + str(i) + ' id=' + str(c.get('id', '')) + ' hits=' + str(hits))
        print('-' * 70)
        lines = src.splitlines()
        for ln in lines[:260]:
            print(ln)
        print('=' * 90)
