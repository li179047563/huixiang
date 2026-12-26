// 平台判断与微信专有 API 的降级封装。
// H5（浏览器）下 uni.login / uni.getRecorderManager 为 unsupported，
// uni.chooseMessageFile / uni.requestPayment 甚至未定义，直接调用会报错或无反应；
// 页面统一走这里，先给可读提示再返回 null，不崩溃。小程序端行为不变。
import { toast } from './request'

export let IS_H5 = false
// #ifdef H5
IS_H5 = true
// #endif

/**
 * 取录音管理器；不支持的环境（H5）toast 提示并返回 null，调用方直接 return。
 * @param {string} unsupportedMsg 不支持时的提示文案
 */
export function getRecorderManagerSafe(unsupportedMsg = '当前环境不支持录音') {
  // #ifdef H5
  toast(unsupportedMsg)
  return null
  // #endif
  // #ifndef H5
  try {
    const recorder = uni.getRecorderManager()
    if (!recorder || typeof recorder.start !== 'function' || typeof recorder.stop !== 'function') {
      toast(unsupportedMsg)
      return null
    }
    return recorder
  } catch (_) {
    toast(unsupportedMsg)
    return null
  }
  // #endif
}
