<template>
  <view class="page">
    <view class="topbar">
      <view class="title">我的预约</view>
      <view class="subtitle">预约成功后可在此查看或取消</view>
    </view>

    <view class="tabs">
      <view
        class="tab"
        :class="{ active: currentTab === t.key }"
        v-for="t in tabs"
        :key="t.key"
        @tap="currentTab = t.key">
        {{ t.name }}<text class="tab-count" v-if="countFor(t.key)">{{ countFor(t.key) }}</text>
      </view>
    </view>

    <view class="list">
      <view
        class="appt-card card"
        v-for="a in filteredAppointments"
        :key="a.appointment_id"
        @tap="goDetail(a)">
        <view class="card-head">
          <text class="appt-id">{{ a.appointment_id }}</text>
          <view class="badges">
            <text class="pay-badge" v-if="a.appoint_status === '0' && a.pay_status === '0'">待支付</text>
            <text class="status-badge" :class="'status-' + a.appoint_status">{{ statusLabel(a.appoint_status) }}</text>
          </view>
        </view>
        <view class="appt-body">
          <view class="row"><text class="label">就诊人</text><text class="val">{{ patientName(a.patient_id) }}</text></view>
          <view class="row"><text class="label">科室医生</text><text class="val">{{ deptName(a.dept_id) }} · {{ doctorName(a.doctor_id) }}</text></view>
          <view class="row"><text class="label">就诊时间</text><text class="val">{{ a.visit_date }} {{ periodName(a.visit_period) }} {{ a.slot_time }}</text></view>
          <view class="row"><text class="label">就诊院区</text><text class="val">{{ campusName(a.campus_id) }}</text></view>
        </view>
        <view class="card-foot">
          <text class="fee">挂号费 ¥{{ a.reg_fee ? a.reg_fee.toFixed(2) : '0.00' }}</text>
          <text class="pay-link" v-if="a.appoint_status === '0' && a.pay_status === '0'" @tap.stop="goPay(a)">去支付 ›</text>
          <text class="detail-link" v-else>查看详情 ›</text>
        </view>
      </view>

      <view class="empty card" v-if="!filteredAppointments.length">
        <view class="empty-icon">▤</view>
        <view class="empty-text">{{ emptyText }}</view>
        <button class="primary-btn small" @tap="go('/pages/index/index')">去预约挂号</button>
      </view>
    </view>

    <view class="bottom-bar">
      <button class="ghost-btn" @tap="goHome">返回首页</button>
    </view>
  </view>
</template>

<script>
import { db } from '../../utils/db'
import store from '../../store'

export default {
  data() {
    return {
      currentTab: 'all',
      tabs: [
        { key: 'all', name: '全部' },
        { key: '0', name: '待就诊' },
        { key: '1', name: '已取消' },
        { key: '2', name: '已过期' }
      ]
    }
  },
  // 每次展示都从后端拉最新状态：别人的取消、后台超时释放、支付结果都能及时反映
  onShow() {
    store.refresh()
  },
  computed: {
    appointments() {
      return db().t_appointment.slice().sort((a, b) => {
        const ka = (a.visit_date || '') + (a.slot_time || '')
        const kb = (b.visit_date || '') + (b.slot_time || '')
        return kb.localeCompare(ka)
      })
    },
    filteredAppointments() {
      if (this.currentTab === 'all') return this.appointments
      return this.appointments.filter(a => a.appoint_status === this.currentTab)
    },
    emptyText() {
      return this.currentTab === 'all' ? '暂无预约记录' : '该状态下暂无预约'
    }
  },
  methods: {
    go(url) { uni.navigateTo({ url }) },
    goHome() { uni.reLaunch({ url: '/pages/index/index' }) },
    countFor(key) {
      return key === 'all' ? this.appointments.length : this.appointments.filter(a => a.appoint_status === key).length
    },
    statusLabel(s) { return { '0': '待就诊', '1': '已取消', '2': '已过期', '3': '已冻结' }[s] || '未知' },
    periodName(p) { return p === 'A' ? '上午' : p === 'P' ? '下午' : '夜间' },
    patientName(id) { const p = db().t_patient.find(x => x.patient_id === id); return p ? p.patient_name : '-' },
    deptName(id) { const d = db().t_department.find(x => x.dept_id === id); return d ? d.dept_name : '-' },
    doctorName(id) { const d = db().t_doctor.find(x => x.doctor_id === id); return d ? d.doctor_name : '-' },
    campusName(id) { const c = db().t_campus.find(x => x.campus_id === id); return c ? c.campus_name : '-' },
    goDetail(a) { uni.navigateTo({ url: '/pages/appointment-detail/appointment-detail?id=' + a.appointment_id }) },
    goPay(a) { uni.navigateTo({ url: '/pages/payment/payment?id=' + a.appointment_id }) }
  }
}
</script>

<style scoped>
.page { min-height: 100vh; background: #f4f7fa; padding-bottom: 140rpx; }
.topbar { background: linear-gradient(135deg, #1a6fb5, #4a97d0); padding: 48rpx 32rpx 56rpx; color: #fff; }
.title { font-size: 38rpx; font-weight: 700; }
.subtitle { font-size: 23rpx; opacity: 0.85; margin-top: 10rpx; }
.tabs { display: flex; background: #fff; margin: -24rpx 24rpx 0; border-radius: 14rpx; position: relative; z-index: 2; box-shadow: 0 4rpx 20rpx rgba(0,0,0,0.05); padding: 8rpx 0; }
.tab { flex: 1; text-align: center; padding: 20rpx 0; font-size: 25rpx; color: #6b7280; }
.tab.active { color: #1a6fb5; font-weight: 700; border-bottom: 4rpx solid #1a6fb5; }
.tab-count { font-size: 18rpx; background: #e15454; color: #fff; border-radius: 999rpx; padding: 2rpx 8rpx; margin-left: 6rpx; }
.list { padding: 8rpx 0; }
.card { background: #fff; border-radius: 16rpx; margin: 20rpx 24rpx; padding: 26rpx; box-shadow: 0 4rpx 20rpx rgba(26,111,181,0.05); }
.card-head { display: flex; justify-content: space-between; align-items: center; padding-bottom: 16rpx; border-bottom: 2rpx solid #f5f7f9; }
.appt-id { font-size: 22rpx; color: #9ca3af; }
.status-badge { font-size: 21rpx; padding: 6rpx 16rpx; border-radius: 999rpx; font-weight: 600; }
.status-0 { color: #1a6fb5; background: #eaf4fd; } .status-1 { color: #9ca3af; background: #f3f4f6; } .status-2 { color: #b7791f; background: #fff4e2; } .status-3 { color: #e15454; background: #fdeaea; }
.appt-body { padding: 16rpx 0; }
.row { display: flex; justify-content: space-between; padding: 8rpx 0; }
.label { font-size: 23rpx; color: #9ca3af; }
.val { font-size: 24rpx; color: #1f2937; font-weight: 600; text-align: right; }
.card-foot { display: flex; justify-content: space-between; align-items: center; padding-top: 16rpx; border-top: 2rpx solid #f5f7f9; }
.fee { font-size: 22rpx; color: #e15454; }
.detail-link { font-size: 23rpx; color: #1a6fb5; }
.pay-link { font-size: 23rpx; color: #e15454; font-weight: 600; }
.badges { display: flex; align-items: center; gap: 10rpx; }
.pay-badge { font-size: 20rpx; padding: 6rpx 14rpx; border-radius: 999rpx; background: #fdeaea; color: #c53030; font-weight: 600; }
.empty { text-align: center; padding: 60rpx 28rpx; }
.empty-icon { font-size: 72rpx; color: #d7e2ec; }
.empty-text { font-size: 25rpx; color: #9ca3af; margin: 16rpx 0 28rpx; }
.primary-btn.small { background: #1a6fb5; color: #fff; border: none; border-radius: 10rpx; padding: 16rpx 48rpx; font-size: 25rpx; }
.bottom-bar { position: fixed; left: 0; right: 0; bottom: 0; background: #fff; padding: 18rpx 24rpx calc(18rpx + env(safe-area-inset-bottom)); }
.ghost-btn { background: #fff; color: #1a6fb5; border: 2rpx solid #1a6fb5; border-radius: 12rpx; height: 80rpx; line-height: 76rpx; font-size: 28rpx; }
</style>
