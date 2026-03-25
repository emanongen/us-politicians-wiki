import json
p='Step 1 Data Exploration.ipynb'
nb=json.load(open(p,encoding='utf-8'))
ids={'c7a662cf','e694cf90','97240d17'}
for c in nb['cells']:
    if c.get('id') in ids:
        print('ID',c['id'])
        print('TYPE',c['cell_type'])
        print(''.join(c.get('source',[])))
        print('\n'+'#'*120+'\n')
