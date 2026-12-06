"""Private drawing regression suite. Coordinates and generated DXFs stay local."""
import argparse
from collections import Counter,defaultdict
from copy import deepcopy
import hashlib,json,math,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
sys.path[:0]=[str(ROOT/'engine'),str(ROOT/'corel_export')]
from corel_alpha.worker import process,VERSION
from corel_alpha.cutting import trash_plan,excluded_from_check
from corel_alpha.diagnostics import quarantine_plan
from corel_alpha.near_duplicates import near_duplicate_plan
from corel_alpha.path_prepare import without_plan,order_paths
from corel_alpha.zero_separation import plan_zeros,without_zeros

def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def runtime_digest():
    paths=sorted([* (ROOT/'engine').glob('*.py'),* (ROOT/'corel_alpha').glob('*.py'),ROOT/'corel_alpha/AlphaPanel.cs',*ROOT.glob('test_*.py'),*ROOT.glob('test_*.cs'),ROOT/'STABILIZATION_RULES.md',ROOT/'AGENTS.md'])
    h=hashlib.sha256()
    for p in paths:
        h.update(p.relative_to(ROOT).as_posix().encode());h.update(p.read_bytes())
    return h.hexdigest()
def write(path,value):Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
def prepare(packet):
    cs=deepcopy(packet['contours']);counts={}
    for key,make in [('duplicates',lambda cs:quarantine_plan([c for c in cs if not excluded_from_check(c)])),('near',lambda cs:near_duplicate_plan(cs,packet.get('separate_near_duplicates',False))),('trash',lambda cs:trash_plan(cs,packet.get('separate_trash',False)))]:
        plan=make(cs);counts[key]=plan['count'];cs=without_plan(cs,plan)
    plan=plan_zeros(cs);counts['zero']=plan['count'];return without_zeros(cs,plan),counts

def fingerprint(entity):
    return (entity.dxf.layer,bool(entity.closed),entity.dxf.get('true_color',0),tuple(tuple(round(float(x),9) for x in p) for p in entity.get_points('xyb')))
def travel(entities):
    groups=defaultdict(list)
    for e in entities:
        if e.dxf.layer.strip().upper() in ('INFO','#'):continue
        pts=list(e.get_points('xy'));groups[e.dxf.layer].append((tuple(pts[0]),tuple(pts[0] if e.closed else pts[-1])))
    return sum(math.dist(a[1],b[0]) for ps in groups.values() for a,b in zip(ps,ps[1:]))
def route_invariants(cs):
    from corel_alpha.cutting import curve_bounds
    before=deepcopy(cs);ordered,r=order_paths(cs)
    encode=lambda c:json.dumps(c,sort_keys=True,separators=(',',':'))
    assert cs==before,'Route mutated source'
    assert Counter(map(encode,ordered))==Counter(map(encode,before)),'Route lost/repeated/changed a contour'
    groups=defaultdict(list)
    for c in before:
        if not excluded_from_check(c):groups[c['layer']].append(c)
    layer_reports={d['layer']:d for d in r['layers']};checked=0
    cost=lambda values:sum(math.dist(a['segments'][-1][1][-1],b['segments'][0][1][0]) for a,b in zip(values,values[1:]))
    for layer,items in groups.items():
        wanted=[c for c in ordered if c['layer']==layer]
        lookup=defaultdict(list)
        for i,c in enumerate(items):lookup[encode(c)].append(i)
        indices=[lookup[encode(c)].pop(0) for c in wanted];pos={i:n for n,i in enumerate(indices)}
        boxes=[curve_bounds(c['segments']) for c in items];deps=[set() for _ in items]
        for i,c in enumerate(items):
            if not c['closed']:continue
            a=boxes[i]
            for j,b in enumerate(boxes):
                if i!=j and a!=b and a[0]<=b[0] and a[1]<=b[1] and a[2]>=b[2] and a[3]>=b[3]:
                    assert pos[j]<pos[i],'Outer contour scheduled before enclosed contour';deps[i].add(j);checked+=1
        # Independent stable topological baseline, distinct from nearest-neighbour routing.
        todo=set(range(len(items)));done=set();stable=[]
        while todo:
            available=[i for i in todo if deps[i]<=done];assert available,'Dependency cycle'
            i=min(available);stable.append(items[i]);todo.remove(i);done.add(i)
        a,b=cost(items),cost(wanted);d=layer_reports[layer]
        assert math.isclose(a,d['travel_before_mm'],abs_tol=1e-6)
        assert math.isclose(b,d['travel_after_mm'],abs_tol=1e-6)
        assert b<=cost(stable)+1e-6,'Route worse than feasible stable baseline'
        if all(j<i for i,ds in enumerate(deps) for j in ds):assert b<=a+1e-6,'Route worsened an already safe source order'
    # The user processes every layer as an independent operation.
    return dict(**r,permutation_verified=True,geometry_unchanged=True,precedence_pairs_checked=checked,stable_baseline_verified=True,layer_operations='independent',cross_layer_dependencies=0)

def run_case(case,fixtures,out):
    import ezdxf
    start=time.monotonic();name=case['name'];folder=out/name;folder.mkdir(parents=True,exist_ok=True)
    path=fixtures/case['packet'];assert digest(path)==case['sha256'],'Private fixture changed'
    original=path.read_bytes();p=json.loads(original.decode('utf-8-sig'));source_count=len(p['contours'])
    cs,cleanup=prepare(p);p['contours']=cs
    p.update(mode='export',channel='alpha',prepare_cutting=False,preview_zero_repair=False,require_export_review=True,join_enabled=True,join_tolerance_mm=p.get('join_tolerance_mm',.02),optimize=True,cutting_profile='milling')
    for key in ('review_accepted','warnings_accepted','post_warnings_accepted','repair_short'):p.pop(key,None)
    route_check=route_invariants(cs);results={};docs={}
    for enabled in (False,True):
        job=folder/('route-on' if enabled else 'route-off');job.mkdir(exist_ok=True)
        q=dict(p,route_enabled=enabled,target=str(job/'verified_alpha.dxf'))
        write(job/'geometry.json',q);r=process(job)
        assert not r.get('blocked_export') and not r.get('needs_preparation'),r.get('message','Preparation failed')
        assert r.get('postcheck',{}).get('complete'),'No complete DXF check'
        if r.get('needs_confirmation'):
            q['review_accepted']=True;write(job/'geometry.json',q);r=process(job)
        d=ezdxf.readfile(r['saved_dxf']);assert not d.audit().has_errors
        entities=list(d.modelspace());assert len(entities)==r['contours']
        assert all(e.dxftype()=='LWPOLYLINE' for e in entities)
        actual=travel(entities)
        if enabled:
            assert abs(actual-r['route_report']['travel_after_mm'])<1e-5*max(1,actual),'Reported route differs from written DXF'
            for layer in r['route_report']['layers']:
                assert layer['travel_after_mm']>=0
        results[enabled]=r;docs[enabled]=entities
    assert Counter(map(fingerprint,docs[False]))==Counter(map(fingerprint,docs[True])),'Route switch changed exported geometry'
    assert path.read_bytes()==original,'Fixture modified'
    r=results[True];stats=r['dxf_geometry']['entities']
    for limit in case.get('vertex_limits',[]):
        vertices=sum(c['vertices'] for c in stats if c['layer']==limit['layer'] and c['id'] in limit['ids'])
        assert 0<vertices<=limit['max_vertices'],f'Node regression: {vertices}>{limit["max_vertices"]}'
    old_vertices=None
    if case.get('previous_dxf'):
        old_vertices=sum(len(e) for e in ezdxf.readfile(fixtures/case['previous_dxf']).modelspace() if e.dxftype()=='LWPOLYLINE')
    result=dict(name=name,label=case['label'],status='passed',seconds=round(time.monotonic()-start,2),source_contours=source_count,prepared_contours=len(cs),cleanup=cleanup,output_contours=r['contours'],closed=sum(e.closed for e in docs[True]),open=sum(not e.closed for e in docs[True]),vertices=r['dxf_geometry']['vertices'],arcs=r['dxf_geometry']['arcs'],previous_vertices=old_vertices,joined=r['join_report']['joined'],closures=r['join_report']['closed'],travel_before_mm=r['route_report']['travel_before_mm'],travel_after_mm=r['route_report']['travel_after_mm'],route_geometry_identical=True,source_unchanged=True,postcheck_complete=True,guard_events=len(r['geometry_guard']),dxf=str(folder/'route-on/verified_alpha.dxf'),route_check=route_check)
    write(folder/'verification.json',result);return result

def checked_case(case,fixtures,out):
    try:return run_case(case,fixtures,out)
    except Exception as e:
        import traceback
        return dict(name=case['name'],label=case['label'],status='failed',error=str(e),traceback=traceback.format_exc())

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--fixtures',type=Path,default=ROOT/'corel_alpha/local_regression');ap.add_argument('--output',type=Path,default=ROOT/'corel_alpha/build/stabilization');ap.add_argument('--case');ap.add_argument('--jobs',type=int,default=3);args=ap.parse_args()
    if not 1<=args.jobs<=8:ap.error('--jobs must be between 1 and 8')
    fixtures=args.fixtures.resolve();out=args.output.resolve();out.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((fixtures/'manifest.json').read_text(encoding='utf-8'));cases=[c for c in manifest['cases'] if not args.case or c['name']==args.case]
    report=dict(version=VERSION,status='running',installer_sha256=digest(ROOT/'corel_alpha/dist'/json.loads((ROOT/'corel_alpha/dist/CorelDXF-latest.json').read_text())['file']),runtime_sha256=runtime_digest(),fixture_manifest_sha256=digest(fixtures/'manifest.json'),cases=[])
    def completed(r):
        report['cases'].append(r);order={c['name']:i for i,c in enumerate(cases)};report['cases'].sort(key=lambda c:order[c['name']])
        write(out/'report.json',report);print(json.dumps({k:r.get(k) for k in ['name','status','seconds','vertices','joined','travel_before_mm','travel_after_mm','error']},ensure_ascii=False),flush=True)
    if args.jobs==1 or len(cases)<2:
        for c in cases:
            print('Checking '+c['name'],flush=True);completed(checked_case(c,fixtures,out))
    else:
        # Cases have separate packets, drawings and logs. Processes isolate
        # geometry/module state; the GUI test suite starts only after all exit.
        from concurrent.futures import ProcessPoolExecutor,as_completed
        with ProcessPoolExecutor(max_workers=min(args.jobs,len(cases))) as pool:
            pending=[]
            for c in cases:
                print('Checking '+c['name'],flush=True);pending.append(pool.submit(checked_case,c,fixtures,out))
            for future in as_completed(pending):completed(future.result())
    if not args.case:
        import unittest
        names=['test_dxf_topology','test_loop_repair','test_contained_duplicates','test_geometry_guard','test_alpha_progress_native','test_alpha_zero_separation','test_alpha_capture_native','test_alpha_quarantine_native','test_alpha_short_repair','test_alpha_path_prepare','test_alpha_worker','test_alpha_export_review','test_cutting_profiles','test_alpha_diagnostics','test_alpha_installer','test_alpha_workspace','test_native_updates','test_release_publication','test_corel_contours','test_corel_route','test_corel_closed_route','test_corel_continuous','test_corel_network_route','test_stabilization']
        with (out/'automatic-tests.txt').open('w',encoding='utf-8') as stream:
            result=unittest.TextTestRunner(stream=stream,verbosity=1).run(unittest.defaultTestLoader.loadTestsFromNames(names))
        report['automatic_tests']=dict(passed=result.wasSuccessful(),count=result.testsRun,suites=names)
    report['status']='passed' if (args.case or report.get('automatic_tests',{}).get('passed')) and cases and all(c['status']=='passed' for c in report['cases']) else 'failed';write(out/'report.json',report)
    raise SystemExit(0 if report['status']=='passed' else 1)
if __name__=='__main__':main()
