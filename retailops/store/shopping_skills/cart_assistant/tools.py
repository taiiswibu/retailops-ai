"""Cart preparation is read-only. Actual cart mutation remains customer UI."""


def eligible(row):
    return bool(row['can_order'])


def confirmation(quantity):
    return (f"Mình tìm được các lựa chọn dưới đây. Bấm Thêm {quantity} vào giỏ "
            "ở đúng sản phẩm bạn muốn; giỏ sẽ kiểm lại giá và tồn. Chưa tạo đơn hoặc thu tiền.")
