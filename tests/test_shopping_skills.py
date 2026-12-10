"""Runtime skill discovery, selective prompt loading and read-tool permissions."""
import json
from uuid import uuid4

import pytest

from retailops.store import shopping, shopping_agent
from retailops.store.shopping_skills import registry
from retailops.store.shopping_skills.budget_planner import tools as budget


@pytest.fixture
def fake_model(monkeypatch):
    p = shopping.prefix()
    for key, value in {'ENABLED':'1', 'FREE_TIER_CONFIRMED':'1',
                       'GEMINI_MODEL':'fixture-model', 'GEMINI_API_KEY':'fixture',
                       'GROQ_API_KEY':''}.items():
        monkeypatch.setenv(p+key, value)
    monkeypatch.setattr(shopping_agent, 'reserve', lambda: True)
    return p


def test_skill_manifest_covers_every_tool_and_fixed_instructions():
    assert len(registry.SKILLS) == 8
    assert set(registry.BY_NAME) == {
        'conversation', 'product_advisor', 'product_search', 'comparison',
        'budget_planner', 'cart_assistant', 'order_support', 'store_policy'}
    assert set(shopping.TOOLS) <= set().union(*(s.tools for s in registry.SKILLS))
    for skill in registry.SKILLS:
        assert (registry.ROOT / skill.name / 'tools.py').is_file()
        assert 0 < len(registry.instruction(skill.name)) <= registry.MAX_INSTRUCTION_CHARS
    with pytest.raises(ValueError, match='unknown_skill'):
        registry.instruction('../store_policy')
    with pytest.raises(ValueError, match='invalid_skill_selection'):
        registry.compose('core', tuple(registry.BY_NAME))
    with pytest.raises(ValueError, match='invalid_skill_selection'):
        registry.compose('core', ('comparison', 'comparison'))


@pytest.mark.parametrize('intent,scope,maximum,expected', [
    ('greeting', None, None, ('conversation',)),
    ('food', 'quick_food', 30000, ('product_advisor','budget_planner')),
    ('search', None, None, ('product_search',)),
    ('compare', None, None, ('comparison',)),
    ('cart', None, 20000, ('cart_assistant','budget_planner')),
    ('orders', None, None, ('order_support',)),
    ('policy', None, None, ('store_policy',)),
])
def test_skill_selection_and_selective_prompt(intent,scope,maximum,expected):
    names = registry.select(intent,scope,maximum)
    assert names == expected
    prompt = registry.compose('COMMON',names)
    for skill in registry.BY_NAME:
        assert (f'[{skill}]' in prompt) == (skill in expected)
    assert len(prompt) < len('COMMON') + sum(len(registry.instruction(n)) for n in registry.BY_NAME)


def test_permissions_are_per_skill_not_model_supplied():
    assert registry.permits('orders','get_my_orders')
    assert registry.permits('compare','compare_products')
    assert registry.permits('cart','get_product')
    assert registry.permits('food','scoped_catalog_search')
    assert not registry.permits('recommend','get_my_orders')
    assert not registry.permits('orders','search_products')
    assert not registry.permits('chat','search_products')
    for intent in registry.BY_INTENT:
        assert not registry.permits(intent,'create_order')
        assert not registry.permits(intent,'cancel_order')
        assert not registry.permits(intent,'execute_sql')


def test_local_dispatch_calls_actual_module(monkeypatch):
    from retailops.store.shopping_skills.product_search import tools
    seen = []
    def lookup(search, db, query, maximum, in_stock):
        seen.append((query,maximum,in_stock))
        return []
    monkeypatch.setattr(tools,'retrieve',lookup)
    result=shopping.execute_tool(None,'search_products',
        {'query':'Pepsi','max_vnd':30000},None,maximum=20000)
    assert result=={'items':[]} and seen==[('Pepsi',20000,True)]
    assert shopping.execute_tool(None,'get_my_orders',{},None)=={'sign_in':True,'orders':[]}
    assert shopping.execute_tool(None,'get_store_policy',{'topic':'returns'},None)['policy']['version']==1
    assert budget.within({'sale_vnd':15000},15000,30000)
    assert not budget.within({'sale_vnd':None},15000,30000)


def test_runtime_planning_and_review_load_different_skills(fake_model):
    prompts=[]
    def model(provider, name, key, prompt, declarations):
        prompts.append(prompt['system'])
        tool=declarations[0]['name']
        if tool=='plan_shopping':
            return [{'name':tool,'arguments':{'action':'compare','terms':['Pepsi','7Up']}}],20,5
        assert json.loads(prompt['user'])['observations'][0]['price_vnd']==15000
        return [{'name':tool,'arguments':{'action':'answer','selected':[1,2]}}],20,5
    # The heuristic hint can be wrong: the model can still select another
    # approved action. Review then uses the actual skill, not the old hint.
    agent=shopping_agent.Agent(fake_model,model)
    plan=agent.plan('Hai loại này khác nhau gì?',None,{},[],hint='search')
    assert plan.action=='compare'
    assert agent.attempts[0]['skills_loaded']==['product_search','product_advisor']
    assert '[product_search]' in prompts[0] and '[comparison]' not in prompts[0]
    rows=[{'id':uuid4(),'name':'Pepsi','sale_vnd':15000,'available':3,'can_order':True},
          {'id':uuid4(),'name':'7Up','sale_vnd':17000,'available':2,'can_order':True}]
    review=agent.review('Hai loại này khác nhau gì?',plan,rows,None)
    assert review.selected==[1,2]
    assert agent.attempts[1]['skills_loaded']==['comparison']
    assert '[comparison]' in prompts[1] and '[product_advisor]' not in prompts[1]
    assert len(prompts)==2


def test_missing_instruction_falls_back_without_provider(fake_model,monkeypatch):
    def missing(name):
        raise FileNotFoundError('fixture')
    monkeypatch.setattr(registry,'instruction',missing)
    def forbidden(*args):
        raise AssertionError('A missing instruction must not call provider')
    agent=shopping_agent.Agent(fake_model,forbidden)
    assert agent.plan('Tìm món ăn cho buổi đi chơi',None,{},[]) is None
    assert agent.blocked=='skill_unavailable' and not agent.attempts


def test_local_answer_reports_executed_skill_without_model(monkeypatch):
    def forbidden(*args,**kwargs):
        raise AssertionError('No provider or catalog for greeting')
    monkeypatch.setattr(shopping,'search',forbidden)
    result=shopping.answer(None,'Chào bạn',None,{},None,call=forbidden)
    assert result['skills']==['conversation'] and not result['attempts']
    assert result['intent']=='greeting'
