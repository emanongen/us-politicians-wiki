import json
p='us-states.json'
obj=json.load(open(p,encoding='utf-8'))
print(type(obj).__name__)
if isinstance(obj,dict):
    print('keys',list(obj.keys())[:10])
    feats=obj.get('features',[])
    print('features',len(feats))
    if feats:
        f=feats[0]
        print('feature keys',list(f.keys()))
        print('props keys',list(f.get('properties',{}).keys()))
        print('sample name',f.get('properties',{}).get('name'))
        print('sample id',f.get('id'))
