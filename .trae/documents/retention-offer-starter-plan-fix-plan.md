# 修复计划：用户已在 Starter Plan 时仍显示 "Switch to Starter Plan" 选项

## 问题描述

用户当前已经在 Starter Plan 上，但在取消流程的留存优惠页面中，仍然显示了 "Switch to Starter Plan" 选项。这是一个逻辑错误，因为用户已经处于最低 tier 的计划，无法再"降级"到 Starter Plan。

### 数据库证据
```sql
select * from subscriptions where store_id = 'c0bd2655-f86e-4441-bf59-a7080e72f3e5';
```

结果显示：
- `plan_id`: 4961ace7-8048-49ee-96ef-5255e721e69c
- `status`: active

需要查询 plans 表确认该 plan_id 对应的是 starter plan。

### 截图证据
用户截图显示：
- 页面标题: "Before You Go..."
- 副标题: "We'd love to keep you as a customer. Check out these exclusive offers designed to help you get more value from Starter."
- 右侧卡片标题: "Switch to Starter Plan"

这表明即使用户已经在 Starter Plan 上，系统仍然显示 "Switch to Starter Plan" 选项。

## 根本原因分析

### 1. 后端问题 - `get_retention_offers` 方法

文件: `backend/app/services/cancellation_service.py` 第 69-120 行

```python
@staticmethod
async def get_retention_offers(store_id: UUID) -> List[Dict[str, Any]]:
    """
    Check and offer retention options before cancellation.
    Returns list of available retention offers.
    """
    with Session(engine) as session:
        store = session.query(Store).filter(Store.id == store_id).first()
        if not store:
            return []
        
        subscription = session.query(Subscription).filter(
            Subscription.store_id == store_id,
            Subscription.status.in_(["active", "pausing"])
        ).first()
        
        if not subscription:
            return []
        
        plan = session.query(Plan).filter(Plan.id == subscription.plan_id).first()
        if not plan:
            return []
        
        offers = []
        
        # Offer 1: Switch to Starter Plan (if on paid plan)
        if plan.slug != "starter":  # <-- 这里应该正确过滤
            offers.append({
                "type": "switch_to_starter",
                ...
            })
        
        # Offer 2: Pause Subscription
        offers.append({
            "type": "pause",
            ...
        })
        
        return offers
```

**问题**: 后端代码看起来已经检查了 `plan.slug != "starter"`，但可能存在问题：
1. plan.slug 的值可能不是小写的 "starter"
2. 前端可能直接硬编码了 offers，没有调用后端 API

### 2. 前端问题 - `RetentionOffer.tsx` 组件

文件: `yona-marketing-shopify/src/app/cancellation/components/RetentionOffer.tsx` 第 72-102 行

```typescript
const offers: Offer[] = [
  {
    id: 'pause',
    type: 'pause',
    title: 'Pause Your Subscription',
    ...
  },
  {
    id: 'downgrade',
    type: 'downgrade',
    title: 'Switch to Starter Plan',  // <-- 硬编码，没有根据当前计划动态调整
    ...
  },
];
```

**问题**: 前端组件中 `offers` 数组是**硬编码**的，没有根据 `currentPlan` prop 动态过滤。无论用户当前是什么计划，都会显示这两个选项。

### 3. 前端页面问题 - `page.tsx`

文件: `yona-marketing-shopify/src/app/cancellation/page.tsx` 第 224-232 行

```typescript
{step === 'retention' && billingData && (
  <RetentionOffer
    currentPlan={billingData.plan?.name || 'Growth'}
    currentPrice={billingData.plan?.price_monthly || 39}
    currency="USD"
    onAcceptOffer={handleAcceptOffer}
    onDeclineOffer={handleDeclineOffer}
    isSubmitting={isSubmitting}
  />
)}
```

**问题**: 
1. 虽然传递了 `currentPlan`，但 `RetentionOffer` 组件没有使用它来过滤 offers
2. 需要同时传递 `planSlug` 以便更准确地判断（因为 plan name 可能变化，但 slug 是稳定的）

## 最佳实践方案

### 方案选择：前端动态过滤（推荐）

**理由**:
1. **用户体验**: 前端可以根据当前计划立即调整显示，无需等待后端 API 调用
2. **简单性**: 改动范围小，只需修改前端组件
3. **一致性**: 后端已经有 `plan.slug != "starter"` 的检查，前端应该与之保持一致
4. **性能**: 避免额外的 API 调用

### 具体实施步骤

#### 步骤 1: 修改 `RetentionOffer.tsx` 组件

**文件**: `yona-marketing-shopify/src/app/cancellation/components/RetentionOffer.tsx`

**修改内容**:
1. 添加 `currentPlanSlug` prop 到接口定义
2. 根据 `currentPlanSlug` 动态生成 offers 列表
3. 当用户已经在 starter plan 时，显示 "Upgrade to Growth Plan" 选项（软性升级）

**代码变更**:
```typescript
interface RetentionOfferProps {
  currentPlan: string;
  currentPlanSlug: string;  // 新增
  currentPrice: number;
  currency: string;
  onAcceptOffer: (offerType: string, offerDetails: Record<string, unknown>) => Promise<void>;
  onDeclineOffer: () => void;
  isSubmitting?: boolean;
}

// 在组件内部，根据 currentPlanSlug 动态生成 offers
const offers: Offer[] = useMemo(() => {
  const baseOffers: Offer[] = [
    {
      id: 'pause',
      type: 'pause',
      title: 'Pause Your Subscription',
      description: 'Take a break without losing your data',
      icon: Clock,
      badge: 'Flexible',
      benefits: [
        'Pause for up to 90 days',
        'All data preserved',
        'Resume anytime',
        'No charges during pause',
      ],
      ctaText: 'Pause Subscription',
    },
  ];
  
  // 根据当前计划显示不同的第二选项
  if (currentPlanSlug === 'starter') {
    // Starter 计划用户：显示升级到 Growth（软性推荐）
    baseOffers.push({
      id: 'upgrade',
      type: 'upgrade',
      title: 'Explore Growth Plan',
      description: 'Get more features to grow your business',
      icon: Sparkles,
      badge: 'More Features',
      benefits: [
        'Lower revenue share (5% vs 8%)',
        'Unlimited AI messages',
        'Advanced analytics',
        'Priority support',
      ],
      ctaText: 'Explore Growth',
    });
  } else {
    // Growth 或其他付费计划用户：显示降级到 Starter
    baseOffers.push({
      id: 'downgrade',
      type: 'downgrade',
      title: 'Switch to Starter Plan',
      description: 'Continue with essential features at a reduced cost',
      icon: ArrowRight,
      benefits: [
        'Keep essential features',
        'Reduced monthly cost',
        'Upgrade to full plan anytime',
        'All data preserved',
      ],
      ctaText: 'Switch to Starter',
    });
  }
  
  return baseOffers;
}, [currentPlanSlug]);
```

#### 步骤 2: 修改 `page.tsx` 传递 plan slug

**文件**: `yona-marketing-shopify/src/app/cancellation/page.tsx`

**修改内容**:
1. 在调用 `RetentionOffer` 组件时，添加 `currentPlanSlug` prop
2. 确保 billingData 中包含 plan slug 信息

**代码变更**:
```typescript
{step === 'retention' && billingData && (
  <RetentionOffer
    currentPlan={billingData.plan?.name || 'Growth'}
    currentPlanSlug={billingData.plan?.type || 'growth'}  // 使用 type 字段（后端返回的是 type 不是 slug）
    currentPrice={billingData.plan?.price_monthly || 39}
    currency="USD"
    onAcceptOffer={handleAcceptOffer}
    onDeclineOffer={handleDeclineOffer}
    isSubmitting={isSubmitting}
  />
)}
```

#### 步骤 3: 处理升级选项的点击逻辑

**文件**: `yona-marketing-shopify/src/app/cancellation/page.tsx`

**修改内容**: 在 `handleAcceptOffer` 函数中处理 `upgrade` 类型的 offer

```typescript
const handleAcceptOffer = async (offerType: string, offerDetails: Record<string, unknown>) => {
  setIsSubmitting(true);
  try {
    // 处理升级选项 - 跳转到 billing 页面查看 Growth plan
    if (offerType === 'upgrade') {
      router.push(`/billing?shop=${encodeURIComponent(shopDomain || '')}`);
      return;
    }

    const response = await fetch(`/api/billing/stores/${storeId}/accept-retention-offer`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ offerType, offerDetails }),
    });

    // ... 其余代码保持不变
  } catch (err) {
    setError('Failed to apply offer. Please try again.');
    setStep('error');
  } finally {
    setIsSubmitting(false);
  }
};
```

#### 步骤 4: 验证后端 API 返回的数据

**文件**: `backend/app/api/v1/endpoints/billing.py`

**检查内容**:
确认 `/stores/{store_id}/dashboard` 端点返回的 `plan` 对象中包含 `type` 字段（该字段实际上就是 slug）。

**当前代码** (第 306-311 行):
```python
return BillingDashboardResponse(
    plan={
        "name": plan_name,
        "type": plan_type,  # 这是 slug
        "price_monthly": price_monthly,
        "revenue_share_percentage": fee_percentage,
        "first_month_free": first_month_free
    },
    ...
)
```

**注意**: 后端返回的是 `type` 字段而不是 `slug` 字段，但值就是 plan slug。前端应该使用 `billingData.plan?.type`。

### UI 设计建议

#### Starter Plan 用户看到的界面：

```
┌─────────────────────────────────────────────────────┐
│  Before You Go...                                   │
│  We'd love to keep you as a customer.               │
├─────────────────────────────────────────────────────┤
│  ┌──────────────────────┐  ┌──────────────────────┐ │
│  │ ⏸️ Pause Your        │  │ ✨ Explore Growth    │ │
│  │    Subscription      │  │    Plan              │ │
│  │                      │  │                      │ │
│  │  • Pause up to 90    │  │  • Lower revenue     │ │
│  │    days              │  │    share (5% vs 8%)  │ │
│  │  • No charges        │  │  • Unlimited AI      │ │
│  │  • Keep all data     │  │    messages          │ │
│  │                      │  │  • Advanced tools    │ │
│  │  [Pause Subscription]│  │                      │ │
│  │  (primary button)    │  │  [Explore Growth]    │ │
│  │                      │  │  (secondary outline) │ │
│  └──────────────────────┘  └──────────────────────┘ │
└─────────────────────────────────────────────────────┘
```

**设计要点**:
1. **Pause 作为主要选项** - 更大的卡片、实心按钮
2. **Explore Growth 作为次要选项** - 较小的视觉权重、outline 按钮
3. **文案温和** - 不是 "Upgrade Now" 而是 "Explore Growth Plan"
4. **突出价值** - 强调 Growth plan 的优势，而不是强迫升级

#### Growth Plan 用户看到的界面：

保持不变（Pause + Switch to Starter）

## 验证计划

1. **单元测试**: 测试 `RetentionOffer` 组件在不同 plan 下的渲染
2. **集成测试**: 测试完整的取消流程
3. **手动测试**: 
   - Starter Plan 用户应该看到 "Pause" 和 "Explore Growth" 两个选项
   - Growth Plan 用户应该看到 "Pause" 和 "Switch to Starter" 两个选项
   - 点击 "Explore Growth" 应该跳转到 billing 页面

## 总结

**问题根源**: 前端 `RetentionOffer.tsx` 组件硬编码了 offers 列表，没有根据当前计划动态过滤。

**解决方案**: 
1. 前端根据 `currentPlanSlug`（使用 `type` 字段）动态生成 offers 列表
2. 当用户在 starter plan 时，显示 "Pause" 和 "Explore Growth Plan" 两个选项
3. "Explore Growth" 点击后跳转到 billing 页面，而不是直接升级
4. Growth plan 用户保持原有逻辑（Pause + Switch to Starter）

**预期结果**: 
- Starter Plan 用户看到: "Pause Your Subscription" (主要) + "Explore Growth Plan" (次要)
- Growth Plan 用户看到: "Pause Your Subscription" + "Switch to Starter Plan"
