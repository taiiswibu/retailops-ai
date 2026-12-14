"""Retail approval-bound outbox and per-message Telegram checkpoints."""
import os
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import Field

from retailops.automation import delivery
from retailops.commerce.auth import DB, Input
from retailops.store.catalog import Service, record_audit

router = APIRouter(prefix='/api/v1/store/service/reporting',tags=['retail delivery'])


def chunks(text):
    # Conservative UTF-16 budget, including an explicit part label.
    result, current, units = [],'',0
    for char in text:
        size = len(char.encode('utf-16-le'))//2
        if units+size>3800:
            result.append(current); current,units='',0
        current += char; units += size
    if current: result.append(current)
    return [f'[{i+1}/{len(result)}]\n'+part for i,part in enumerate(result)]


def message_parts(text, target):
    if target[0] == 'telegram' and os.getenv('RETAILOPS_PORTFOLIO_MODE') == '1':
        text = 'PORTFOLIO · Dữ liệu nghiệp vụ mô phỏng — báo cáo quản trị nội bộ\n' + text
    return chunks(text)


def recover(db):
    with db.transaction():
        rows = db.execute("""UPDATE retail.delivery_outbox SET state='unknown',error='interrupted_sending',finished_at=now()
            WHERE state='sending' AND claimed_at<now()-interval '2 minutes' RETURNING report_id,version""").fetchall()
        for row in rows:
            db.execute("UPDATE retail.delivery_parts SET state='unknown' WHERE report_id=%s AND version=%s AND state='sending'",(row['report_id'],row['version']))
            db.execute("UPDATE retail.reports SET state='unknown' WHERE id=%s AND version=%s AND state='sending'",(row['report_id'],row['version']))
            record_audit(db,'outbox-recovery','report_unknown',detail=f"{row['report_id']};v{row['version']};interrupted_sending")
    return len(rows)


def queue(db, report_id, version, actor):
    target = delivery.destination()
    with db.transaction():
        row = db.execute('SELECT * FROM retail.reports WHERE id=%s FOR UPDATE',(report_id,)).fetchone()
        if not row: raise HTTPException(404,'Không có báo cáo')
        fingerprint = delivery.digest([target,row['content']])
        if row['version']!=version or row['state']!='approved' or row['delivery_digest']!=fingerprint:
            raise HTTPException(409,'Chưa duyệt đúng phiên bản/nội dung/đích nhận')
        if db.execute('SELECT 1 FROM retail.delivery_outbox WHERE report_id=%s AND version=%s',(report_id,version)).fetchone():
            raise HTTPException(409,'Phiên bản đã có delivery checkpoint')
        db.execute("""INSERT INTO retail.delivery_outbox(report_id,version,digest,destination_hash,state)
            VALUES (%s,%s,%s,%s,'queued')""",(report_id,version,fingerprint,delivery.digest(target)))
        for index,part in enumerate(message_parts(row['content'],target)):
            db.execute("INSERT INTO retail.delivery_parts(report_id,version,part,payload_hash,state) VALUES (%s,%s,%s,%s,'pending')",(report_id,version,index,delivery.digest(part)))
        record_audit(db,actor,'report_queued',detail=f'{report_id};v{version}')
    payload = dict(report_id=str(report_id),version=version,digest=fingerprint)
    # Queue is durable before contacting n8n. Failure does not send or auto-retry Telegram.
    webhook = os.getenv('RETAILOPS_REPORT_DELIVERY_WEBHOOK','')
    if webhook:
        try:
            with httpx.Client(timeout=25,trust_env=False,follow_redirects=False) as client:
                client.post(webhook,headers={'Authorization':'Bearer '+os.getenv('RETAILOPS_SERVICE_TOKEN','')},json=payload)
        except httpx.RequestError:
            pass
    return {'state':'queued',**payload}


class DeliveryRequest(Input):
    report_id: UUID
    version: int = Field(strict=True,ge=1)
    digest: str = Field(pattern=r'^[a-f0-9]{64}$')
    execution_id: str = Field(pattern=r'^[1-9][0-9]{0,19}$')


@router.post('/delivery')
def deliver(body: DeliveryRequest, db: DB, role: Service):
    return dispatch(db,body,role)


def dispatch(db, body, actor):
    recover(db)
    target = delivery.destination()
    with db.transaction():
        row = db.execute('SELECT * FROM retail.reports WHERE id=%s FOR UPDATE',(body.report_id,)).fetchone()
        out = db.execute('SELECT * FROM retail.delivery_outbox WHERE report_id=%s AND version=%s FOR UPDATE',(body.report_id,body.version)).fetchone()
        if not row or not out: raise HTTPException(409,'Báo cáo chưa được quản lý xếp hàng')
        if (row['version']!=body.version or body.digest!=out['digest'] or row['delivery_digest']!=body.digest
            or delivery.digest([target,row['content']])!=body.digest or delivery.digest(target)!=out['destination_hash']):
            raise HTTPException(409,'Sai phiên bản/digest/đích nhận đã duyệt')
        if out['state']=='sent': return {'state':'sent','replay':True,'report_id':str(body.report_id)}
        if out['state']!='queued' or row['state']!='approved':
            raise HTTPException(409,'Delivery đã claim hoặc cần đối soát; không retry tự động')
        parts = message_parts(row['content'],target)
        saved = db.execute('SELECT * FROM retail.delivery_parts WHERE report_id=%s AND version=%s ORDER BY part',(body.report_id,body.version)).fetchall()
        if len(parts)!=len(saved) or any(delivery.digest(p)!=s['payload_hash'] or s['state']!='pending' for p,s in zip(parts,saved)):
            raise HTTPException(409,'Delivery checkpoint không khớp')
        db.execute("UPDATE retail.delivery_outbox SET state='sending',claimed_at=now(),execution_id=%s WHERE report_id=%s AND version=%s",(body.execution_id,body.report_id,body.version))
        db.execute("UPDATE retail.reports SET state='sending' WHERE id=%s",(body.report_id,))
        record_audit(db,actor,'report_sending',detail=f'{body.report_id};v{body.version};n8n:{body.execution_id}')
    outcome,error,message_id = 'unknown','interrupted_sending',None
    for index,part in enumerate(parts):
        # Commit claim before each external side effect. Never resend a sending/unknown part.
        db.execute("UPDATE retail.delivery_parts SET state='sending' WHERE report_id=%s AND version=%s AND part=%s",(body.report_id,body.version,index))
        outcome,message_id,error = delivery.send(target,part)
        db.execute('UPDATE retail.delivery_parts SET state=%s,message_id=%s WHERE report_id=%s AND version=%s AND part=%s',
                   (outcome,message_id,body.report_id,body.version,index))
        if outcome!='sent': break
    with db.transaction():
        updated = db.execute("""UPDATE retail.delivery_outbox SET state=%s,error=%s,finished_at=now()
            WHERE report_id=%s AND version=%s AND state='sending' RETURNING report_id""",(outcome,error,body.report_id,body.version)).fetchone()
        if not updated: raise HTTPException(409,'Checkpoint cần đối soát')
        db.execute('UPDATE retail.reports SET state=%s,delivery_mode=%s,message_id=%s WHERE id=%s',(outcome,target[0],message_id,body.report_id))
        record_audit(db,actor,'report_'+outcome,detail=f'{body.report_id};v{body.version};{error or "ok"}')
    return {'state':outcome,'report_id':str(body.report_id),'version':body.version,'parts':len(parts)}
