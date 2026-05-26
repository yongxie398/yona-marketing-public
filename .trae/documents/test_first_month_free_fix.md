# 测试计划：验证首月免费计算修复

## 测试目标
验证修复后的代码是否正确使用 `current_period_start` 而不是 `created_at` 来计算首月免费期。

## 测试方法
使用开发数据库进行真实测试，不 mock 任何数据。

## 测试步骤

### 步骤 1：准备测试数据
1. 查询商店 `c0bd2655-f86e-4441-bf59-a7080e72f3e5` 的当前订阅信息
2. 记录当前的 `created_at` 和 `current_period_start` 值
3. 手动更新 `current_period_start` 为最近日期（模拟计划切换）

### 步骤 2：测试 API 端点
1. 调用 `/api/v1/billing/stores/{store_id}/first-month-free-status` 接口
2. 验证返回的 `days_remaining` 是否基于 `current_period_start` 计算
3. 调用 `/api/v1/billing/stores/{store_id}/dashboard` 接口
4. 验证返回的 `first_month_days_remaining` 是否正确

### 步骤 3：测试 AttributionService
1. 直接调用 `AttributionService.get_first_month_free_status()` 方法
2. 验证返回结果中的 `days_remaining` 和 `subscription_started`

### 步骤 4：恢复数据
1. 将 `current_period_start` 恢复为原始值
2. 验证恢复后数据正确

## 预期结果
- 当 `current_period_start` 被更新为最近日期时，`days_remaining` 应该显示 30 天（或接近 30 天）
- 当使用原始 `current_period_start` 时，`days_remaining` 应该显示约 26-27 天

## 测试脚本
创建 Python 测试脚本直接查询数据库并调用相关方法。

## 回滚计划
如果测试发现问题，将 `current_period_start` 恢复为原始值即可。
