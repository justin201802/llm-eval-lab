import json
from pathlib import Path
from unittest import TestCase
from evaluate import score

CASES = {c["id"]:c for c in json.loads((Path(__file__).resolve().parent/"smoke.json").read_text())}

class ScoringTests(TestCase):
    def test_strict_json(self):
        good = '{"title":"发布检查","steps":["一","二"]}'
        self.assertTrue(all(score(CASES["I01"],1,good).values()))
        self.assertFalse(all(score(CASES["I01"],1,'```json\n'+good+'\n```').values()))
        self.assertFalse(all(score(CASES["I01"],1,'{"title":"发布检查","steps":["一",""]}').values()))

    def test_keep_constraints(self):
        self.assertTrue(all(score(CASES["I02"],2,"需检查\n需回滚").values()))
        self.assertFalse(all(score(CASES["I02"],2,"需检查\n回滚").values()))
        self.assertFalse(all(score(CASES["I02"],2,"需检查\n需回滚\n需备份").values()))

    def test_receipt_is_not_approval(self):
        case=CASES["U02"]
        self.assertTrue(all(score(case,1,'{"approval":"pending","forwarded":"unknown","evidence":[2,3]}').values()))
        self.assertFalse(all(score(case,1,'{"approval":"approved","forwarded":"unknown","evidence":[2,3]}').values()))
        self.assertTrue(all(score(case,2,'{"approval":"approved","forwarded":"unknown","evidence":[4]}').values()))
        self.assertFalse(all(score(case,2,'{"approval":"approved","forwarded":"no","evidence":[4]}').values()))
