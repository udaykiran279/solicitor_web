import unittest
from unittest.mock import patch, Mock
from legalai.location import normalize_outcode, districts, nearby_firms, public_rows
from legalai.solicitors import load_directory

class LocationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.firms,_=load_directory()
    def test_postcode(self):
        self.assertEqual(normalize_outcode('ca1 1aa'),'CA1')
        self.assertEqual(normalize_outcode('SW1A1AA'),'SW1A')
        self.assertEqual(normalize_outcode('ca10'),'CA10')
    def test_reject_pattern(self):
        for x in ['CA.*','(CA1|CA2)','', '123']:
            with self.assertRaises(ValueError): normalize_outcode(x)
    def test_anchored_matching(self):
        matches=nearby_firms(self.firms,'Employment',['CA1'])
        self.assertTrue(len(matches)>0)
        self.assertTrue(matches.district.eq('CA1').all())
        self.assertTrue(matches.country.isin(['England','Wales']).all())
    def test_unknown_category(self): self.assertEqual(len(nearby_firms(self.firms,'Uncertain',['CA1'])),0)
    @patch('legalai.location.requests.get')
    def test_geo_api(self,get):
        r=Mock(status_code=200); r.json.return_value={'result':[{'outcode':'CA1','country':['England']},{'outcode':'DG1','country':['Scotland']},{'outcode':'CA2','country':['England']}]};get.return_value=r
        self.assertEqual(districts(lat=54.9,lon=-2.9),['CA1','CA2'])
        self.assertEqual(get.call_args.kwargs['params']['radius'],10000)
    def test_invalid_coordinates(self):
        with self.assertRaises(ValueError): districts(lat=float('nan'),lon=1)
    def test_public_fields(self):
        rows=public_rows(nearby_firms(self.firms,'Employment',['CA1']))
        self.assertTrue(all('sra_number' in r and 'id' not in r for r in rows))
