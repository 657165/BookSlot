"""验证详情页倒计时计算逻辑（复用与前端一致的算法）。"""
from datetime import datetime, timedelta, timezone

PAY_TIMEOUT_MINUTES = 15


def calc_countdown(appoint_time_iso, now=None, pay_status="0", appoint_status="0"):
    """复刻 appointment-detail.vue 的 remainMs / expired / countdownText 逻辑。"""
    now = now or datetime.now(timezone.utc)
    try:
        start = datetime.fromisoformat(appoint_time_iso.replace("Z", "+00:00"))
    except ValueError:
        return None, None

    remain_ms = start + timedelta(minutes=PAY_TIMEOUT_MINUTES) - now
    if pay_status != "0":
        expired = False
    elif appoint_status == "1":
        expired = True
    else:
        expired = remain_ms.total_seconds() <= 0

    if expired:
        return True, "00:00"
    s = max(0, int(remain_ms.total_seconds()))
    return False, f"{s // 60:02d}:{s % 60:02d}"


def iso(dt):
    return dt.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


fails = []


def check(label, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + label + (f"  {extra}" if extra else ""))
    if not cond:
        fails.append(label)


now = datetime.now(timezone.utc)

# 1. 刚下单 → 15:00
expired, text = calc_countdown(iso(now), now)
check("刚下单显示 15:00", not expired and text == "14:59", text)

# 2. 下单 5 分钟后 → 约 10:00
expired, text = calc_countdown(iso(now - timedelta(minutes=5)), now)
check("下单 5 分钟后约剩 10 分钟", not expired and text.startswith("09:59"), text)

# 3. 下单 14 分 30 秒 → 剩约 30 秒
expired, text = calc_countdown(iso(now - timedelta(seconds=870)), now)
check("剩约 30 秒", not expired and text in ("00:29", "00:30"), text)

# 4. 下单 15 分 1 秒 → 已超时
expired, text = calc_countdown(iso(now - timedelta(seconds=901)), now)
check("超时 1 秒 → expired", expired and text == "00:00", f"{expired} {text}")

# 5. 下单 20 分钟 → 已超时
expired, text = calc_countdown(iso(now - timedelta(minutes=20)), now)
check("超时 20 分钟 → expired", expired, text)

# 6. 已支付 → 不显示超时
expired, _ = calc_countdown(iso(now - timedelta(minutes=20)), now, pay_status="1")
check("已支付不算超时", not expired)

# 7. 后端已作废（appoint_status=1）→ 视为超时
expired, _ = calc_countdown(iso(now), now, appoint_status="1")
check("后端已作废视为超时", expired)

# 8. 时间格式异常 → 不崩溃
expired, text = calc_countdown("bad-time", now)
check("非法时间不崩溃", expired is None, f"{expired} {text}")

print()
if fails:
    print(f"共 {len(fails)} 项失败")
    raise SystemExit(1)
print("COUNTDOWN LOGIC ALL PASSED")
