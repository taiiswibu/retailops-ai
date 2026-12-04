import csv
from datetime import datetime
from openpyxl import Workbook
from retailops.ingest import transform, normalize

D=datetime(2010,1,1)
def test_classify():
    assert normalize(['C001','001','gift',-2,D,'3.10',None,'UK'])[0][-2:] == ['cancellation','-6.20']
    assert normalize(['001','001','gift',-2,D,3,None,'UK'])[0][-2]=='adjustment'
    assert normalize(['001','001','gift',1,D,0,None,'UK'])[0][-2]=='adjustment'

def test_invalid():
    assert normalize(['C001','a','gift',1,D,3,None,'UK'])[1]=='unexpected_cancellation_sign'
    assert normalize(['001','a','gift',1,D,-3,None,'UK'])[1]=='invalid_numeric'
    assert normalize(['001','a','gift',1,D,3,None,'China'])[1]=='excluded_country'

def test_workbook(tmp_path):
    w=Workbook(); s=w.active; s.title='2009-2010'
    h=['Invoice','StockCode','Description','Quantity','InvoiceDate','Price','Customer ID','Country']; s.append(h)
    s.append(['001','0001','Gift',2,D,3,None,'United Kingdom']); s.append(['001','0001','Gift',2,D,3,None,'United Kingdom'])
    s.append(['C001','0001','Gift',-1,D,3,12345,'United Kingdom']); s.append(['002','0002','Gift',1,D,3,12345,'China'])
    s2=w.create_sheet('2010-2011'); s2.append(h); s2.append(['003','0002',None,1,D,2,12345,'France'])
    f=tmp_path/'source.xlsx'; w.save(f); out=tmp_path/'out'
    m=transform(f,out); assert m['counts']['raw']==5; assert m['counts']['accepted']==4; assert m['counts']['excluded_country']==1
    assert m['counts']['missing_customer_accepted']==2; assert m['event_counts']=={'sale':3,'cancellation':1}
    with (out/'transactions.csv').open() as x: data=list(csv.DictReader(x))
    assert len(data)==4 and data[0]['stock_code']=='0001'
    old=(out/'transactions.csv').read_bytes(); transform(f,out); assert old==(out/'transactions.csv').read_bytes()
