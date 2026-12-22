"""Check exact Python/tool/CDN versions against OSV; fail if lookup is unavailable."""
import datetime
import json
from pathlib import Path
import re
import subprocess
import tomllib

# Reviewed advisories: (package, advisory id) -> (expiry date, reason). Expired entries fail again.
ALLOWED = {
    ('pillow','GHSA-rr9w-vmjp-9cg9'): (datetime.date(2027,1,5),
        'ImageMath is never used; Pillow only resizes/re-encodes images. No patched release yet. Remove once fixed.'),
}
today = datetime.date.today()

lock = tomllib.loads(Path('uv.lock').read_text())
queries = [{'package':{'name':p['name'],'ecosystem':'PyPI'},'version':p['version']}
           for p in lock['package'] if 'registry' in p.get('source',{})]
queries.append({'package':{'name':'uv','ecosystem':'PyPI'},
                'version':json.loads(Path('tools/uv-bootstrap.json').read_text())['version']})
source = Path('assets/js/analytics.js').read_text()
for package,pattern in [('@amplitude/analytics-browser',r'analytics-browser@([\d.]+)'),
                        ('@amplitude/plugin-session-replay-browser',r'plugin-session-replay-browser-([\d.]+)-'),
                        ('@statsig/js-client',r'@statsig/js-client@([\d.]+)')]:
    version = re.search(pattern,source).group(1)
    queries.append({'package':{'name':package,'ecosystem':'npm'},'version':version})
response = subprocess.check_output(['curl','--fail','--silent','--show-error','--max-time','60',
    '-H','Content-Type: application/json','--data-binary','@-','https://api.osv.dev/v1/querybatch'],
    input=json.dumps({'queries':queries}).encode())
results = json.loads(response)['results']
if len(results) != len(queries): raise SystemExit('Incomplete advisory lookup')
failed=False
for query,result in zip(queries,results):
    name,ids = query['package']['name'],[v['id'] for v in result.get('vulns',[])]
    blocking = []
    for vid in ids:
        allowed = ALLOWED.get((name,vid))
        if allowed and today <= allowed[0]:
            print('IGNORED advisory:',name,query['version'],vid,'until',allowed[0],'-',allowed[1])
        else: blocking.append(vid)
    if blocking:
        print(name,query['version'],blocking);failed=True
    elif not ids: print('PASS advisory lookup:',name,query['version'])
if failed: raise SystemExit('Review published dependency advisories before release')
