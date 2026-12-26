"""Offline true-route/evidence checks, no hosted access."""
import hashlib, json, re, subprocess, tempfile, unittest, sys
from html.parser import HTMLParser
from pathlib import Path
R=Path(__file__).resolve().parent
ROUTES=['/','/replay/','/recovery/','/evidence/','/verify/']
class Scan(HTMLParser):
    def __init__(self,s):
        super().__init__();self.links=[]; self.ids=[];self.canonical=[];self.h1=0;self.current=0;self.feed(s)
    def handle_starttag(self,t,attrs):
        a=dict(attrs)
        if t=='a':self.links.append(a.get('href',''));self.current+=a.get('aria-current')=='page'
        if 'id' in a:self.ids.append(a['id'])
        if t=='link' and a.get('rel')=='canonical':self.canonical.append(a['href'])
        if t=='h1':self.h1+=1
class Site(unittest.TestCase):
    def test_route_assets_and_proof(self):
        with tempfile.TemporaryDirectory() as t:
            output=Path(t)/'pages'
            subprocess.run([sys.executable,'-B',str(R/'build_site.py'),str(R),str(output)],check=True)
            old=(R/'judge-replay.html').read_text()
            scripts=re.findall(r'<script[^>]*>.*?</script>',old,re.S)
            seen={}
            for route in ROUTES:
                p=output/route.strip('/')/'index.html';s=p.read_text();seen[route]=s; scan=Scan(s)
                self.assertEqual(scan.canonical,['https://trace-assurance.dolepee.com'+route]);self.assertEqual(scan.h1,1)
                self.assertEqual(len(scan.ids),len(set(scan.ids)));self.assertIn('main-content',scan.ids)
                self.assertEqual(scan.current,int(route!='/'))
                for path in ROUTES:self.assertIn(path,scan.links)
                for href in scan.links:
                    if href.startswith('/'):
                        tgt=output/href.lstrip('/'); self.assertTrue((tgt/'index.html').is_file() if href.endswith('/') else tgt.is_file(),href)
                    if href.startswith('#'):self.assertIn(href[1:],scan.ids)
                self.assertEqual(re.findall(r'<script[^>]*>.*?</script>',s,re.S),scripts if route=='/replay/' else [])
            self.assertEqual(seen['/recovery/'].count('data-p9-attempt='),6)
            self.assertEqual(seen['/evidence/'].count('data-p8-attempt='),11)
            self.assertEqual(seen['/recovery/'].count('<details>'),8)
            self.assertEqual(seen['/evidence/'].count('<details>'),13)
            self.assertEqual(sum(s.count('data-p9-attempt=') for s in seen.values()),6)
            self.assertEqual(sum(s.count('data-p8-attempt=') for s in seen.values()),11)
            for a in ('p8-local-gate-evidence-R2.json','p9-local-recovery-evidence.json'):
                self.assertEqual((R/'evidence'/a).read_bytes(),(output/'evidence'/a).read_bytes())
            self.assertEqual((R/'_headers').read_bytes(),(output/'_headers').read_bytes())
            for a in ('favicon.svg','og-trace-assurance.png'):self.assertEqual((R/a).read_bytes(),(output/a).read_bytes())
if __name__=='__main__':unittest.main()
