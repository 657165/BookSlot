<template>
  <view class="pay-page">
    <view class="topbar">
      <view class="title">支付挂号费</view>
      <view class="subtitle">请选择支付方式完成支付</view>
    </view>

    <view class="amount-card card">
      <view class="amount-label">待支付金额</view>
      <view class="amount">¥{{ amount }}</view>
      <view class="appt-no">预约编号 {{ appointmentId }}</view>
      <view class="info" v-if="appointment.visit_date">
        {{ appointment.visit_date }} · {{ periodName }} · 第{{ appointment.slot_no }}号
      </view>
      <!-- 倒计时：超时后号源被释放，禁止支付 -->
      <view class="countdown" :class="{ expired: expired }" v-if="appointment.appointment_id">
        <text v-if="!expired">支付剩余时间 <text class="cd-time">{{ countdownText }}</text></text>
        <text v-else>支付已超时，号源已释放</text>
      </view>
    </view>

    <view class="card methods">
      <view class="methods-title">选择支付方式</view>

      <view class="method" :class="{ active: channel === '1' }" @tap="channel = '1'">
        <view class="method-icon wechat">微</view>
        <view class="method-body">
          <view class="method-name">微信支付</view>
          <view class="method-desc">推荐使用微信扫码支付</view>
        </view>
        <view class="radio" :class="{ checked: channel === '1' }">{{ channel === '1' ? '✓' : '' }}</view>
      </view>

      <view class="method" :class="{ active: channel === '2' }" @tap="channel = '2'">
        <view class="method-icon alipay">支</view>
        <view class="method-body">
          <view class="method-name">支付宝</view>
          <view class="method-desc">支持花呗、余额宝付款</view>
        </view>
        <view class="radio" :class="{ checked: channel === '2' }">{{ channel === '2' ? '✓' : '' }}</view>
      </view>
    </view>

    <view class="tip card">
      <text>请在 15 分钟内完成支付，超时号源将自动释放。支付成功后可在「我的预约」查看。</text>
      <view class="cancel-entry" v-if="canCancel" @tap="cancelPay">
        <text>不打算支付了？取消本次预约，释放号源</text>
        <text class="cancel-arrow">›</text>
      </view>
    </view>

    <view class="bottom-bar">
      <button class="ghost-btn" @tap="goBack">稍后支付</button>
      <button class="primary-btn" :disabled="paying || expired || paid" @tap="doPay">
        {{ expired ? '支付已超时' : paid ? '已完成支付' : (paying ? '支付中…' : '确认支付 ¥' + amount) }}
      </button>
    </view>

    <!-- 超时弹层：告知号源已释放 -->
    <view class="mask" v-if="showTimeout && !cancelled">
      <view class="success-box">
        <view class="timeout-icon">!</view>
        <view class="success-title">支付超时</view>
        <view class="timeout-desc">
          超过 {{ PAY_TIMEOUT_MINUTES }} 分钟未完成支付，号源已自动释放，请重新预约。
        </view>
        <button class="primary-btn" @tap="goRepick">重新预约</button>
      </view>
    </view>

    <!-- 主动取消弹层：号源已释放，未发生扣费 -->
    <view class="mask" v-if="cancelled">
      <view class="success-box">
        <view class="cancel-icon">✓</view>
        <view class="success-title">已取消支付</view>
        <view class="timeout-desc">
          本次预约已取消，号源已释放给其他患者；尚未支付，不会产生任何费用。
        </view>
        <button class="primary-btn" @tap="goAppointments">查看我的预约</button>
      </view>
    </view>

    <!-- 支付成功弹层 -->
    <view class="mask" v-if="showSuccess">
      <view class="success-box">
        <view class="success-icon">✓</view>
        <view class="success-title">支付成功</view>
        <view class="success-amount">¥{{ amount }}</view>
        <view class="success-channel">{{ channelName }}支付</view>
        <button class="primary-btn" @tap="goSuccess">查看预约详情</button>
      </view>
    </view>
  </view>
</template>

<script>
import { db } from '../../utils/db'
import store from '../../store'

// 与后端 PACH/超时口径保持一致
const PAY_TIMEOUT_MINUTES = 15

export default {
  data() {
    return {
      id: '',
      channel: '1',
      paying: false,
      cancelling: false,
      cancelled: false,
      showSuccess: false,
      showTimeout: false,
      now: Date.now(),
      timer: null,
      PAY_TIMEOUT_MINUTES
    }
  },
  computed: {
    appointment() {
      return db().t_appointment.find(a => a.appointment_id === this.id) || {}
    },
    amount() {
      const fee = Number(this.appointment.reg_fee || 0)
      return fee.toFixed(2)
    },
    periodName() {
      const p = this.appointment.visit_period
      return p === 'A' ? '上午' : p === 'P' ? '下午' : '夜间'
    },
    channelName() {
      return this.channel === '1' ? '微信' : '支付宝'
    },
    paid() {
      return this.appointment.pay_status === '1' || this.appointment.pay_status === '2'
    },
    /** 仅待支付且未超时可主动取消（放弃号源） */
    canCancel() {
      const a = this.appointment
      return !!a.appointment_id && a.appoint_status === '0' && a.pay_status === '0'
        && !this.paid && !this.expired && !this.cancelled
    },
    /** 剩余毫秒：基于下单时间 + 15 分钟 */
    remainMs() {
      const t = this.appointment.appoint_time
      if (!t) return 0
      const start = new Date(t).getTime()
      if (Number.isNaN(start)) return 0
      return start + PAY_TIMEOUT_MINUTES * 60 * 1000 - this.now
    },
    expired() {
      if (!this.appointment.appointment_id) return false
      if (this.paid) return false
      // 后端已作废（超时释放）也算过期
      if (this.appointment.appoint_status === '1') return true
      return this.remainMs <= 0
    },
    countdownText() {
      const s = Math.max(0, Math.floor(this.remainMs / 1000))
      const m = Math.floor(s / 60)
      const sec = s % 60
      return `${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}`
    }
  },
  onLoad(options) {
    this.id = options.id || ''
    if (!this.id) {
      uni.showToast({ title: '缺少预约编号', icon: 'none' })
      setTimeout(() => uni.navigateBack(), 900)
    }
  },
  onShow() {
    // 回到本页时同步一次最新状态（可能已被后台超时释放）
    store.refresh()
    this.tick()
  },
  onHide() { this.clearTimer() },
  onUnload() { this.clearTimer() },
  methods: {
    tick() {
      this.now = Date.now()
      if (this.expired && !this.paid) {
        this.showTimeout = true
        this.clearTimer()
      }
    },
    startTimer() {
      this.clearTimer()
      this.timer = setInterval(() => this.tick(), 1000)
    },
    clearTimer() {
      if (this.timer) {
        clearInterval(this.timer)
        this.timer = null
      }
    },
    goBack() {
      uni.showModal({
        title: '稍后支付',
        content: `未支付的预约将在 ${PAY_TIMEOUT_MINUTES} 分钟后自动释放，确认离开？`,
        success: (r) => { if (r.confirm) uni.navigateBack() }
      })
    },
    goRepick() {
      this.showTimeout = false
      uni.reLaunch({ url: '/pages/index/index' })
    },
    cancelPay() {
      if (!this.canCancel || this.cancelling) return
      uni.showModal({
        title: '取消支付',
        content: '取消后本次预约将作废，号源立即释放给其他患者；尚未支付，不会产生任何费用。确认取消？',
        confirmText: '取消预约',
        cancelText: '继续支付',
        confirmColor: '#e15454',
        success: (r) => { if (r.confirm) this.doCancelPay() }
      })
    },
    async doCancelPay() {
      if (this.cancelling || !this.canCancel) return
      this.cancelling = true
      this.clearTimer()
      try {
        const res = await store.cancelAppointment(this.id, '待支付主动取消（放弃号源）')
        if (!res.ok) {
          if (res.code === 'STATUS' || res.code === 'TIMEOUT') {
            // 可能已被超时清理或已取消：同步状态后按最新状态展示
            await store.refresh()
            this.tick()
          } else {
            this.startTimer()
          }
          uni.showModal({ title: '取消失败', content: res.message || '请稍后重试', showCancel: false })
          return
        }
        this.showTimeout = false
        this.cancelled = true
      } finally {
        this.cancelling = false
      }
    },
    goAppointments() {
      this.cancelled = false
      uni.reLaunch({ url: '/pages/appointments/appointments' })
    },
    async doPay() {
      if (this.paying || this.expired || this.paid) return
      this.paying = true
      try {
        const res = await store.payAppointment(this.id, this.channel)
        if (!res.ok) {
          // 超时类错误：号源已释放，给明确提示而非泛化失败
          if (res.code === 'PAY_TIMEOUT' || res.code === 'TIMEOUT' || res.code === 'STATUS') {
            this.showTimeout = true
            await store.refresh()
            return
          }
          uni.showModal({ title: '支付失败', content: res.message, showCancel: false })
          return
        }
        this.clearTimer()
        this.showSuccess = true
      } finally {
        this.paying = false
      }
    },
    goSuccess() {
      this.showSuccess = false
      uni.redirectTo({ url: '/pages/success/success?id=' + this.id })
    }
  },
  mounted() {
    this.startTimer()
  }
}
</script>

<style scoped>
.pay-page { min-height: 100vh; background: #f4f7fa; padding-bottom: 150rpx; }
.topbar { background: linear-gradient(135deg, #1a6fb5, #4a97d0); padding: 48rpx 32rpx 64rpx; color: #fff; }
.title { font-size: 38rpx; font-weight: 700; }
.subtitle { font-size: 23rpx; opacity: 0.85; margin-top: 10rpx; }
.card { background: #fff; border-radius: 16rpx; margin: 20rpx 24rpx; padding: 28rpx; box-shadow: 0 4rpx 20rpx rgba(26,111,181,0.05); }
.amount-card { margin-top: -24rpx; position: relative; z-index: 2; text-align: center; padding: 40rpx 28rpx; }
.amount-label { font-size: 23rpx; color: #9ca3af; }
.amount { font-size: 68rpx; font-weight: 700; color: #e15454; margin: 12rpx 0; }
.appt-no { font-size: 22rpx; color: #9ca3af; }
.info { font-size: 24rpx; color: #4b5563; margin-top: 14rpx; }
.methods-title { font-size: 27rpx; font-weight: 700; color: #1f2937; margin-bottom: 20rpx; }
.method { display: flex; align-items: center; border: 2rpx solid #e8edf2; border-radius: 12rpx; padding: 24rpx; margin-bottom: 16rpx; }
.method.active { border-color: #1a6fb5; background: #f2f8fd; }
.method-icon { width: 72rpx; height: 72rpx; border-radius: 16rpx; color: #fff; font-size: 30rpx; font-weight: 700; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.method-icon.wechat { background: #07c160; }
.method-icon.alipay { background: #1677ff; }
.method-body { flex: 1; margin-left: 20rpx; }
.method-name { font-size: 28rpx; font-weight: 600; color: #1f2937; }
.method-desc { font-size: 21rpx; color: #9ca3af; margin-top: 6rpx; }
.radio { width: 36rpx; height: 36rpx; border: 2rpx solid #cbd5e1; border-radius: 50%; display: flex; align-items: center; justify-content: center; color: #fff; font-size: 22rpx; }
.radio.checked { background: #1a6fb5; border-color: #1a6fb5; }
.tip { font-size: 21rpx; color: #b7791f; background: #fff8e8; line-height: 1.6; padding: 20rpx; }
.bottom-bar { position: fixed; left: 0; right: 0; bottom: 0; background: #fff; padding: 20rpx 24rpx calc(20rpx + env(safe-area-inset-bottom)); display: flex; gap: 20rpx; }
.ghost-btn { flex: 1; background: #fff; color: #6b7280; border: 2rpx solid #dfe4ea; border-radius: 12rpx; height: 84rpx; line-height: 80rpx; font-size: 27rpx; }
.primary-btn { flex: 2; background: #1a6fb5; color: #fff; border-radius: 12rpx; height: 84rpx; line-height: 84rpx; font-size: 28rpx; font-weight: 600; border: none; }
.primary-btn[disabled] { opacity: 0.6; }
.mask { position: fixed; inset: 0; background: rgba(0,0,0,0.45); display: flex; align-items: center; justify-content: center; z-index: 100; padding: 40rpx; }
.success-box { width: 100%; max-width: 560rpx; background: #fff; border-radius: 20rpx; padding: 48rpx 36rpx 36rpx; text-align: center; }
.success-icon { width: 100rpx; height: 100rpx; line-height: 100rpx; margin: 0 auto 24rpx; border-radius: 50%; background: #e8f7f0; color: #17a673; font-size: 52rpx; font-weight: 700; }
.success-title { font-size: 32rpx; font-weight: 700; color: #1f2937; }
.success-amount { font-size: 52rpx; font-weight: 700; color: #e15454; margin: 16rpx 0 8rpx; }
.success-channel { font-size: 23rpx; color: #9ca3af; margin-bottom: 32rpx; }
.success-box .primary-btn { width: 100%; }
.countdown { margin-top: 20rpx; font-size: 23rpx; color: #d48806; background: #fff8e8; border-radius: 10rpx; padding: 14rpx; }
.countdown.expired { color: #c53030; background: #fdeaea; font-weight: 600; }
.cd-time { font-size: 28rpx; font-weight: 700; font-family: monospace; color: #e15454; margin-left: 8rpx; }
.timeout-icon { width: 100rpx; height: 100rpx; line-height: 100rpx; margin: 0 auto 24rpx; border-radius: 50%; background: #fdeaea; color: #c53030; font-size: 52rpx; font-weight: 700; }
.cancel-icon { width: 100rpx; height: 100rpx; line-height: 100rpx; margin: 0 auto 24rpx; border-radius: 50%; background: #eef2f6; color: #6b7280; font-size: 52rpx; font-weight: 700; }
.cancel-entry { display: flex; align-items: center; justify-content: space-between; margin-top: 18rpx; padding-top: 18rpx; border-top: 2rpx solid #f3e2bf; color: #c53030; font-size: 23rpx; font-weight: 600; }
.cancel-arrow { font-size: 30rpx; line-height: 1; margin-left: 12rpx; }
.timeout-desc { font-size: 25rpx; color: #6b7280; line-height: 1.7; margin: 16rpx 0 32rpx; }
</style>
