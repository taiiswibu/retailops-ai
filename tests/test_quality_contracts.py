import pytest


def test_browser_fixture_does_not_dispatch_to_demo(monkeypatch):
    from retailops import demo_runtime, quality_fixture
    import os

    def inherited_demo(_root):
        monkeypatch.setenv('RETAILOPS_REPORT_DELIVERY_WEBHOOK', 'http://127.0.0.1:5683/webhook/retailops-master-delivery')
        monkeypatch.setenv('RETAILOPS_SERVICE_TOKEN', 'demo-local-service-only')
        monkeypatch.setenv('RETAILOPS_DEMO_SHOPPING_ENABLED', '1')

    monkeypatch.setattr(demo_runtime, 'configure', inherited_demo)
    for key in ('PGDATABASE', 'RETAILOPS_DEMO', 'APP_ENV', 'RETAILOPS_REQUIRE_STAFF',
                'RETAILOPS_CATALOG_WORKER', 'RETAILOPS_EXPIRATION_WORKER', 'RETAILOPS_DELIVERY',
                'RETAILOPS_ALLOW_UNCLASSIFIED_RECEIPT', 'RETAILOPS_SERVICE_TOKEN', 'RETAILOPS_REPORT_DELIVERY_WEBHOOK'):
        monkeypatch.setenv(key, os.getenv(key, ''))
    quality_fixture.configure('unused')
    assert os.environ['PGDATABASE'].startswith('retailops_test_')
    assert os.environ['RETAILOPS_DEMO'] == '0'
    assert os.environ['RETAILOPS_DELIVERY'] == 'mock'
    assert os.environ['RETAILOPS_REPORT_DELIVERY_WEBHOOK'] == ''
    assert os.environ['RETAILOPS_SERVICE_TOKEN'] == 'fixture-service'
    assert 'RETAILOPS_DEMO_SHOPPING_ENABLED' not in os.environ
from fastapi import HTTPException
from starlette.requests import Request

from retailops.store.quality import operations_auth, proposal, QARequest


def request(token):
    return Request({'type':'http','headers':[(b'x-retailops-operations',token.encode())]})


def test_operations_token_is_required_in_live_and_test(monkeypatch):
    monkeypatch.setenv('RETAILOPS_OPERATIONS_TOKEN','fixture-operations')
    monkeypatch.setenv('RETAILOPS_DEMO','1')
    for token in ('','fixture-service','fixture-manager'):
        with pytest.raises(HTTPException) as e:
            operations_auth(request(token))
        assert e.value.status_code == 401
    operations_auth(request('fixture-operations'))
    monkeypatch.setenv('RETAILOPS_DEMO','0')
    operations_auth(request('fixture-operations'))


def test_live_fixture_qa_is_denied_before_any_write(monkeypatch):
    from types import SimpleNamespace
    from uuid import uuid4
    from retailops.store.quality import browser_run, dispatch
    body = QARequest(key=uuid4(), suite='fixture')
    with pytest.raises(HTTPException) as error:
        browser_run(SimpleNamespace(info=SimpleNamespace(dbname='retailops')), body)
    assert error.value.status_code == 403
    monkeypatch.setenv('RETAILOPS_OPERATIONS_TOKEN', 'fixture-operations')
    with pytest.raises(HTTPException) as error:
        dispatch(body)
    assert error.value.status_code == 403


def test_host_worker_never_executes_fixture_jobs():
    from retailops.qa_worker import run_job
    from uuid import uuid4
    with pytest.raises(ValueError):
        run_job({'id':str(uuid4()),'suite':'fixture','environment':'TEST'})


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
