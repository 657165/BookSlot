<template>
  <view class="page">
    <view class="notice-card card">
      <view class="notice-head">
        <view class="notice-icon">!</view>
        <view>
          <view class="notice-title">预约挂号须知</view>
          <view class="notice-sub">请仔细阅读并同意后继续</view>
        </view>
      </view>
      <view class="notice-body">
        <view class="clause" v-for="(item, i) in clauses" :key="i">
          <view class="clause-title">{{ i + 1 }}. {{ item.title }}</view>
          <view class="clause-text">{{ item.text }}</view>
        </view>
      </view>
      <label class="agree-row" @tap="agreed = !agreed">
        <view class="checkbox" :class="{ checked: agreed }">{{ agreed ? '✓' : '' }}</view>
        <text class="agree-text">我已阅读并同意《预约挂号须知》，承诺所填信息真实有效</text>
      </label>
      <button class="primary-btn" :class="{ disabled: !agreed }" @tap="next">同意并继续</button>
    </view>
  </view>
</template>

<script>
export default {
  data() {
    return {
      agreed: false,
      clauses: [
        { title: '实名制预约', text: '预约须提供真实姓名、身份证号及手机号码，实行实名制，不支持匿名挂号。可为本人或已授权家属代办预约。' },
        { title: '放号时间', text: '号源提前 14 天 15:00 开放，法定节假日除外。号源状态分为可预约、已满号和未排班。' },
        { title: '取消时限', text: '如不能按时就诊，请至少提前 1 天取消，截止时间为就诊日 00:00 前，超时不可线上取消。' },
        { title: '违约限制', text: '一周取消 4 次或四周累计取消 6 次，限制线上预约 4 周；三个月累计爽约 3 次，限制线上预约 8 周。' },
        { title: '重复预约限制', text: '同一就诊人在同一医生同一出诊时段仅可保留一条有效预约记录。' },
        { title: '号源占用', text: '预约成功即扣减号源，取消预约后号源回补，可被其他患者重新预约。' }
      ]
    }
  },
  methods: {
    next() {
      if (!this.agreed) {
        uni.showToast({ title: '请先阅读并勾选同意须知', icon: 'none' })
        return
      }
      uni.navigateTo({ url: '/pages/department/department' })
    }
  }
}
</script>

<style scoped>
.page { min-height: 100vh; background: #f4f7fa; padding: 24rpx; box-sizing: border-box; }
.card { background: #fff; border-radius: 16rpx; padding: 32rpx 28rpx; box-shadow: 0 4rpx 20rpx rgba(26,111,181,0.06); }
.notice-head { display: flex; align-items: center; padding-bottom: 28rpx; border-bottom: 2rpx solid #eef2f6; }
.notice-icon { width: 64rpx; height: 64rpx; border-radius: 50%; background: #fff4e2; color: #f5a623; font-size: 40rpx; font-weight: 700; display: flex; align-items: center; justify-content: center; margin-right: 20rpx; }
.notice-title { font-size: 30rpx; font-weight: 700; color: #1f2937; }
.notice-sub { font-size: 22rpx; color: #9ca3af; margin-top: 6rpx; }
.notice-body { padding: 12rpx 0 8rpx; }
.clause { margin-top: 24rpx; }
.clause-title { font-size: 26rpx; font-weight: 600; color: #1f2937; }
.clause-text { font-size: 23rpx; color: #6b7280; line-height: 1.7; margin-top: 8rpx; }
.agree-row { display: flex; align-items: flex-start; margin: 32rpx 0 24rpx; }
.checkbox { width: 36rpx; height: 36rpx; border: 2rpx solid #cbd5e1; border-radius: 8rpx; flex-shrink: 0; display: flex; align-items: center; justify-content: center; color: #fff; font-size: 24rpx; margin-right: 14rpx; }
.checkbox.checked { background: #1a6fb5; border-color: #1a6fb5; }
.agree-text { font-size: 23rpx; color: #4b5563; line-height: 1.6; }
.primary-btn { background: #1a6fb5; color: #fff; border-radius: 12rpx; height: 88rpx; line-height: 88rpx; font-size: 30rpx; font-weight: 600; border: none; }
.primary-btn.disabled { background: #b9cfe3; }
</style>
