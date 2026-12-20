<template>
  <view class="page">
    <view class="topbar">
      <view class="title">预约详情</view>
      <text class="status-badge" :class="'status-' + a.appoint_status" v-if="a.appointment_id">{{ statusLabel(a.appoint_status) }}</text>
    </view>

    <view class="card" v-if="a.appointment_id">
      <view class="section-title">预约信息</view>
      <view class="info-row"><text class="label">预约编号</text><text class="val code">{{ a.appointment_id }}</text></view>
      <view class="info-row"><text class="label">下单时间</text><text class="val">{{ fmt(a.appoint_time) }}</text></view>
      <view class="info-row"><text class="label">就诊人</text><text class="val">{{ patient.patient_name }} <text class="tag" v-if="patient.id_card_no">已实名</text></text></view>

      <view class="divider"></view>
      <view class="section-title">就诊信息</view>
      <view class="info-row"><text class="label">就诊院区</text><text class="val">{{ campus.campus_name }}</text></view>
      <view class="info-row"><text class="label">院区地址</text><text class="val sub">{{ campus.campus_addr }}</text></view>
      <view class="info-row"><text class="label">门诊科室</text><text class="val">{{ dept.dept_name }}</text></view>
      <view class="info-row"><text class="label">接诊医生</text><text class="val">{{ doctor.doctor_name }} · {{ doctor.title }}</text></view>
      <view class="info-row"><text class="label">就诊日期</text><text class="val">{{ a.visit_date }}</text></view>
      <view class="info-row"><text class="label">就诊时段</text><text class="val">{{ periodName(a.visit_period) }} {{ a.slot_time }}（第{{ a.slot_no }}号）</text></view>
      <view class="info-row"><text class="label">诊室</text><text class="val">{{ schedule.room_no }}</text></view>
      <view class="info-row"><text class="label">挂号费</text><text class="val fee">¥{{ a.reg_fee ? a.reg_fee.toFixed(2) : '0.00' }}</text></view>
      <view class="info-row"><text class="label">支付状态</text><text class="val" :class="{ fee: a.pay_status === '0' }">{{ payLabel(a.pay_status) }}</text></view>
      <view class="info-row" v-if="a.appoint_status === '0' && a.pay_status === '0'">
        <text class="label">剩余支付时间</text>
        <text class="val countdown" :class="{ expired }">{{ expired ? '已超时' : countdownText }}</text>
      </view>

      <view class="tip-box pay-tip" v-if="a.appoint_status === '0' && a.pay_status === '0' && !expired">
        该预约尚未支付，请在 <text class="hl">{{ countdownText }}</text> 内完成缴费，超时号源将被自动释放。
      </view>
      <view class="tip-box pay-tip expired-tip" v-if="a.appoint_status === '0' && a.pay_status === '0' && expired">
        支付已超时，号源将被自动释放，请重新预约。
      </view>
      <view class="tip-box" v-if="a.appoint_status === '0'">
        如需取消，请在就诊日前一天24:00前办理。取消后号源将实时释放，逾期不可线上取消。
      </view>
      <view class="tip-box cancel-tip" v-if="a.appoint_status === '1' && a.cancel_reason">
        已取消 · 原因：{{ a.cancel_reason }} · {{ fmt(a.cancel_time) }}
      </view>
    </view>

    <view class="bottom-bar" v-if="a.appointment_id">
      <button class="ghost-btn" @tap="go('/pages/appointments/appointments')">返回列表</button>
      <button class="primary-btn" v-if="a.appoint_status === '0' && a.pay_status === '0'" @tap="goPay">去支付 ¥{{ a.reg_fee }}</button>
      <button class="danger-btn" v-else-if="a.appoint_status === '0' && canCancel" @tap="openCancel">取消预约</button>
      <button class="disabled-btn" v-else-if="a.appoint_status === '0'">超过取消时限</button>
    </view>

    <!-- 自定义取消弹窗：状态由 Vue 控制，避免嵌套 uni.showModal 造成的弹窗残留 -->
    <view class="mask" v-if="showCancelModal" @tap="closeCancel">
      <view class="dialog" @tap.stop>
        <view class="dialog-title">取消预约</view>
        <view class="dialog-desc">确认取消该预约吗？取消后号源将释放给其他患者，此操作不可撤销。</view>
        <textarea
          class="reason-input"
          v-model="cancelReason"
          placeholder="请输入取消原因（选填）"
          maxlength="100" />
        <view class="dialog-actions">
          <button class="dialog-btn ghost" @tap="closeCancel">暂不取消</button>
          <button class="dialog-btn danger" :disabled="cancelling" @tap="doCancel">{{ cancelling ? '处理中…' : '确认取消' }}</button>
        </view>
      </view>
    </view>
  </view>
</template>

<script>
import { db } from '../../utils/db'
import store from '../../store'
import formatDateTime from '../../utils/format'

// 与后端兜底清理口径一致
const PAY_TIMEOUT_MINUTES = 15

export default {
  data() {
    return {
      id: '',
      showCancelModal: false,
      cancelReason: '',
      cancelling: false,
      now: Date.now(),
      timer: null,
      PAY_TIMEOUT_MINUTES
    }
  },
  computed: {
    a() { return db().t_appointment.find(x => x.appointment_id === this.id) || {} },
    schedule() { return db().t_schedule.find(s => s.schedule_id === this.a.schedule_id) || {} },
    patient() { return db().t_patient.find(p => p.patient_id === this.a.patient_id) || {} },
    campus() { return db().t_campus.find(c => c.campus_id === this.a.campus_id) || {} },
    dept() { return db().t_department.find(d => d.dept_id === this.a.dept_id) || {} },
    doctor() { return db().t_doctor.find(d => d.doctor_id === this.a.doctor_id) || {} },
    canCancel() { return !!this.a.visit_date && Date.now() < new Date(this.a.visit_date + 'T00:00:00').getTime() },
    /** 待支付单的剩余毫秒（下单时间 + 15 分钟） */
    remainMs() {
      const t = this.a.appoint_time
      if (!t) return 0
      const start = new Date(t).getTime()
      if (Number.isNaN(start)) return 0
      return start + PAY_TIMEOUT_MINUTES * 60 * 1000 - this.now
    },
    expired() {
      if (!this.a.appointment_id) return false
      if (this.a.pay_status !== '0') return false
      // 后端已作废（号源被释放）也算超时
      if (this.a.appoint_status === '1') return true
      return this.remainMs <= 0
    },
    countdownText() {
      const s = Math.max(0, Math.floor(this.remainMs / 1000))
      const m = Math.floor(s / 60)
      const sec = s % 60
      return `${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}`
    }
  },
  onLoad(options) { this.id = options.id || '' },
  // 详情页每次展示都刷新：可能已被后台超时释放、已支付或已被取消
  onShow() {
    store.refresh()
    this.startTimer()
  },
  onHide() { this.stopTimer() },
  onUnload() { this.stopTimer() },
  methods: {
    startTimer() {
      this.stopTimer()
      this.now = Date.now()
      this.timer = setInterval(() => {
        this.now = Date.now()
        // 超时瞬间再刷一次数据，拿到后端真实状态
        if (this.expired && this.a.pay_status === '0') {
          store.refresh()
        }
      }, 1000)
    },
    stopTimer() {
      if (this.timer) {
        clearInterval(this.timer)
        this.timer = null
      }
    },
    go(url) { uni.navigateTo({ url }) },
    fmt: formatDateTime,
    goPay() { uni.navigateTo({ url: '/pages/payment/payment?id=' + this.id }) },
    statusLabel(s) { return { '0': '待就诊', '1': '已取消', '2': '已过期', '3': '已冻结' }[s] || '未知' },
    payLabel(s) { return { '0': '待支付', '1': '已支付', '2': '已退费', '3': '无需支付' }[s] || '-' },
    periodName(p) { return p === 'A' ? '上午' : p === 'P' ? '下午' : '夜间' },

    openCancel() {
      this.cancelReason = ''
      this.cancelling = false
      this.showCancelModal = true
    },
    closeCancel() {
      if (this.cancelling) return
      this.showCancelModal = false
    },
    async doCancel() {
      if (this.cancelling) return
      this.cancelling = true
      try {
        const result = await store.cancelAppointment(this.id, (this.cancelReason || '').trim() || '患者主动取消')
        // 无论成败先关弹窗，杜绝弹窗残留导致的「看起来没取消成功」
        this.showCancelModal = false
        if (!result.ok) {
          uni.showModal({ title: '取消失败', content: result.message, showCancel: false })
          return
        }
        uni.showToast({ title: '预约已取消', icon: 'success' })
        setTimeout(() => uni.navigateBack(), 1000)
      } finally {
        this.cancelling = false
      }
    }
  }
}
</script>

<style scoped>
.page { min-height: 100vh; background: #f4f7fa; padding-bottom: 140rpx; }
.topbar { background: linear-gradient(135deg, #1a6fb5, #4a97d0); padding: 40rpx 32rpx 56rpx; color: #fff; display: flex; justify-content: space-between; align-items: center; }
.title { font-size: 34rpx; font-weight: 700; }
.status-badge { font-size: 21rpx; padding: 8rpx 18rpx; border-radius: 999rpx; font-weight: 600; }
.status-0 { color: #1a6fb5; background: #fff; } .status-1 { color: #6b7280; background: #e5e7eb; }
.card { background: #fff; border-radius: 16rpx; margin: -24rpx 24rpx 24rpx; padding: 32rpx 28rpx; position: relative; z-index: 2; box-shadow: 0 8rpx 30rpx rgba(0,0,0,0.06); }
.section-title { font-size: 28rpx; font-weight: 700; color: #1f2937; margin: 8rpx 0 12rpx; }
.info-row { display: flex; justify-content: space-between; align-items: flex-start; padding: 14rpx 0; border-bottom: 2rpx solid #f5f7f9; }
.info-row:last-child { border-bottom: none; }
.label { font-size: 23rpx; color: #9ca3af; flex-shrink: 0; }
.val { font-size: 24rpx; color: #1f2937; font-weight: 600; text-align: right; }
.val.sub { font-weight: 400; color: #6b7280; }
.val.code { color: #1a6fb5; font-size: 22rpx; }
.val.fee { color: #e15454; }
.tag { font-size: 18rpx; color: #17a673; background: #e8f7f0; padding: 2rpx 8rpx; border-radius: 6rpx; margin-left: 8rpx; }
.divider { height: 2rpx; background: #edf1f5; margin: 24rpx 0; }
.tip-box { background: #fff8e8; color: #b7791f; font-size: 22rpx; line-height: 1.6; padding: 20rpx; border-radius: 10rpx; margin-top: 24rpx; }
.tip-box.cancel-tip { background: #f3f4f6; color: #6b7280; }
.tip-box.pay-tip { background: #fdeaea; color: #c53030; font-weight: 600; }
.tip-box.pay-tip.expired-tip { background: #f3f4f6; color: #6b7280; }
.tip-box .hl { color: #e15454; font-family: monospace; font-size: 26rpx; }
.val.countdown { color: #e15454; font-family: monospace; font-size: 26rpx; }
.val.countdown.expired { color: #9ca3af; }
.primary-btn { flex: 1; background: #1a6fb5; color: #fff; border: none; border-radius: 12rpx; height: 84rpx; line-height: 84rpx; font-size: 28rpx; font-weight: 600; }
.bottom-bar { position: fixed; left: 0; right: 0; bottom: 0; background: #fff; padding: 20rpx 24rpx calc(20rpx + env(safe-area-inset-bottom)); display: flex; gap: 20rpx; z-index: 10; }
.ghost-btn { flex: 1; background: #fff; color: #1a6fb5; border: 2rpx solid #1a6fb5; border-radius: 12rpx; height: 84rpx; line-height: 80rpx; font-size: 27rpx; }
.danger-btn { flex: 1; background: #fff; color: #e15454; border: 2rpx solid #e15454; border-radius: 12rpx; height: 84rpx; line-height: 80rpx; font-size: 27rpx; }
.disabled-btn { flex: 1; background: #f3f4f6; color: #9ca3af; border: none; border-radius: 12rpx; height: 84rpx; line-height: 84rpx; font-size: 25rpx; }

/* 自定义取消弹窗 */
.mask { position: fixed; left: 0; right: 0; top: 0; bottom: 0; background: rgba(0,0,0,0.45); display: flex; align-items: center; justify-content: center; z-index: 100; padding: 40rpx; }
.dialog { width: 100%; max-width: 640rpx; background: #fff; border-radius: 20rpx; padding: 40rpx 36rpx 32rpx; box-shadow: 0 20rpx 60rpx rgba(0,0,0,0.15); }
.dialog-title { font-size: 32rpx; font-weight: 700; color: #1f2937; text-align: center; margin-bottom: 20rpx; }
.dialog-desc { font-size: 25rpx; color: #6b7280; line-height: 1.7; margin-bottom: 28rpx; }
.reason-input { width: 100%; box-sizing: border-box; min-height: 140rpx; padding: 20rpx; font-size: 25rpx; color: #1f2937; background: #f7f9fc; border: 2rpx solid #e5eaf0; border-radius: 12rpx; }
.dialog-actions { display: flex; gap: 20rpx; margin-top: 32rpx; }
.dialog-btn { flex: 1; height: 84rpx; line-height: 80rpx; font-size: 27rpx; border-radius: 12rpx; text-align: center; }
.dialog-btn.ghost { background: #fff; color: #6b7280; border: 2rpx solid #dfe4ea; }
.dialog-btn.danger { background: #e15454; color: #fff; border: 2rpx solid #e15454; }
.dialog-btn.danger[disabled] { opacity: 0.6; }
</style>
