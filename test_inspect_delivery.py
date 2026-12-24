import copy,unittest,tempfile
from pathlib import Path
from inspect_delivery import inspect,load,root
from test_rc8_canonical import CASES,mutate
X=load(root/'evidence/p6-native-minimized.json');H=load(root/'evidence/p6-hosted-readback-redacted.json')
class Tests(unittest.TestCase):
 def test_exact(self):
  r=inspect(X,H);self.assertEqual(r['witness_fields_compared'],150);self.assertEqual(r['expected_model_label_checks'],10);self.assertEqual(r['non_null_receipt_fields'],20);self.assertEqual([r['input_tokens'],r['output_tokens']],[1012,96]);self.assertEqual([[x['direct_local_mapping_match'] for x in y['local_direct_mapping']] for y in r['runs']],[[False,False],[True,True]])
 def test_all_160_fields_mutations(self):
  n=0
  for i,row in enumerate(H['rows']):
   for k,v in row.items():
    n+=1
    with self.subTest(i=i,k=k):
     h=copy.deepcopy(H);h['rows'][i][k]=v+1 if type(v) is int else 'mutated'
     with self.assertRaises((KeyError,ValueError)):inspect(X,h)
  self.assertEqual(n,160)
 def test_deep_json_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'deep.json';p.write_text('['*10000+'0'+']'*10000)
   with self.assertRaisesRegex(ValueError,'nesting'):load(p)
 def test_malformed_witness_cases_unknown(self):
  for i in (0,1):
   for case in CASES:
    with self.subTest(i=i,case=case):
     x=copy.deepcopy(X);mutate(x['runs'][i]['witness'],case)
     with self.assertRaisesRegex(ValueError,'witness verdict'):inspect(x,H)
 def test_duplicate_rows_rejected(self):
  h=copy.deepcopy(H);h['rows'][0]=h['rows'][1]
  with self.assertRaises(ValueError):inspect(X,h)
if __name__=='__main__':unittest.main()
