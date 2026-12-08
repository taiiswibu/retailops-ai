import pytest
from fastapi import HTTPException
from starlette.requests import Request

from retailops.store.quality import operations_auth, proposal, QARequest


def request(token):
    return Request({'type':'http','headers':[(b'x-retailops-operations',token.encode())]})


def test_operations_token_never_grants_live_access(monkeypatch):
    monkeypatch.setenv('RETAILOPS_OPERATIONS_TOKEN','fixture-operations')
    monkeypatch.setenv('RETAILOPS_DEMO','1')
    for token in ('','fixture-service','fixture-manager'):
        with pytest.raises(HTTPException) as e:
            operations_auth(request(token))
        assert e.value.status_code == 401
    operations_auth(request('fixture-operations'))
    monkeypatch.setenv('RETAILOPS_DEMO','0')
    with pytest.raises(HTTPException) as e:
        operations_auth(request('fixture-operations'))
    assert e.value.status_code == 403


def test_qa_contract_rejects_code_urls_and_unknown_suites():
    from pydantic import ValidationError
    from uuid import uuid4
    for extras in ({'url':'https://example.com'}, {'command':'whoami'}, {'suite':'live'}, {'execution_id':'../secret'}):
        with pytest.raises(ValidationError):
            QARequest(key=uuid4(), **extras)


def test_incident_preserves_simulation_and_reproduction_without_claiming_root_cause():
    qa={'run_id':'fixture','revision':'fixture-head','simulated':True,'checks':[
        {'name':'catalog','status':'FAIL','steps':['Open TEST storefront','Search TEST SKU'],
         'url':'http://127.0.0.1:4181/#/store','screenshot':'filtered.png'},
        {'name':'health','status':'PASS','steps':['GET health'],'url':'http://127.0.0.1:4181'}]}
    result=proposal(qa)
    assert result['classification']=='test_simulation'
    assert result['evidence']==qa['checks'][:1]
    assert result['owner']=='IT Operations'
    assert 'Manager' in result['next_steps'][1]
    assert 'root cause' in result['limitations'][0]
