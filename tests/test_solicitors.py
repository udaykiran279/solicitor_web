import pandas as pd
from legalai.solicitors import load_directory, matching_firms, safe_website, CATEGORY_AREAS, REQUIRED

def test_actual_snapshot():
    firms, stats = load_directory()
    assert stats == {'total':25089,'eligible':8854,'with_work_areas':8348}
    assert set(firms.country) <= {'England','Wales'}
    assert set(firms.authorisation_status) == {'YES'}
    assert set(firms.organisation_type) == {'FIRMSRA'}
    for category in CATEGORY_AREAS:
        assert len(matching_firms(firms,category)) > 0
    assert matching_firms(firms,'Uncertain').empty

def test_matching_and_postcode():
    firms, _ = load_directory()
    matches = matching_firms(firms,'Employment',town=' london ',country='England')
    assert len(matches)>0
    assert matches.town.str.casefold().eq('london').all()
    assert matches.work_areas.str.split(',').map(lambda a:'Employment' in [x.strip() for x in a]).all()
    assert matching_firms(firms,'Employment',town='not a town').empty
    row = matching_firms(firms,'Employment').query("postcode != ''").iloc[0]
    full=row.postcode.replace(' ','').upper()
    assert row.sra_number in set(matching_firms(firms,'Employment',postcode=full).sra_number)
    assert row.sra_number in set(matching_firms(firms,'Employment',postcode=full[:-3]).sra_number)

def test_comma_and_exact_matching():
    d=pd.DataFrame([{'work_areas':'Wills, Trusts and Tax Planning','practice_name':'A','town':'York','postcode':'YO1 1AA','country':'England','sra_number':'1'}, {'work_areas':'Employment Tribunal Other','practice_name':'B','town':'York','postcode':'YO10 1AA','country':'England','sra_number':'2'}])
    assert len(matching_firms(d,'Wills and Probate'))==1
    assert matching_firms(d,'Employment').empty
    assert matching_firms(d,'Wills and Probate',postcode='YO10').empty

def test_website():
    assert safe_website('example.org')=='https://example.org'
    assert safe_website('javascript:alert(1)') is None
    assert safe_website('https://user:pass@example.org') is None
    assert safe_website('') is None
