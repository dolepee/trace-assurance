import copy,json,unittest
from pathlib import Path
from verify_p9 import verify
P=Path(__file__).resolve().parent.parent/"evidence/p9-local-recovery-evidence.json"
if not P.is_file():P=Path(__file__).resolve().parent/"p9-local-recovery-evidence.json"
DATA=json.loads(P.read_text())
class P9ProjectionTests(unittest.TestCase):
    def reject(self,mut):
        x=copy.deepcopy(DATA);mut(x)
        with self.assertRaises((ValueError,KeyError,TypeError)):verify(x)
    def test_recorded_projection(self):self.assertEqual(verify(DATA)["recovered"],2)
    def test_missing_case(self):self.reject(lambda x:x["cases"].pop())
    def test_candidate_digest_changed(self):self.reject(lambda x:x["cases"][0].update(candidate_body_sha256="0"*64))
    def test_false_repair_equality(self):self.reject(lambda x:x["cases"][0].update(repaired_equals_healthy_original=False))
    def test_recovery_not_transposition(self):self.reject(lambda x:x["cases"][0].update(candidate_delivered_digests=x["cases"][0]["actual_callback_digests"]))
    def test_broken_final_mapping(self):self.reject(lambda x:x["cases"][0].update(final_attempted_delivery_digests=x["cases"][0]["candidate_delivered_digests"]))
    def test_unknown_claims_dispatch(self):self.reject(lambda x:x["cases"][4].update(actual_provider_dispatches=2))
    def test_wrong_observer_snapshot(self):self.reject(lambda x:x["cases"][4].update(gate_snapshot_used=x["cases"][4]["gate_snapshot_original"]))
    def test_fabricated_unknown_answer(self):self.reject(lambda x:x["cases"][5].update(semantic_correct=True))
    def test_duplicate_trace(self):self.reject(lambda x:[s.update(trace_id=x["cases"][0]["actual_minimized_sdk_spans"][0]["trace_id"]) for s in x["cases"][1]["actual_minimized_sdk_spans"]])
    def test_missing_sdk_span(self):self.reject(lambda x:x["cases"][0]["actual_minimized_sdk_spans"].pop())
    def test_wrong_healthy_hash(self):self.reject(lambda x:x["cases"][1].update(healthy_original_body_sha256="0"*64))
if __name__=="__main__":unittest.main()
