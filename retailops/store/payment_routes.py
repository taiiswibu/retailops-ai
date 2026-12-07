"""Transactional cash receipts and verified sandbox notifications."""
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4
import re

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field
from psycopg.errors import UniqueViolation

from retailops.commerce.auth import DB, Input
from retailops.store.catalog import Staff, record_audit
from retailops.store.checkout import detail, event
from retailops.store.operations import Customer, WRITE
from retailops.store.payment import configured_provider, environment, VnpaySandbox, VN

router = APIRouter(prefix='/api/v1/store', tags=['payments'])


def lock_order(db, order_id, customer_id=None):
    row = db.execute('SELECT *,expires_at<=now() overdue FROM retail.orders WHERE id=%s AND (%s::uuid IS NULL OR customer_id=%s) FOR UPDATE',
                     (order_id, customer_id, customer_id)).fetchone()
    if not row:
        raise HTTPException(404, 'Không tìm thấy đơn')
    return row


def total(row):
    if row['shipping_fee_vnd'] is None or not row['fee_accepted']:
        raise HTTPException(409, 'Cần báo phí và khách chấp nhận trước khi thanh toán')
    return row['total_vnd'] + row['shipping_fee_vnd']


class CashReceipt(Input):
    key: UUID
    version: int = Field(ge=1)
    amount_vnd: int = Field(strict=True,gt=0,le=9999999999)
    reference: str = Field(min_length=3,max_length=100,pattern=r'^[A-Za-z0-9][A-Za-z0-9._/-]+$')
    evidence: str = Field(min_length=3,max_length=240,pattern=r'.*\S.*')


@router.post('/staff/payments/orders/{order_id}/cod')
def collect_cod(order_id: UUID, body: CashReceipt, db: DB, role: Staff):
    try:
        with db.transaction():
            row = lock_order(db, order_id)
            prior = db.execute('SELECT * FROM retail.payment_receipts WHERE request_key=%s',(body.key,)).fetchone()
            if prior:
                if (prior['order_id'],prior['actor'],prior['amount_vnd'],prior['reference'],prior['evidence'],prior['order_version']) != (order_id,role,body.amount_vnd,body.reference,body.evidence,body.version):
                    raise HTTPException(409, 'Khóa thu tiền đã dùng cho yêu cầu khác')
                return detail(db, order_id)
            if row['payment_method'] != 'cod' or row['payment_state'] == 'paid' or row['version'] != body.version:
                raise HTTPException(409, 'Phương thức/phiên bản đã thay đổi hoặc đã thu tiền')
            if row['order_state'] not in ('shipping','completed') or row['status'] != 'confirmed':
                raise HTTPException(409, 'Chỉ ghi nhận COD khi đã bàn giao hoặc hoàn thành')
            if body.amount_vnd != total(row):
                raise HTTPException(409, 'Số tiền phải khớp tổng đơn gồm phí giao')
            db.execute('''INSERT INTO retail.payment_receipts(order_id,request_key,method,amount_vnd,reference,actor,evidence,order_version)
                          VALUES (%s,%s,'cod',%s,%s,%s,%s,%s)''',
                       (order_id,body.key,body.amount_vnd,body.reference,role,body.evidence,body.version))
            db.execute("UPDATE retail.orders SET payment_state='paid',version=version+1 WHERE id=%s",(order_id,))
            event(db,order_id,'paid',role,'COD '+body.reference+'; '+body.evidence)
    except UniqueViolation:
        raise HTTPException(409, 'Chứng từ hoặc đơn đã được ghi nhận thu tiền') from None
    return detail(db, order_id)


@router.get('/staff/payments/summary')
def payment_summary(db: DB, role: Staff):
    values = db.execute('''SELECT
      (SELECT coalesce(sum(amount_vnd),0) FROM retail.payment_receipts) collected_vnd,
      coalesce(sum(total_vnd+shipping_fee_vnd) FILTER (WHERE payment_state<>'paid' AND order_state NOT IN ('cancelled','expired') AND fee_accepted),0) outstanding_vnd,
      count(*) FILTER (WHERE payment_state<>'paid' AND order_state NOT IN ('cancelled','expired') AND NOT fee_accepted) awaiting_fee_orders,
      (SELECT count(*) FROM retail.payment_receipts WHERE review_required) review_required
      FROM retail.orders''').fetchone()
    return {**values,'environment':environment(),'currency':'VND','as_of':datetime.now(timezone.utc),
            'scope':'Toàn bộ đơn trong database hiện tại; đơn hủy/hết hạn không tính phải thu; chờ phí đếm riêng'}


@router.get('/payments/options')
def options():
    return {'cod':True,'vnpay_sandbox':isinstance(configured_provider(),VnpaySandbox),'environment':environment()}


@router.post('/orders/{order_id}/payment',dependencies=WRITE)
def create_payment(order_id: UUID, request: Request, db: DB, account: Customer):
    with db.transaction():
        row = lock_order(db,order_id,account['id'])
        provider = configured_provider()
        if not isinstance(provider,VnpaySandbox):
            return provider.create_payment(order_id,0,'')
        if row['payment_method'] != 'vnpay' or row['payment_state'] == 'paid' or row['order_state'] in ('cancelled','expired','completed') or (row['status']=='reserved' and row['overdue']):
            raise HTTPException(409,'Đơn không còn được tạo thanh toán VNPAY')
        attempt = db.execute('SELECT * FROM retail.payment_attempts WHERE order_id=%s',(order_id,)).fetchone()
        if attempt:
            if attempt['state'] != 'pending' or attempt['expires_at'] <= datetime.now(timezone.utc):
                raise HTTPException(409,'Giao dịch đã kết thúc; cần đối soát, không tạo lần thu mới')
            return {'payment_url':attempt['payment_url'],'attempt_id':attempt['id'],'environment':environment()}
        provider.created_at = datetime.now(VN)
        provider.expires_at = min(provider.created_at+timedelta(minutes=15),row['expires_at']) if row['status']=='reserved' else provider.created_at+timedelta(minutes=15)
        provider.ip = request.client.host if request.client else '127.0.0.1'
        attempt_id = uuid4()
        amount = total(row)
        url = provider.create_payment(attempt_id,amount,provider.return_url)
        db.execute('''INSERT INTO retail.payment_attempts(id,order_id,amount_vnd,merchant,environment,created_code,expires_at,payment_url)
                      VALUES (%s,%s,%s,%s,%s,%s,%s,%s)''',
                   (attempt_id,order_id,amount,provider.merchant,environment(),provider.created_at.strftime('%Y%m%d%H%M%S'),provider.expires_at,url))
        db.execute("UPDATE retail.orders SET payment_state='pending',version=version+1 WHERE id=%s",(order_id,))
        event(db,order_id,'pending','customer:'+str(account['id']),'VNPAY Sandbox attempt '+attempt_id.hex)
        return {'payment_url':url,'attempt_id':attempt_id,'environment':environment()}


def query_payload(request):
    if len(request.url.query)>8000 or any(len(request.query_params.getlist(k))!=1 for k in request.query_params):
        raise HTTPException(400,'Tham số callback lặp hoặc quá dài')
    return dict(request.query_params)


def apply_result(db, payload, source, actor):
    try:
        aid = UUID(payload.get('vnp_TxnRef',''))
    except (ValueError,TypeError):
        return '01'
    attempt = db.execute('SELECT * FROM retail.payment_attempts WHERE id=%s',(aid,)).fetchone()
    if not attempt or attempt['environment'] != environment():
        return '01'
    row = lock_order(db,attempt['order_id'])
    attempt = db.execute('SELECT * FROM retail.payment_attempts WHERE id=%s FOR UPDATE',(aid,)).fetchone()
    amount = str(payload.get('vnp_Amount',''))
    if payload.get('vnp_TmnCode') != attempt['merchant'] or not re.fullmatch(r'[0-9]{1,12}',amount) or int(amount) != attempt['amount_vnd']*100 or total(row) != attempt['amount_vnd']:
        check(db,row['id'],source,'amount_or_merchant_mismatch',actor)
        return '04'
    paid = payload.get('vnp_ResponseCode')=='00' and payload.get('vnp_TransactionStatus')=='00'
    if source=='querydr':
        paid = payload.get('vnp_TransactionStatus')=='00'
    txn = str(payload.get('vnp_TransactionNo',''))
    if paid and (not re.fullmatch(r'[0-9]{1,15}',txn) or int(txn)==0):
        check(db,row['id'],source,'invalid_transaction',actor)
        return '99'
    prior = db.execute('SELECT * FROM retail.payment_receipts WHERE order_id=%s',(row['id'],)).fetchone()
    if prior:
        same = paid and prior['method']=='vnpay' and prior['reference']==txn
        check(db,row['id'],source,'duplicate' if same else 'conflicting_terminal_result',actor)
        return '02' if same else '99'
    if not paid:
        state = 'failed' if source=='ipn' or payload.get('vnp_TransactionStatus') in ('02','03','04','05','06','07','09') else 'pending'
        if attempt['state'] != state:
            db.execute('UPDATE retail.payment_attempts SET state=%s WHERE id=%s',(state,aid))
            db.execute('UPDATE retail.orders SET payment_state=%s,version=version+1 WHERE id=%s',(state,row['id']))
        check(db,row['id'],source,state,actor)
        return '00'
    late = row['order_state'] in ('cancelled','expired') or (row['status']=='reserved' and row['overdue']) or attempt['expires_at']<=datetime.now(timezone.utc)
    db.execute('''INSERT INTO retail.payment_receipts(order_id,request_key,method,amount_vnd,reference,actor,evidence,order_version,review_required)
                  VALUES (%s,%s,'vnpay',%s,%s,%s,%s,%s,%s)''',
               (row['id'],aid,attempt['amount_vnd'],txn,actor,'VNPAY Sandbox verified '+source,row['version'],late))
    db.execute("UPDATE retail.payment_attempts SET state='paid' WHERE id=%s",(aid,))
    db.execute("UPDATE retail.orders SET payment_state='paid',version=version+1 WHERE id=%s",(row['id'],))
    event(db,row['id'],'paid',actor,'VNPAY Sandbox '+txn+('; late: cần đối soát/hoàn tiền thủ công' if late else ''))
    check(db,row['id'],source,'paid_review_required' if late else 'paid',actor)
    return '00'


def check(db,order_id,source,result,actor):
    db.execute('INSERT INTO retail.payment_checks(order_id,source,result,actor) VALUES (%s,%s,%s,%s)',(order_id,source,result,actor))
    record_audit(db,actor,'payment_'+result,detail=str(order_id)+';'+source)


@router.get('/payments/vnpay/ipn')
def ipn(request: Request,db: DB):
    try:
        payload = configured_provider().verify_notification(query_payload(request))
    except HTTPException as error:
        if error.status_code==503:
            raise
        return {'RspCode':'97','Message':'Invalid signature or parameters'}
    try:
        with db.transaction():
            code = apply_result(db,payload,'ipn','provider:vnpay-sandbox')
    except UniqueViolation:
        code = '99'
    return {'RspCode':code,'Message':{'00':'Confirm Success','01':'Order not found','02':'Order already confirmed','04':'Invalid amount','99':'Review required'}[code]}


@router.get('/payments/vnpay/return')
def browser_return(request: Request):
    configured_provider().verify_notification(query_payload(request))
    return {'verified_return':True,'settled':False,'message':'Đã trở về từ VNPAY Sandbox. Mở Đơn của tôi; chỉ IPN hoặc đối soát backend xác nhận thu tiền.'}


@router.post('/staff/payments/orders/{order_id}/reconcile')
def reconcile(order_id: UUID,db: DB,role: Staff):
    provider = configured_provider()
    if not isinstance(provider,VnpaySandbox):
        raise HTTPException(503,'VNPAY Sandbox chưa cấu hình merchant')
    attempt = db.execute('SELECT * FROM retail.payment_attempts WHERE order_id=%s',(order_id,)).fetchone()
    if not attempt:
        raise HTTPException(404,'Chưa có giao dịch VNPAY')
    try:
        result = provider.query(attempt)
    except HTTPException:
        with db.transaction():
            check(db,order_id,'querydr','unverified_or_unavailable',role)
        raise
    try:
        with db.transaction():
            code = apply_result(db,result,'querydr',role)
    except UniqueViolation:
        raise HTTPException(409,'Mã giao dịch đã gắn đơn khác; cần kiểm tra') from None
    if code not in ('00','02'):
        raise HTTPException(409,'Kết quả đối soát không khớp; không ghi nhận tiền')
    return detail(db,order_id)
