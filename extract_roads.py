import osmium, math, json, sys
from collections import defaultdict

def dist(a,b):
    x,y=map(math.radians,a)
    u,v=map(math.radians,b)
    h=math.sin((u-x)/2)**2+math.cos(x)*math.cos(u)*math.sin((v-y)/2)**2
    return 12742*math.asin(min(1,math.sqrt(h)))

def allowed(t):
    for k in ('access','vehicle','motor_vehicle','motorcycle'):
        if t.get(k,'yes') not in ('yes','designated','permissive'):
            return False
    if any('conditional' in k or k in ('seasonal','winter_service','opening_hours') for k in t):
        return False
    if t.get('oneway','no') not in ('no','0','false'):
        return False
    if t.get('junction') in ('roundabout','circular') or t.get('motorroad')=='yes':
        return False
    if t.get('surface','unknown') not in ('unknown','paved','asphalt','concrete','concrete:plates'):
        return False
    if t.get('construction') or t.get('proposed'):
        return False
    return True

class Reader(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.groups=defaultdict(list)

    def way(self,w):
        t=dict(w.tags)
        if not allowed(t) or t.get('highway') not in ('primary','secondary','tertiary','unclassified'):
            return
        if len(w.nodes)<2 or any(not n.location.valid() for n in w.nodes):
            return
        name=t.get('name') or t.get('ref') or '名称未登録'
        key=(name,t.get('ref',''),t['highway'])
        self.groups[key].append((w.id,[(n.ref,(n.lat,n.lon)) for n in w.nodes]))

def chains(edges):
    adj=defaultdict(list)
    for i,(_,p) in enumerate(edges):
        adj[p[0][0]].append(i)
        adj[p[-1][0]].append(i)
    used=set()
    for i in sorted(range(len(edges)),key=lambda i: all(len(adj[edges[i][1][j][0]])==2 for j in (0,-1))):
        if i in used:
            continue
        wid,p=edges[i]
        p=list(p)
        ids=[wid]
        used.add(i)
        for side in (0,-1):
            while len(adj[p[side][0]])==2:
                nxt=[j for j in adj[p[side][0]] if j not in used]
                if not nxt:
                    break
                j=nxt[0]
                used.add(j)
                wid,q=edges[j]
                q=list(q)
                ids.append(wid)
                if side==0:
                    if q[-1][0]!=p[0][0]:
                        q.reverse()
                    p=q[:-1]+p
                else:
                    if q[0][0]!=p[-1][0]:
                        q.reverse()
                    p+=q[1:]
        yield ids,[xy for _,xy in p]

def main():
    path,region,quota=sys.argv[1:]
    r=Reader()
    r.apply_file(path,locations=True,idx='flex_mem')
    out=[]
    for (name,ref,kind),edges in r.groups.items():
        for ids,p in chains(edges):
            cumulative=[0.0]
            for a,b in zip(p,p[1:]):
                cumulative.append(cumulative[-1]+dist(a,b))
            length=cumulative[-1]
            direct=dist(p[0],p[-1])
            if not 3<=length<=100 or direct<0.5:
                continue
            idx=[min(range(len(p)),key=lambda i:abs(cumulative[i]-length*f)) for f in (0,.25,.5,.75,1)]
            ratio=length/direct
            out.append(dict(
                id=f'{region}-{min(ids)}',
                name=name,
                region=region,
                ref=ref,
                highway=kind,
                km=round(length,2),
                sinuosity=round(ratio,3),
                waypoints=[p[i] for i in idx],
                geometry=p,
                osm_way_ids=ids,
                bidirectional_candidate=True,
                review_status='pending',
                eligible=False,
                score=min(ratio,2.5)*10+min(length,30)/3,
                restriction_source=None,
                checked_at=None
            ))
    out.sort(key=lambda x:(-x['score'],x['id']))
    out=out[:int(quota)*3]
    with open(f'candidates-{region}.json','w') as f:
        json.dump(out,f,ensure_ascii=False,separators=(',',':'))
    print(region,len(out),'unverified candidates; zero approved')

if __name__=='__main__':
    main()
