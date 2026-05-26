# Invoice Visibility Issue Analysis Plan

## 问题描述

用户在退款页面只能看到3张发票，但数据库中该store\_id (`c0bd2655-f86e-4441-bf59-a7080e72f3e5`) 实际上有 **6张** 已支付的发票。

### 用户能看到的发票（3张）：

* INV-C0BD2655-20260412-0001 - $51.25

* INV-C0BD2655-20260411-0001 - $30.00

* INV-C0BD2655-20260410-0001 - $111.25

### 数据库中实际存在的发票（6张）：

| 发票号                        | 金额      | 创建时间                | 状态   |
| -------------------------- | ------- | ------------------- | ---- |
| INV-C0BD2655-20260414-0003 | $30.00  | 2026-04-14 15:32:18 | paid |
| INV-C0BD2655-20260414-0002 | $32.50  | 2026-04-14 06:59:02 | paid |
| INV-C0BD2655-20260414-0001 | $40.00  | 2026-04-14 06:31:53 | paid |
| INV-C0BD2655-20260412-0001 | $51.25  | 2026-04-12 06:08:30 | paid |
| INV-C0BD2655-20260411-0001 | $30.00  | 2026-04-11 04:02:45 | paid |
| INV-C0BD2655-20260410-0001 | $111.25 | 2026-04-10 13:55:07 | paid |

**缺失的发票：4月14日创建的3张最新发票**

## 根本原因分析

### 1. 后端问题：重复的端点定义

在 `billing.py` 文件中存在 **两个同名端点** `list_store_invoices`：

**第一个端点（第1658-1684行）- 旧端点：**

```python
@router.get("/stores/{store_id}/invoices")
async def list_store_invoices(store_id: UUID):
    """List all paid invoices for a store."""
    # 只返回 status == "paid" 的发票
    # 返回格式: {"invoices": [...]}
```

**第二个端点（第2254-2341行）- 新端点（分页版）：**

```python
@router.get("/stores/{store_id}/invoices", response_model=PaginatedInvoiceResponse)
async def list_store_invoices(
    store_id: UUID,
    status: Optional[str] = None,
    limit: int = 20,
    cursor: Optional[str] = None
):
    # 支持分页和可选状态过滤
    # 返回格式: {"invoices": [...], "pagination": {...}}
```

**FastAPI 行为：** 后定义的端点会覆盖先定义的端点。因此实际生效的是第二个端点（分页版本）。

### 2. 前端问题：不支持分页响应格式

**前端代码位置：**

* `yona-marketing-shopify/src/app/refunds/page.tsx` (第119-123行)

* `yona-marketing-shopify/src/app/billing/components/RefundRequestForm.tsx`

**前端当前处理逻辑：**

```typescript
// refunds/page.tsx 第119-123行
const invoicesResponse = await fetch(`/api/billing/stores/${storeId}/invoices`);
if (invoicesResponse.ok) {
  const invoicesData = await invoicesResponse.json();
  console.log('Fetched invoices:', invoicesData.invoices);
  setInvoices(invoicesData.invoices || []);  // 直接访问 invoicesData.invoices
}
```

**前端期望的响应格式（旧端点）：**

```json
{
  "invoices": [
    {"id": "...", "invoice_number": "...", "amount": 30.00, ...}
  ]
}
```

**新端点实际返回的格式：**

```json
{
  "invoices": [...],
  "pagination": {
    "has_more": true/false,
    "next_cursor": "...",
    "limit": 20,
    "total_count": null
  }
}
```

### 3. 数据过滤逻辑问题

在 `RefundRequestForm.tsx` 第83-89行，前端还有额外的过滤逻辑：

```typescript
const eligibleInvoices = invoices.filter((invoice) => {
  if (invoice.status !== 'paid' || !invoice.paid_at) return false;
  const paidDate = new Date(invoice.paid_at);
  const cutoffDate = new Date();
  cutoffDate.setDate(cutoffDate.getDate() - maxRefundDays);  // 30天
  return paidDate >= cutoffDate;
});
```

**关键问题：** 新端点返回的 `InvoiceResponse` 格式中，`paid_at` 字段不存在！新端点只有 `created_at` 和 `updated_at`。

查看新端点的 `InvoiceResponse` 模型（第2228-2245行）：

```python
class InvoiceResponse(BaseModel):
    id: str
    store_id: str
    subscription_id: Optional[str] = None
    number: str
    status: str
    amount: float
    currency: str
    description: Optional[str] = None
    order_reference: Optional[str] = None
    recovered_amount: Optional[float] = None
    fee_percentage: Optional[float] = None
    shopify_usage_charge_id: Optional[str] = None
    created_at: str
    updated_at: str
    # 注意：没有 paid_at 字段！
```

而前端 `RefundRequestForm.tsx` 第35-43行期望的 Invoice 接口：

```typescript
export interface Invoice {
  id: string;
  invoice_number: string;
  amount: number;
  currency: string;
  status: string;
  created_at: string;
  paid_at?: string;  // 前端期望这个字段！
}
```

**结论：**

1. 由于新端点返回的数据中没有 `paid_at` 字段
2. 前端的过滤逻辑 `if (invoice.status !== 'paid' || !invoice.paid_at)` 会因为 `!invoice.paid_at` 为 `true` 而过滤掉所有发票！
3. 但实际上用户看到了3张发票，这说明可能有些发票有 `paid_at` 字段（可能是缓存的旧数据）

## 修复方案

### 方案1：后端简化 + 前端保持现状（推荐用于当前场景）

**核心思路：** 由于当前用户的发票数量很少（只有6张），可以简化后端API，保持与前端兼容的格式。

#### 步骤1：删除重复的旧端点（billing.py 第1658-1684行）

#### 步骤2：修改新端点，移除分页包装，添加 paid\_at 字段

修改 `InvoiceResponse` 模型，添加 `paid_at` 字段：

```python
class InvoiceResponse(BaseModel):
    ...
    created_at: str
    updated_at: str
    paid_at: Optional[str] = None  # 添加这个字段
```

修改端点返回格式，保持简单列表格式：

```python
@router.get("/stores/{store_id}/invoices")
async def list_store_invoices(
    store_id: UUID,
    status: Optional[str] = None,
    limit: int = 100,  # 提高默认限制
    cursor: Optional[str] = None
):
    ...
    # 返回简化格式，与前端兼容
    return {
        "invoices": [
            {
                "id": str(invoice.id),
                "invoice_number": invoice.number,
                "amount": float(invoice.amount),
                "currency": invoice.currency,
                "status": invoice.status,
                "created_at": invoice.created_at.isoformat(),
                "paid_at": invoice.updated_at.isoformat() if invoice.status == "paid" else None
            }
            for invoice in invoices
        ]
    }
```

**优点：**

* 前端无需任何修改

* 保持简单的API响应格式

* 修复 `paid_at` 字段缺失问题

**缺点：**

* 失去了分页功能

***

### 方案2：前端适配分页（推荐用于大量发票场景）

**适用场景：** 如果用户的发票数量很多（>100），需要前端支持分页加载所有数据。

#### 后端修改：

* 删除旧端点（billing.py 第1658-1684行）

* 保持新端点的分页格式

* 添加 `paid_at` 字段到 `InvoiceResponse`

#### 前端修改（refunds/page.tsx）：

**修改发票获取逻辑以支持分页加载所有发票：**

```typescript
// 修改后的 fetchRefundsData 函数
const fetchRefundsData = async () => {
  try {
    setLoading(true);

    // Fetch refunds
    const refundsResponse = await fetch(`/api/billing/stores/${storeId}/refunds`);
    if (refundsResponse.ok) {
      const refundsData = await refundsResponse.json();
      setRefunds(refundsData.refunds || []);
    }

    // Fetch all invoices with pagination
    const allInvoices: Invoice[] = [];
    let cursor: string | null = null;
    let hasMore = true;
    
    while (hasMore) {
      const url = cursor 
        ? `/api/billing/stores/${storeId}/invoices?status=paid&limit=100&cursor=${encodeURIComponent(cursor)}`
        : `/api/billing/stores/${storeId}/invoices?status=paid&limit=100`;
      
      const invoicesResponse = await fetch(url);
      if (invoicesResponse.ok) {
        const invoicesData = await invoicesResponse.json();
        
        // 转换新格式到旧格式（添加 paid_at 字段）
        const mappedInvoices = invoicesData.invoices.map((inv: any) => ({
          id: inv.id,
          invoice_number: inv.number,
          amount: inv.amount,
          currency: inv.currency,
          status: inv.status,
          created_at: inv.created_at,
          paid_at: inv.paid_at || inv.updated_at,  // 使用 paid_at 或回退到 updated_at
        }));
        
        allInvoices.push(...mappedInvoices);
        
        // 检查是否还有更多数据
        hasMore = invoicesData.pagination?.has_more || false;
        cursor = invoicesData.pagination?.next_cursor || null;
      } else {
        break;
      }
    }
    
    console.log('Fetched all invoices:', allInvoices);
    setInvoices(allInvoices);

    setError(null);
  } catch (err) {
    console.error('Error fetching refunds data:', err);
    setError('Failed to load refunds data');
  } finally {
    setLoading(false);
  }
};
```

**同时需要修改 Invoice 接口（RefundRequestForm.tsx 第35-43行）：**

```typescript
export interface Invoice {
  id: string;
  invoice_number: string;
  amount: number;
  currency: string;
  status: string;
  created_at: string;
  paid_at?: string;
  updated_at?: string;  // 添加这个字段作为备选
}
```

**修改过滤逻辑（RefundRequestForm.tsx 第83-89行）：**

```typescript
const eligibleInvoices = invoices.filter((invoice) => {
  if (invoice.status !== 'paid') return false;
  // 使用 paid_at，如果没有则使用 updated_at 作为备选
  const paidDate = new Date(invoice.paid_at || invoice.updated_at || invoice.created_at);
  const cutoffDate = new Date();
  cutoffDate.setDate(cutoffDate.getDate() - maxRefundDays);
  return paidDate >= cutoffDate;
});
```

**优点：**

* 支持大量发票（自动加载所有分页数据）

* 保持分页功能，为未来扩展留有余地

* 修复 `paid_at` 字段缺失问题

**缺点：**

* 需要修改前端代码

* 如果发票数量非常大，一次性加载所有数据可能影响性能

***

### 方案3：前端分页UI（最佳用户体验）

如果发票数量非常多（>100），推荐添加分页UI：

#### UI/UX 设计建议：

1. **发票列表表格**

   * 使用表格展示发票（而不是下拉框）

   * 列：发票号、金额、支付日期、操作（选择）

   * 每页显示 10-20 条

2. **分页控件**

   * 页码导航

   * 上一页/下一页按钮

   * 显示总页数和当前页

3. **筛选功能**

   * 按日期范围筛选

   * 按金额范围筛选

   * 搜索发票号

4. **选择交互**

   * 点击行选择发票

   * 显示选中发票的详细信息

#### 实现示例：

```typescript
// 分页状态
const [currentPage, setCurrentPage] = useState(1);
const [pageSize] = useState(10);
const [totalCount, setTotalCount] = useState(0);
const [invoices, setInvoices] = useState<Invoice[]>([]);

// 加载当前页数据
const fetchInvoices = async (page: number) => {
  const offset = (page - 1) * pageSize;
  const response = await fetch(
    `/api/billing/stores/${storeId}/invoices?status=paid&limit=${pageSize}&offset=${offset}`
  );
  const data = await response.json();
  setInvoices(data.invoices);
  setTotalCount(data.pagination?.total_count || 0);
};
```

**优点：**

* 最佳用户体验

* 支持大量数据

* 页面加载速度快

**缺点：**

* 需要较大的前端改动

* 需要重新设计退款页面UI

***

## 推荐的实现步骤

根据用户反馈"退款的发票是返回所有有效的发票，应该数量很多"，推荐：

### 短期方案（快速修复）：方案2 - 前端适配分页

**原因：**

1. 当前该用户只有6张发票，但未来可能很多
2. 前端自动加载所有分页数据，对用户透明
3. 保持当前的下拉选择框UI，无需重新设计
4. 修复 `paid_at` 字段缺失问题

**具体修改：**

#### Backend 修改（backend/app/api/v1/endpoints/billing.py）：

1. **删除第1658-1684行的旧端点**

2. **修改第2228-2245行的 InvoiceResponse 模型，添加 paid\_at 字段：**

```python
class InvoiceResponse(BaseModel):
    id: str
    store_id: str
    subscription_id: Optional[str] = None
    number: str
    status: str
    amount: float
    currency: str
    description: Optional[str] = None
    order_reference: Optional[str] = None
    recovered_amount: Optional[float] = None
    fee_percentage: Optional[float] = None
    shopify_usage_charge_id: Optional[str] = None
    created_at: str
    updated_at: str
    paid_at: Optional[str] = None  # 添加这个字段
```

1. **修改第2315-2332行的端点实现，填充 paid\_at 字段：**

```python
InvoiceResponse(
    id=str(invoice.id),
    store_id=str(invoice.store_id),
    subscription_id=str(invoice.subscription_id) if invoice.subscription_id else None,
    number=invoice.number,
    status=invoice.status,
    amount=float(invoice.amount),
    currency=invoice.currency,
    description=invoice.description,
    order_reference=invoice.order_reference,
    recovered_amount=float(invoice.recovered_amount) if invoice.recovered_amount else None,
    fee_percentage=float(invoice.fee_percentage) if invoice.fee_percentage else None,
    shopify_usage_charge_id=invoice.shopify_usage_charge_id,
    created_at=invoice.created_at.isoformat(),
    updated_at=invoice.updated_at.isoformat(),
    paid_at=invoice.updated_at.isoformat() if invoice.status == "paid" else None  # 添加这行
)
```

#### Frontend 修改：

1. **修改 refunds/page.tsx 的 fetchRefundsData 函数**（参考方案2的代码）

2. **修改 RefundRequestForm.tsx 的过滤逻辑**（参考方案2的代码）

### 长期方案（如果发票数量持续增加）：方案3 - 前端分页UI

如果用户的发票数量超过100张，建议：

1. 重新设计退款页面，使用表格展示发票
2. 添加分页控件
3. 添加筛选和搜索功能

## 文件修改清单

### Backend 修改：

* `backend/app/api/v1/endpoints/billing.py`

  * 删除第1658-1684行的旧 `list_store_invoices` 端点

  * 修改第2228-2245行的 `InvoiceResponse` 模型，添加 `paid_at` 字段

  * 修改第2315-2332行的端点实现，填充 `paid_at` 字段

### Frontend 修改（方案2 - 推荐）：

* `yona-marketing-shopify/src/app/refunds/page.tsx`

  * 修改 `fetchRefundsData` 函数，支持分页加载所有发票

* `yona-marketing-shopify/src/app/billing/components/RefundRequestForm.tsx`

  * 修改 `Invoice` 接口，添加 `updated_at` 字段

  * 修改过滤逻辑，使用 `paid_at || updated_at` 作为支付日期

## UI/UX 最佳实践建议

### 当前场景（<100张发票）

* 保持下拉选择框

* 自动加载所有数据

* 按日期倒序排列

### 未来场景（>100张发票）

* 使用表格展示

* 添加分页控件

* 添加日期筛选

* 添加搜索功能

