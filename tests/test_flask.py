import io
import re
import unittest
from unittest.mock import patch
try:
    from app import create_app
except ModuleNotFoundError as e:
    if e.name != 'flask': raise
    raise unittest.SkipTest('Flask is not installed in this runtime')
from legalai.classifier import Assessment
from legalai.guidance import Guidance

class FlaskTests(unittest.TestCase):
    def setUp(self):
        self.app=create_app({'TESTING':True,'GROQ_API_KEY':'test-key'}); self.client=self.app.test_client()
        html=self.client.get('/').get_data(as_text=True)
        self.headers={'X-CSRF-Token':re.search(r'name="csrf-token" content="([^"]+)"',html).group(1)}
    def upload(self): return self.client.post('/api/case',data={'description':'Fictional unpaid salary case in England','consent':'yes'},headers=self.headers)
    def post(self,path,body): return self.client.post('/api/'+path,json=body,headers=self.headers)
    def test_consent_and_csrf(self):
        self.assertEqual(self.client.post('/api/clear',json={}).status_code,403)
        self.assertEqual(self.client.post('/api/case',data={'description':'case'},headers=self.headers).status_code,400)
    def test_upload_and_clear(self):
        self.assertEqual(self.upload().status_code,200)
        self.assertTrue(self.client.get('/api/state').json['loaded'])
        self.post('clear',{}); self.assertFalse(self.client.get('/api/state').json['loaded'])
    def test_document_upload(self):
        r=self.client.post('/api/case',data={'file':(io.BytesIO(b'Fictional legal case'),'case.txt'),'consent':'yes'},headers=self.headers)
        self.assertEqual(r.status_code,200)
    @patch('app.classify_case')
    def test_referral(self,mock):
        mock.return_value=(Assessment(category='Employment',summary='Salary',reason='Wages',stated_facts=[],missing_information=[],clarification_questions=[],potential_evidence=[],needs_clarification=False),{'model':'test','latency_seconds':0,'total_tokens':0})
        self.upload(); self.assertTrue(self.post('classify',{}).json['eligible'])
        self.assertEqual(self.post('find',{'mode':'location','lat':54,'lon':-2}).status_code,400)
        d=self.post('find',{'mode':'exact','postcode':'CA1'}).json
        self.assertGreater(d['total'],0); self.assertTrue(all(r['district']=='CA1' for r in d['rows']))
    @patch('app.ask_legal_ai')
    def test_chat_history(self,mock):
        mock.return_value=(Guidance(answer='Prepare payslips',next_steps=[],evidence=[],questions=[],source_ids=['acas'],urgent_professional_help=False),{'model':'test','latency_seconds':0,'total_tokens':0})
        self.upload(); self.assertEqual(self.post('chat',{'question':'What next?'}).status_code,200)
        self.assertEqual(len(self.client.get('/api/state').json['history']),1)
        self.post('chat',{'question':'What evidence?'}); self.assertEqual(len(mock.call_args.args[2]),1)
    def test_sessions_isolated(self):
        self.upload(); other=self.app.test_client(); self.assertFalse(other.get('/api/state').json['loaded'])

    @patch('app.districts', return_value=['CA1', 'CA2'])
    @patch('app.classify_case')
    def test_known_category_with_questions_allows_location(self, mock, geo):
        mock.return_value=(Assessment(category='Employment',summary='Dismissal',reason='Unpaid wages',stated_facts=[],missing_information=['Contract'],clarification_questions=['Do you have a contract?'],potential_evidence=[],needs_clarification=True),{'model':'test','latency_seconds':0,'total_tokens':0})
        self.upload()
        response=self.post('classify',{}).json
        self.assertTrue(response['eligible'])
        self.assertEqual(response['referral'],'Employment law solicitor')
        self.assertEqual(self.post('find',{'mode':'location','lat':54.9,'lon':-2.9}).status_code,400)
        geo.assert_not_called()
        result=self.post('find',{'mode':'location','consent':True,'lat':54.9,'lon':-2.9,'radius':10000})
        self.assertEqual(result.status_code,200)
        self.assertGreater(result.json['total'],0)
        self.assertTrue(all(r['district'] in ['CA1','CA2'] and 'Employment' in [a.strip() for a in r['work_areas'].split(',')] for r in result.json['rows']))
        self.assertEqual(result.json['category'],'Employment')

    @patch('app.classify_case')
    def test_unknown_category_blocks_matching(self, mock):
        for category in ('Other','Uncertain'):
            mock.return_value=(Assessment(category=category,summary='Case',reason='Unsupported',stated_facts=[],missing_information=[],clarification_questions=[],potential_evidence=[],needs_clarification=False),{'model':'test','latency_seconds':0,'total_tokens':0})
            self.upload()
            self.assertFalse(self.post('classify',{}).json['eligible'])
            self.assertEqual(self.post('find',{'mode':'exact','postcode':'CA1'}).status_code,400)

    @patch('app.classify_case')
    def test_dedicated_solicitors_page(self,mock):
        mock.return_value=(Assessment(category='Employment',summary='Salary',reason='Wages',stated_facts=[],missing_information=[],clarification_questions=[],potential_evidence=[],needs_clarification=True),{'model':'test','latency_seconds':0,'total_tokens':0})
        self.assertEqual(self.client.get('/solicitors').status_code,302)
        self.upload(); self.post('classify',{})
        d=self.post('find',{'mode':'exact','postcode':'CA1'}).json
        self.assertGreater(d['total'],0)
        r=self.client.get('/solicitors'); self.assertEqual(r.status_code,200)
        html=r.get_data(as_text=True)
        self.assertIn('Solicitor practices',html)
        self.assertIn('CONTACT DETAILS',html)
        self.assertNotIn('SRA number:',html)
        self.assertNotIn('DIRECTORY MATCH',html)
        other=self.app.test_client(); self.assertEqual(other.get('/solicitors').status_code,302)
        self.post('clear',{}); self.assertEqual(self.client.get('/solicitors').status_code,302)
