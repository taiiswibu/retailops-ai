"""Phase 1: official source download and auditable workbook transformation."""
import argparse
import csv
import hashlib
import json
import os
import shutil
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zipfile import ZipFile

import requests
from openpyxl import load_workbook

URL = 'https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip'
FIELDS = ['invoice_no','stock_code','description','quantity','invoice_date','unit_price','customer_id','country']
ALIASES = {'invoice':'invoice_no','invoiceno':'invoice_no','stockcode':'stock_code','description':'description','quantity':'quantity','invoicedate':'invoice_date','price':'unit_price','unitprice':'unit_price','customerid':'customer_id','country':'country'}
EXCLUDED = {'china','people\'s republic of china','pr china','prc','hong kong','macau','macao'}

def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def download(root):
    root.mkdir(parents=True,exist_ok=True)
    target = root/'source.zip'
    if not target.exists():
        tmp = target.with_suffix('.part')
        try:
            with requests.get(URL,stream=True,timeout=(10,120)) as r:
                r.raise_for_status()
                with tmp.open('wb') as f:
                    for chunk in r.iter_content(1024*1024): f.write(chunk)
            with ZipFile(tmp) as z:
                if not any(n.lower().endswith('.xlsx') for n in z.namelist()): raise ValueError('Expected XLSX in archive')
            os.replace(tmp,target)
        finally:
            tmp.unlink(missing_ok=True)
    workbook = root/'online_retail_II.xlsx'
    with ZipFile(target) as z:
        names = [n for n in z.namelist() if n.lower().endswith('.xlsx')]
        if len(names)!=1: raise ValueError('Expected one workbook')
        if not workbook.exists():
            tmp = workbook.with_suffix('.part')
            try:
                with z.open(names[0]) as src,tmp.open('wb') as dst: shutil.copyfileobj(src,dst)
                os.replace(tmp,workbook)
            finally: tmp.unlink(missing_ok=True)
    return workbook

def text(v):
    if v is None: return ''
    if isinstance(v,float) and v.is_integer(): return str(int(v))
    return str(v).strip()

def normalize(row):
    invoice,sku,description,quantity,when,price,customer,country = row
    if text(country).casefold() in EXCLUDED: return None,'excluded_country'
    if not text(invoice) or not text(sku) or not isinstance(when,datetime) or not text(country): return None,'invalid_required'
    try:
        q = Decimal(str(quantity)); p = Decimal(str(price))
        if not q.is_finite() or not p.is_finite() or q != q.to_integral_value() or q==0 or p<0: return None,'invalid_numeric'
    except (InvalidOperation,ValueError): return None,'invalid_numeric'
    kind = 'cancellation' if text(invoice).upper().startswith('C') else 'adjustment' if q<0 or p==0 else 'sale'
    if kind=='cancellation' and q>0: return None,'unexpected_cancellation_sign'
    return [text(invoice),text(sku),text(description),int(q),when.isoformat(sep=' '),str(p),text(customer),text(country),kind,str(q*p)],None

def transform(workbook,out):
    workbook=Path(workbook); out=Path(out); out.mkdir(parents=True,exist_ok=True)
    sha=digest(workbook); counts=Counter(); kinds=Counter(); totals=Counter(); sheets={}
    wb=load_workbook(workbook,read_only=True,data_only=True)
    accepted=out/'transactions.csv.part'; rejects=out/'rejected.csv.part'
    try:
        with accepted.open('w',encoding='utf-8',newline='') as a,rejects.open('w',encoding='utf-8',newline='') as b:
            writer=csv.writer(a); reject=csv.writer(b)
            writer.writerow(['source_sha256','source_sheet','source_row',*FIELDS,'event_kind','line_value_gbp'])
            reject.writerow(['source_sha256','source_sheet','source_row','reason'])
            for ws in wb.worksheets:
                rows=ws.values; header=next(rows,None)
                if not header: raise ValueError(f'Empty sheet: {ws.title}')
                keys=[ALIASES.get(''.join(str(v).lower().split())) for v in header]
                if any(keys.count(f)!=1 for f in FIELDS): raise ValueError(f'Unexpected columns: {ws.title}: {header}')
                indexes=[keys.index(f) for f in FIELDS]; n=0
                for i,raw in enumerate(rows,2):
                    if all(v is None for v in raw): continue
                    counts['raw']+=1; n+=1
                    result,reason=normalize([raw[j] for j in indexes])
                    if reason:
                        counts[reason]+=1; reject.writerow([sha,ws.title,i,reason]); continue
                    writer.writerow([sha,ws.title,i,*result]); counts['accepted']+=1
                    if not result[6]: counts['missing_customer_accepted']+=1
                    if not result[2]: counts['missing_description_accepted']+=1
                    kinds[result[-2]]+=1; totals[result[-2]]+=Decimal(result[-1])
                sheets[ws.title]=n
        manifest={'source_url':URL,'source_sha256':sha,'dataset':'UCI Online Retail II','license':'CC BY 4.0','doi':'10.24432/C5CG6D','processed_at':datetime.now(timezone.utc).isoformat(),'counts':dict(counts),'rows_by_sheet':sheets,'event_counts':dict(kinds),'signed_value_gbp_by_kind':{k:str(v) for k,v in totals.items()},'excluded_country_labels':sorted(EXCLUDED),'duplicate_policy':'Preserve source rows; identity is workbook SHA + sheet + row. Do not drop exact-looking rows without business evidence.'}
        os.replace(accepted,out/'transactions.csv'); os.replace(rejects,out/'rejected.csv')
        (out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
        return manifest
    finally:
        wb.close(); accepted.unlink(missing_ok=True); rejects.unlink(missing_ok=True)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--workbook',type=Path); p.add_argument('--raw',type=Path,default=Path('data/raw')); p.add_argument('--out',type=Path,default=Path('data/processed')); a=p.parse_args()
    print(json.dumps(transform(a.workbook or download(a.raw),a.out),indent=2))

if __name__=='__main__': main()
