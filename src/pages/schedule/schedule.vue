<template>
  <view class="page">
    <view class="stepbar">
      <view class="step active"><text class="num">1</text>院区</view>
      <view class="line"></view>
      <view class="step active"><text class="num">2</text>科室</view>
      <view class="line"></view>
      <view class="step active"><text class="num">3</text>医生</view>
      <view class="line"></view>
      <view class="step active"><text class="num">4</text>时段</view>
    </view>

    <view class="doctor-brief card">
      <view class="avatar">{{ doctor.doctor_name ? doctor.doctor_name.slice(0,1) : '医' }}</view>
      <view class="brief-main">
        <view class="brief-name">{{ doctor.doctor_name }} <text class="brief-title">{{ doctor.title }}</text></view>
        <view class="brief-skill">{{ doctor.skill }}</view>
      </view>
      <view class="brief-fee">¥{{ doctor.fee ? doctor.fee.toFixed(2) : '0.00' }}</view>
    </view>

    <view class="date-section">
      <view class="section-title">选择就诊日期 <text class="hint">（提前14天放号）</text></view>
      <scroll-view class="date-scroll" scroll-x>
        <view class="date-list">
          <view
            class="date-item"
            :class="{ selected: selectedDate === d.key, disabled: !d.has }"
            v-for="d in dateOptions"
            :key="d.key"
            @tap="selectDate(d)">
            <view class="date-week">{{ d.week }}</view>
            <view class="date-day">{{ d.label }}</view>
            <view class="date-status" v-if="d.has">{{ d.count }}个号</view>
            <view class="date-status gray" v-else>未排班</view>
          </view>
        </view>
      </scroll-view>
    </view>

    <view class="section card" v-if="selectedDate">
      <view class="section-title">选择就诊时段</view>
      <view class="period-group" v-for="p in periods" :key="p.code">
        <view class="period-head">
          <text class="period-name">{{ p.name }}</text>
          <text class="period-room">{{ roomNo(p.code) }}</text>
        </view>
        <view class="slot-list" v-if="slotsFor(p.code).length">
          <view
            class="slot-item"
            :class="{ selected: flow.slotId === s.slot_id, full: s.slot_status !== '0' }"
            v-for="s in slotsFor(p.code)"
            :key="s.slot_id"
            @tap="selectSlot(s)">
            <view class="slot-time">{{ s.slot_time }}</view>
            <view class="slot-no">第{{ s.slot_no }}号</view>
            <view class="slot-state" v-if="s.slot_status === '0'">可预约</view>
            <view class="slot-state full" v-else>已满</view>
          </view>
        </view>
        <view class="no-schedule" v-else>该时段未排班</view>
      </view>
    </view>
    <view class="empty card" v-else>
      <text>请选择就诊日期</text>
    </view>

    <view class="bottom-bar">
      <button class="primary-btn" :class="{ disabled: !flow.slotId }" @tap="next">下一步 · 确认信息</button>
    </view>
  </view>
</template>

<script>
import { db, addDays, dateKey } from '../../utils/db'
import store from '../../store'

export default {
  data() {
    return {
      flow: store.state.flow,
      selectedDate: '',
      periods: [
        { code: 'A', name: '上午' },
        { code: 'P', name: '下午' }
      ]
    }
  },
  computed: {
    doctor() {
      return db().t_doctor.find(d => d.doctor_id === this.flow.doctorId) || {}
    },
    dateOptions() {
      const d = db()
      const result = []
      const today = new Date()
      const weekNames = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']
      for (let i = 1; i <= 14; i++) {
        const date = addDays(i)
        const key = dateKey(date)
        const schedules = d.t_schedule.filter(s => s.doctor_id === this.flow.doctorId && s.visit_date === key)
        const count = schedules.filter(s => s.schedule_status !== '4').reduce((sum, s) => sum + s.remain_count, 0)
        result.push({
          key,
          week: weekNames[date.getDay()],
          label: `${date.getMonth() + 1}/${date.getDate()}`,
          has: schedules.length > 0,
          count
        })
      }
      return result
    }
  },
  watch: {
    'flow.doctorId': {
      immediate: true,
      handler() {
        // 默认选中第一个有号的日期
        const first = this.dateOptions.find(d => d.has && d.count > 0)
        if (first) this.selectedDate = first.key
      }
    }
  },
  methods: {
    selectDate(d) {
      if (!d.has) {
        uni.showToast({ title: '该日期医生未排班', icon: 'none' })
        return
      }
      this.selectedDate = d.key
      this.flow.slotId = ''
      this.flow.scheduleId = ''
    },
    roomNo(code) {
      const s = db().t_schedule.find(x => x.doctor_id === this.flow.doctorId && x.visit_date === this.selectedDate && x.visit_period === code)
      return s ? '诊室 ' + s.room_no : ''
    },
    slotsFor(code) {
      const schedules = db().t_schedule.filter(s =>
        s.doctor_id === this.flow.doctorId && s.visit_date === this.selectedDate && s.visit_period === code)
      if (!schedules.length) return []
      const schedule = schedules[0]
      return db().t_slot.filter(s => s.schedule_id === schedule.schedule_id)
    },
    selectSlot(s) {
      if (s.slot_status !== '0') {
        uni.showToast({ title: '该号源已满', icon: 'none' })
        return
      }
      this.flow.slotId = s.slot_id
      this.flow.scheduleId = s.schedule_id
      // 记录号源级乐观锁版本：提交时校验这个号源是否被抢占。
      // 用号源版本而非排班版本，保证同排班下其他号源被抢不影响本请求。
      this.flow.slotVersion = s.version || 1
      const schedule = db().t_schedule.find(x => x.schedule_id === s.schedule_id)
      this.flow.version = schedule ? schedule.version : 0
    },
    next() {
      if (!this.flow.slotId) {
        uni.showToast({ title: '请选择就诊时段', icon: 'none' })
        return
      }
      uni.navigateTo({ url: '/pages/confirm/confirm' })
    }
  }
}
</script>

<style scoped>
.page { min-height: 100vh; background: #f4f7fa; padding-bottom: 140rpx; }
.stepbar { display: flex; align-items: center; justify-content: center; background: #fff; padding: 24rpx 0; }
.step { display: flex; align-items: center; font-size: 22rpx; color: #9ca3af; }
.step.active { color: #1a6fb5; font-weight: 600; }
.step .num { width: 34rpx; height: 34rpx; border-radius: 50%; background: #eef2f6; color: #9ca3af; display: inline-flex; align-items: center; justify-content: center; margin-right: 8rpx; font-size: 20rpx; }
.step.active .num { background: #1a6fb5; color: #fff; }
.line { width: 36rpx; height: 2rpx; background: #e5e7eb; margin: 0 12rpx; }
.card { background: #fff; border-radius: 16rpx; margin: 20rpx 24rpx; padding: 28rpx; box-shadow: 0 4rpx 20rpx rgba(26,111,181,0.05); }
.doctor-brief { display: flex; align-items: center; }
.avatar { width: 88rpx; height: 88rpx; border-radius: 16rpx; background: linear-gradient(135deg, #1a6fb5, #54a5dd); color: #fff; font-size: 36rpx; font-weight: 700; display: flex; align-items: center; justify-content: center; }
.brief-main { flex: 1; margin-left: 20rpx; }
.brief-name { font-size: 28rpx; font-weight: 700; color: #1f2937; }
.brief-title { font-size: 22rpx; color: #6b7280; font-weight: 400; margin-left: 10rpx; }
.brief-skill { font-size: 22rpx; color: #9ca3af; margin-top: 8rpx; }
.brief-fee { font-size: 26rpx; color: #e15454; font-weight: 700; }
.date-section { margin-top: 8rpx; }
.section-title { font-size: 28rpx; font-weight: 700; color: #1f2937; margin: 20rpx 28rpx 16rpx; }
.hint { font-size: 21rpx; color: #9ca3af; font-weight: 400; }
.date-scroll { white-space: nowrap; }
.date-list { display: inline-flex; padding: 0 24rpx 12rpx; gap: 16rpx; }
.date-item { display: flex; flex-direction: column; align-items: center; width: 128rpx; padding: 18rpx 0; border: 2rpx solid #e8edf2; border-radius: 12rpx; background: #fff; }
.date-item.selected { border-color: #1a6fb5; background: #f2f8fd; }
.date-item.disabled { opacity: 0.45; }
.date-week { font-size: 21rpx; color: #6b7280; }
.date-day { font-size: 30rpx; font-weight: 700; color: #1f2937; margin: 8rpx 0; }
.date-status { font-size: 19rpx; color: #1a6fb5; }
.date-status.gray { color: #9ca3af; }
.section { padding: 28rpx; }
.period-group { margin-top: 16rpx; }
.period-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16rpx; }
.period-name { font-size: 26rpx; font-weight: 600; color: #1f2937; }
.period-room { font-size: 22rpx; color: #9ca3af; }
.slot-list { display: grid; grid-template-columns: repeat(2, 1fr); gap: 16rpx; }
.slot-item { border: 2rpx solid #e8edf2; border-radius: 12rpx; padding: 20rpx; display: flex; flex-direction: column; align-items: center; }
.slot-item.selected { border-color: #1a6fb5; background: #f2f8fd; }
.slot-item.full { background: #f7f8fa; opacity: 0.7; }
.slot-time { font-size: 26rpx; font-weight: 600; color: #1f2937; }
.slot-no { font-size: 21rpx; color: #9ca3af; margin: 6rpx 0; }
.slot-state { font-size: 20rpx; color: #1a6fb5; }
.slot-state.full { color: #9ca3af; }
.no-schedule { text-align: center; color: #cbd5e1; font-size: 23rpx; padding: 24rpx 0; }
.empty { text-align: center; padding: 48rpx; color: #9ca3af; font-size: 24rpx; }
.bottom-bar { position: fixed; left: 0; right: 0; bottom: 0; background: #fff; padding: 20rpx 24rpx calc(20rpx + env(safe-area-inset-bottom)); }
.primary-btn { background: #1a6fb5; color: #fff; border-radius: 12rpx; height: 88rpx; line-height: 88rpx; font-size: 30rpx; font-weight: 600; border: none; }
.primary-btn.disabled { background: #b9cfe3; }
</style>
