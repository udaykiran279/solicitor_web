from unittest.mock import patch
import json
import pytest
from legalai.guidance import ask_legal_ai, SOURCES
from legalai.classifier import ClassificationError, MODEL
from test_core import fake_response

SAMPLE = {'answer':'Consider contacting Acas.', 'next_steps':['Keep the dismissal email.'], 'evidence':['Contract'], 'questions':['Where did you work?'], 'source_ids':['acas'], 'urgent_professional_help':False}

def test_guidance_context():
    with patch('legalai.guidance.requests.post', return_value=fake_response(SAMPLE)) as post:
        result, metrics=ask_legal_ai('Dismissal in England','What next?',[{'role':'user','content':'Earlier question'}],'test')
        assert result.source_ids==['acas'] and metrics['model']==MODEL
        payload=post.call_args.kwargs['json']; context=json.loads(payload['messages'][1]['content'])
        assert context['case']=='Dismissal in England' and context['latest_question']=='What next?'
        assert context['recent_conversation'][0]['content']=='Earlier question'
        assert set(context['reference_notes'])==set(SOURCES)
        assert payload['response_format']['json_schema']['strict'] is True

def test_invalid_source():
    with patch('legalai.guidance.requests.post',return_value=fake_response({**SAMPLE,'source_ids':['invented']})):
        with pytest.raises(ClassificationError): ask_legal_ai('Case','Question',[],'test')

def test_missing_question():
    with pytest.raises(ValueError): ask_legal_ai('Case',' ',[],'test')

def test_history_bounded():
    with patch('legalai.guidance.requests.post',return_value=fake_response(SAMPLE)) as post:
        ask_legal_ai('Case','Question',[{'role':'user','content':str(i)} for i in range(20)],'test')
        context=json.loads(post.call_args.kwargs['json']['messages'][1]['content'])
        assert len(context['recent_conversation'])==8
