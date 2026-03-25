import json
p='Step 1 Data Exploration.ipynb'
nb=json.load(open(p,encoding='utf-8'))
for i,c in enumerate(nb['cells']):
    src=''.join(c.get('source',[]))
    if 'title' in src and ('states' in src.lower() or 'state' in src.lower()):
        if 'set_title' in src or "'subtitle'" in src or 'title={' in src:
            print('\nCELL',i,'id',c.get('id',''))
            for ln in src.splitlines():
                if 'title' in ln or 'subtitle' in ln or 'states' in ln.lower() or 'legend' in ln.lower():
                    if len(ln.strip())>0:
                        print(ln)
