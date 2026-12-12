"""Collect bounded retailer price facts; never writes catalog or approves prices.

Input CSV: barcode,url. Source review JSON: allowed_hosts (bounded factual use).
All evidence must remain under ignored output/. No schedules or n8n mutations.
"""
import argparse
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import time
from urllib.parse import urlsplit

import httpx

from retailops.catalog.collect import barcode
from retailops.catalog.retail_prices import collect, robots, checked_url, AccessStopped


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--targets',type=Path,required=True)
    parser.add_argument('--source-review',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    root=(Path.cwd()/'output').resolve()
    if not args.output.resolve().is_relative_to(root):
        parser.error('Evidence output must stay under ignored output/')
    review_bytes=args.source_review.read_bytes()
    approved=set(json.loads(review_bytes)['allowed_hosts'])
    targets=list(csv.DictReader(args.targets.open(encoding='utf-8-sig',newline='')))
    if not 1 <= len(targets) <= 500:
        parser.error('Provide 1–500 explicit public product URLs')
    for target in targets:
        if barcode(target['barcode'])!=target['barcode'] or checked_url(target['url']).hostname not in approved:
            parser.error('Invalid GTIN or source outside reviewed factual-use scope')
    results=[];policies={};stopped=set()
    with httpx.Client(timeout=15,follow_redirects=False,trust_env=False) as client:
        for target in targets:
            host=urlsplit(target['url']).hostname
            record={**target,'status':'source_stopped','reason':'earlier_access_denial'}
            if host not in stopped:
                try:
                    if host not in policies:
                        policies[host]=robots(client,'https://'+host)
                        time.sleep(1.2)
                    policy,policy_sha=policies[host]
                    record=collect(client,target['url'],target['barcode'],policy,policy_sha)
                except AccessStopped as exc:
                    stopped.add(host);record['reason']=str(exc)
                except (ValueError,httpx.HTTPError) as exc:
                    record={**target,'status':'review_required','reason':type(exc).__name__}
                time.sleep(1.2)
            results.append(record)
            args.output.parent.mkdir(parents=True,exist_ok=True)
            args.output.write_text(json.dumps({'collected_at':datetime.now(timezone.utc).isoformat(),
                'source_use_review_sha256':sha256(review_bytes).hexdigest(),'observations':results},
                ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({'observations':len(results),'candidates':sum(r['status']=='candidate' for r in results)}))


if __name__=='__main__':
    main()
