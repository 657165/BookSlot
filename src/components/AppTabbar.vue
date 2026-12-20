<template>
  <view class="tabbar">
    <view class="tab" :class="{ active: current === 'home' }" @tap="switchTab('home')">
      <view class="tab-icon">首</view>
      <text class="tab-label">首页</text>
    </view>
    <view class="tab" :class="{ active: current === 'mine' }" @tap="switchTab('mine')">
      <view class="tab-icon">我</view>
      <text class="tab-label">个人中心</text>
    </view>
  </view>
</template>

<script>
export default {
  props: {
    /** 当前所在 tab：home | mine */
    current: { type: String, default: 'home' }
  },
  methods: {
    switchTab(key) {
      if (key === this.current) return
      const url = key === 'home' ? '/pages/index/index' : '/pages/mine/mine'
      uni.reLaunch({ url })
    }
  }
}
</script>

<style scoped>
.tabbar {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 99;
  display: flex;
  background: #fff;
  border-top: 2rpx solid #eef2f6;
  box-shadow: 0 -4rpx 20rpx rgba(26, 111, 181, 0.06);
  padding-bottom: env(safe-area-inset-bottom);
}
.tab {
  flex: 1;
  height: 100rpx;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  color: #9ca3af;
}
.tab-icon {
  width: 44rpx;
  height: 44rpx;
  line-height: 44rpx;
  text-align: center;
  border-radius: 12rpx;
  font-size: 22rpx;
  font-weight: 700;
  background: #eef2f6;
  color: #6b7280;
}
.tab-label {
  font-size: 20rpx;
  margin-top: 6rpx;
}
.tab.active {
  color: #1a6fb5;
}
.tab.active .tab-icon {
  background: #e8f2fb;
  color: #1a6fb5;
}
.tab.active .tab-label {
  font-weight: 700;
}
</style>
