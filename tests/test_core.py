from unittest.mock import patch, Mock
import json
import pytest
import requests
from legalai.classifier import Assessment, classify_case, referral_for, can_match_solicitors, ClassificationError, MODEL
from legalai.documents import extract_text

SAMPLE = dict(category="Employment", summary="User reports dismissal.", reason="Employment dispute.", stated_facts=["User reports dismissal."], missing_information=[], clarification_questions=[], potential_evidence=["Contract"], needs_clarification=False)

def fake_response(value):
    response = Mock()
    response.json.return_value = {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(value)}}], "usage": {"total_tokens": 100}}
    return response

def test_classification():
    with patch('legalai.classifier.requests.post', return_value=fake_response(SAMPLE)) as post:
        result, metrics = classify_case("I was dismissed.", "fake-key")
        assert result.category == "Employment"
        assert referral_for(result) == "Employment law solicitor"
        assert metrics['total_tokens'] == 100
        assert post.call_args.kwargs['json']['model'] == MODEL
        assert post.call_args.kwargs['json']['response_format']['json_schema']['strict'] is True

@pytest.mark.parametrize('category,clarify', [('Uncertain', False), ('Uncertain', True), ('Other', False), ('Other', True)])
def test_abstain(category, clarify):
    result = Assessment.model_validate({**SAMPLE, 'category': category, 'needs_clarification': clarify})
    assert referral_for(result).startswith('Referral withheld')

def test_invalid_category():
    with patch('legalai.classifier.requests.post', return_value=fake_response({**SAMPLE, 'category': 'invented'})):
        with pytest.raises(ClassificationError): classify_case('Example', 'key')

def test_timeout():
    with patch('legalai.classifier.requests.post', side_effect=requests.Timeout):
        with pytest.raises(ClassificationError, match='timed out'): classify_case('Example', 'key')

def test_empty():
    with pytest.raises(ValueError): classify_case(' ', 'key')

def test_text():
    assert extract_text('example.txt', b'  fictional case  ') == 'fictional case'

def test_pdf():
    import pymupdf
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((72,72), 'Fictional legal case')
        data = pdf.tobytes()
    assert extract_text('example.pdf', data) == 'Fictional legal case'

def test_empty_document():
    with pytest.raises(ValueError, match='No selectable text'): extract_text('example.txt', b' ')


def test_missing_evidence_does_not_block_directory():
    result = Assessment.model_validate({**SAMPLE, 'needs_clarification': True, 'clarification_questions': ['Do you have a contract?']})
    assert can_match_solicitors(result)
    assert referral_for(result) == 'Employment law solicitor'
