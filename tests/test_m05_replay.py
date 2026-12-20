import unittest
from tools.m05_replay import canonical, replay
from tools.m04_contract import build_conservative_plan
from test_m05_assessments import fixture
import hashlib
import hmac

class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.req=fixture()
        self.plan=build_conservative_plan(self.req)
        self.key=b'x'*32
        self.payload={'request_digest':hashlib.sha256(canonical(self.req)).hexdigest(),
                      'expires_at':'2026-12-20T14:00:00Z',
                      'identity':{'asset':self.req['asset'],'market':'SPOT','canonical_id':'synthetic','venue':'a','tradable':True}}
    def run_replay(self, key=None):
        envelope={'key_id':'fixture','payload':self.payload,
                  'mac':hmac.new(self.key,canonical(self.payload),hashlib.sha256).hexdigest()}
        return replay(self.req,self.plan,envelope,trusted_keys={'fixture':key or self.key},
                      evaluation_as_of=self.req['as_of'],reference_venue='a')
    def test_wrong_key(self):
        with self.assertRaisesRegex(ValueError,'UNAUTHENTICATED_SNAPSHOT'):
            self.run_replay(b'y'*32)
    def test_request_binding(self):
        self.payload['request_digest']='wrong'
        with self.assertRaisesRegex(ValueError,'SNAPSHOT_REQUEST_MISMATCH'):
            self.run_replay()
    def test_expiry(self):
        self.payload['expires_at']=self.req['as_of']
        with self.assertRaisesRegex(ValueError,'SNAPSHOT_EXPIRED'):
            self.run_replay()
    def test_identity_mismatch(self):
        self.payload['identity']['asset']='OTHER'
        with self.assertRaisesRegex(ValueError,'IDENTITY_BINDING_MISMATCH'):
            self.run_replay()
    def test_disabled_instrument(self):
        self.payload['identity']['tradable']=False
        with self.assertRaisesRegex(ValueError,'IDENTITY_BINDING_MISMATCH'):
            self.run_replay()
    def test_market_mismatch(self):
        self.payload['market_data']={'pair':'OTHER'}
        with self.assertRaisesRegex(ValueError,'MARKET_BINDING_MISMATCH'):
            self.run_replay()
