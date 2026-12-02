<template>
  <view class="page">
    <view class="stepbar">
      <view class="step active"><text class="num">1</text>院区</view>
      <view class="line"></view>
      <view class="step active"><text class="num">2</text>科室</view>
      <view class="line"></view>
      <view class="step"><text class="num">3</text>医生</view>
      <view class="line"></view>
      <view class="step"><text class="num">4</text>时段</view>
    </view>

    <view class="section card">
      <view class="section-title">选择就诊院区</view>
      <view class="campus-list">
        <view
          class="campus-item"
          :class="{ selected: flow.campusId === c.campus_id }"
          v-for="c in campuses"
          :key="c.campus_id"
          @tap="selectCampus(c)">
          <view class="campus-name">{{ c.campus_name }}</view>
          <view class="campus-addr">{{ c.campus_addr }}</view>
          <view class="check" v-if="flow.campusId === c.campus_id">✓</view>
        </view>
      </view>
    </view>

    <view class="section card" v-if="flow.campusId">
      <view class="section-title">选择门诊科室 <text class="hint">（{{ departments.length }} 个）</text></view>
      <view class="dept-list">
        <view
          class="dept-item"
          :class="{ selected: flow.deptId === d.dept_id }"
          v-for="d in departments"
          :key="d.dept_id"
          @tap="selectDept(d)">
          <view class="dept-info">
            <view class="dept-name">{{ d.dept_name }}</view>
            <view class="dept-intro">{{ d.dept_intro }}</view>
          </view>
          <view class="dept-right">
            <text class="dept-type">{{ deptTypeLabel(d.dept_type) }}</text>
            <text class="arrow" v-if="flow.deptId === d.dept_id">✓</text>
            <text class="arrow gray" v-else>›</text>
          </view>
        </view>
      </view>
    </view>
    <view class="empty card" v-else>
      <text>请先选择院区，再选择科室</text>
    </view>

    <view class="bottom-bar">
      <button class="primary-btn" :class="{ disabled: !flow.deptId }" @tap="next">下一步 · 选择医生</button>
    </view>
  </view>
</template>

<script>
import { db } from '../../utils/db'
import store from '../../store'

export default {
  data() {
    return { flow: store.state.flow }
  },
  computed: {
    campuses() { return db().t_campus.filter(c => c.status === '1').sort((a, b) => a.sort_no - b.sort_no) },
    departments() {
      return db().t_department
        .filter(d => d.campus_id === this.flow.campusId && d.dept_status === '1')
        .sort((a, b) => a.sort_no - b.sort_no)
    }
  },
  methods: {
    deptTypeLabel(t) { return { '1': '普通门诊', '2': '专家门诊', '3': '专病门诊' }[t] || '门诊' },
    selectCampus(c) {
      if (this.flow.campusId !== c.campus_id) {
        this.flow.campusId = c.campus_id
        this.flow.deptId = ''
        this.flow.doctorId = ''
        this.flow.scheduleId = ''
      }
    },
    selectDept(d) {
      if (this.flow.deptId !== d.dept_id) {
        this.flow.deptId = d.dept_id
        this.flow.doctorId = ''
        this.flow.scheduleId = ''
      }
    },
    next() {
      if (!this.flow.deptId) {
        uni.showToast({ title: '请选择院区和科室', icon: 'none' })
        return
      }
      uni.navigateTo({ url: '/pages/doctors/doctors' })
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
.section-title { font-size: 28rpx; font-weight: 700; color: #1f2937; margin-bottom: 20rpx; }
.hint { font-size: 22rpx; color: #9ca3af; font-weight: 400; }
.campus-list { display: flex; flex-direction: column; gap: 16rpx; }
.campus-item { border: 2rpx solid #e8edf2; border-radius: 12rpx; padding: 22rpx; position: relative; }
.campus-item.selected { border-color: #1a6fb5; background: #f2f8fd; }
.campus-name { font-size: 28rpx; font-weight: 600; color: #1f2937; }
.campus-addr { font-size: 22rpx; color: #9ca3af; margin-top: 8rpx; }
.check { position: absolute; right: 22rpx; top: 22rpx; color: #1a6fb5; font-size: 30rpx; font-weight: 700; }
.dept-list { display: flex; flex-direction: column; }
.dept-item { display: flex; justify-content: space-between; align-items: center; padding: 22rpx 0; border-bottom: 2rpx solid #f2f5f8; }
.dept-item:last-child { border-bottom: none; }
.dept-item.selected .dept-name { color: #1a6fb5; }
.dept-name { font-size: 28rpx; font-weight: 600; color: #1f2937; }
.dept-intro { font-size: 22rpx; color: #9ca3af; margin-top: 6rpx; }
.dept-right { display: flex; align-items: center; gap: 16rpx; }
.dept-type { font-size: 20rpx; color: #1a6fb5; background: #e8f2fb; padding: 6rpx 12rpx; border-radius: 6rpx; }
.arrow { font-size: 30rpx; color: #1a6fb5; } .arrow.gray { color: #cbd5e1; }
.empty { text-align: center; padding: 48rpx; color: #9ca3af; font-size: 24rpx; }
.bottom-bar { position: fixed; left: 0; right: 0; bottom: 0; background: #fff; padding: 20rpx 24rpx calc(20rpx + env(safe-area-inset-bottom)); box-shadow: 0 -4rpx 20rpx rgba(0,0,0,0.04); }
.primary-btn { background: #1a6fb5; color: #fff; border-radius: 12rpx; height: 88rpx; line-height: 88rpx; font-size: 30rpx; font-weight: 600; border: none; }
.primary-btn.disabled { background: #b9cfe3; }
</style>
