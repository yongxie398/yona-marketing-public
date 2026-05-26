# Frontend UI/UX Specifications

> Based on senior product designer feedback (Stripe/Notion/Shopify level)
> 
> This document outlines UI/UX improvements for when a frontend is built.
> Current system is headless API-only.

---

## 1. Pricing / Plan Selection Screen

### Current Issues
- Value differentiation not sharp enough between plans
- Headline "No monthly fee" conflicts with Growth plan's $39/month
- CTA hierarchy pushes users to Starter instead of Growth

### Required Improvements

#### A. Projected Savings Calculator
Add dynamic comparison showing actual savings:

```
If we recover $2,000/month:
┌─────────────────┬─────────────────┐
│ Starter Plan    │ Growth Plan     │
│ 8% = $160       │ 5% + $39 = $139 │
│                 │ You save $21 ✓  │
└─────────────────┴─────────────────┘
```

**API Support Needed:**
- `POST /api/v1/billing/calculate-savings`
- Input: `projected_recovery_amount` (number)
- Output: `starter_cost`, `growth_cost`, `savings_amount`, `savings_percentage`

#### B. Clear Value Positioning
Update headline to resolve cognitive friction:

```
# Before
"No monthly fee. No upfront cost."

# After  
"Performance-based pricing that scales with your success"

Plan Cards:
┌─────────────────────────────┐
│ Starter                     │
│ 100% Performance-based      │
│ $0/month + 8% of recovery   │
└─────────────────────────────┘

┌─────────────────────────────┐
│ Growth ★ Recommended        │
│ Lower rate + platform fee   │
│ $39/month + 5% of recovery  │
└─────────────────────────────┘
```

#### C. CTA Hierarchy Fix
Make Growth plan visually primary:
- Growth: Dark filled button (primary)
- Starter: Outlined button (secondary)

---

## 2. AI Personality Selection Screen

### Current Issues
- Feels like a settings page, not exciting
- No guidance on which voice fits which brand type
- Preview is too static

### Required Improvements

#### A. Voice Positioning Guide
Add context for each voice:

```
┌─────────────────────────────────────────────────────┐
│ 😊 Friendly                                         │
│ "Hey there! You left something awesome behind"      │
│                                                     │
│ Best for: Lifestyle, fashion, wellness brands       │
│ Target: Millennials, Gen Z, casual shoppers         │
└─────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────┐
│ 💼 Professional                                     │
│ "Your selection is awaiting checkout"               │
│                                                     │
│ Best for: Luxury, B2B, high-ticket items            │
│ Target: Professionals, corporate buyers             │
└─────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────┐
│ 🎮 Playful                                          │
│ "Psst... your cart is feeling lonely!"              │
│                                                     │
│ Best for: Gaming, toys, novelty items               │
│ Target: Gen Z, young adults, fun brands             │
└─────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────┐
│ ✨ Minimal                                          │
│ "Complete your purchase"                            │
│                                                     │
│ Best for: Premium, design-first, luxury brands      │
│ Target: Design-conscious, affluent customers        │
└─────────────────────────────────────────────────────┘
```

**API Support Needed:**
- `GET /api/v1/brand-voices` - Include `best_for`, `target_audience`, `example_copy`

#### B. Interactive Live Preview
Enhanced preview with multiple scenarios:

```
Preview:
┌─────────────────────────────────────────────────────┐
│ Subject: You left something behind 👀               │
│                                                     │
│ Hi Sarah,                                           │
│                                                     │
│ You left these items in your cart:                  │
│ • Summer Dress ($89)                                │
│                                                     │
│ [Complete Purchase]                                 │
└─────────────────────────────────────────────────────┘

[Cart Abandonment] [Browse Recovery] [Win-back] ← Toggle scenarios
```

**API Support Needed:**
- `POST /api/v1/brand-voices/preview`
- Input: `voice_id`, `scenario` (cart_abandonment|browse_recovery|win_back)
- Output: `subject`, `body`, `tone_description`

#### C. Progress Panel Enhancement
Add emotional momentum:

```
┌─────────────────────────────────────────────────────┐
│ Setup Progress                          3 of 4 ✓   │
│ ████████░░ 75%                                     │
│                                                     │
│ ✓ Connect your store                               │
│ ✓ Choose your plan                                 │
│ ✓ Set AI personality  ← You are here               │
│ ⏱ Activate revenue recovery (1 min left!)          │
│                                                     │
│ 💡 Almost there! Your AI is ready to recover       │
│    revenue 24/7.                                   │
└─────────────────────────────────────────────────────┘
```

---

## 3. Main Dashboard - "AI Command Center"

### Current Issues
- Shows metrics but no narrative
- AI feels invisible (just "Active")
- Activity feed is generic
- "Next AI Actions" sounds manual

### Required Improvements

#### A. Hero Insight Section
Replace static metrics with story-driven insights:

```
┌─────────────────────────────────────────────────────────────────┐
│ 🎯 This Week's Impact                                           │
│                                                                 │
│ Your AI recovered 12 abandoned carts worth $1,842              │
│ 4 customers converted after the second follow-up               │
│                                                                 │
│ [View Details]           [Celebrate & Share]                   │
└─────────────────────────────────────────────────────────────────┘
```

**API Support Needed:**
- `GET /api/v1/dashboard/hero-insights`
- Output: `week_recovered_carts`, `week_recovered_revenue`, `multi_touch_conversions`, `narrative`

#### B. AI Intelligence Visibility
Make the AI feel alive and intelligent:

```
┌─────────────────────────────────────────────────────────────────┐
│ 🤖 AI Status                                                    │
│                                                                 │
│ Status:    Active ● Learning ● Optimizing                      │
│ Confidence: 94% (High)                                          │
│ Strategy:   Testing delayed follow-ups for price-sensitive     │
│             users (Experiment 2/3)                              │
│                                                                 │
│ Current Optimizations:                                          │
│ • Timing: Sending at 3:30 PM (peak open rate)                  │
│ • Frequency: Capped at 2 emails per customer per week          │
│ • Segmentation: 4 active micro-segments                        │
│                                                                 │
│ [View AI Strategy]     [Adjust Settings]                       │
└─────────────────────────────────────────────────────────────────┘
```

**API Support Needed:**
- `GET /api/v1/dashboard/ai-status`
- Output: `status`, `confidence_score`, `current_strategy`, `active_experiments`, `optimizations[]`

#### C. Smart Activity Feed
Replace generic items with intelligent insights:

```
┌─────────────────────────────────────────────────────────────────┐
│ 📊 AI Activity Feed                                             │
│                                                                 │
│ Just now                                                        │
│ 💰 Sent recovery email to Sarah M.                             │
│    High Intent • 3 store visits • $45 estimated value          │
│    [View Customer Journey]                                     │
│                                                                 │
│ 12 minutes ago                                                  │
│ 🎯 Optimized send time for "Price Sensitive" segment           │
│    Open rates improved 23% → 31%                               │
│                                                                 │
│ 1 hour ago                                                      │
│ ✅ Recovered cart for Mike T. ($127)                           │
│    Converted on 2nd follow-up after 4 days                     │
│                                                                 │
│ 3 hours ago                                                     │
│ 🧠 Learned: Subject lines with emojis perform +18%             │
│    Applied to "Friendly" voice template                        │
└─────────────────────────────────────────────────────────────────┘
```

**API Support Needed:**
- `GET /api/v1/dashboard/activity-feed`
- Output: `activities[]` with `type`, `description`, `metadata`, `timestamp`, `intelligence_level`

#### D. Next AI Actions (Automation Visibility)
Reframe as automation preview:

```
┌─────────────────────────────────────────────────────────────────┐
│ ⏱️ Upcoming AI Actions                                          │
│                                                                 │
│ Next batch sending in 42 minutes                               │
│ 14 recovery emails scheduled for high-intent customers         │
│                                                                 │
│ Today's Schedule:                                               │
│ 3:30 PM  ━━━ 14 cart abandonment emails                        │
│ 6:00 PM  ━━━ 8 browse recovery emails                          │
│ 9:00 PM  ━━━ 3 win-back campaigns (low-engagement segment)     │
│                                                                 │
│ [View Full Schedule]   [Pause Automation]                      │
└─────────────────────────────────────────────────────────────────┘
```

**API Support Needed:**
- `GET /api/v1/dashboard/upcoming-actions`
- Output: `next_batch_time`, `next_batch_count`, `todays_schedule[]`

---

## 4. Trust Signals & Safety

### Required Elements

```
┌─────────────────────────────────────────────────────────────────┐
│ 🛡️ Safety & Compliance                                          │
│                                                                 │
│ ✓ Safe Mode Active          ✓ Within Revenue Cap               │
│ ✓ No Duplicate Sends        ✓ Smart Frequency Control          │
│ ✓ GDPR Compliant            ✓ Shopify TOS Compliant            │
│                                                                 │
│ Last 30 Days:                                                 │
│ • 0 spam complaints                                           │
│ • 0 unsubscribe surges                                        │
│ • 99.7% deliverability rate                                   │
└─────────────────────────────────────────────────────────────────┘
```

**API Support Needed:**
- `GET /api/v1/dashboard/safety-status`
- Output: `safety_features[]`, `compliance_status`, `deliverability_stats`

---

## 5. Revenue Attribution Clarity

### Before/After Comparison

```
┌─────────────────────────────────────────────────────────────────┐
│ 📈 Revenue Impact                                               │
│                                                                 │
│ This Month: $4,250 recovered                                    │
│                                                                 │
│ Without AI:    $0          (baseline)                          │
│ With AI:       $4,250      (+$4,250 lift)                      │
│                                                                 │
│ Breakdown:                                                      │
│ ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ │
│ Cart Abandonment    $2,840  ████████████████████ 67%           │
│ Browse Recovery       $890  ██████ 21%                         │
│ Win-back              $520  ███ 12%                            │
│ ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ │
│                                                                 │
│ AI Lift: +$4,250 vs. control group (statistically significant)│
└─────────────────────────────────────────────────────────────────┘
```

**API Support Needed:**
- `GET /api/v1/dashboard/revenue-attribution`
- Output: `total_recovered`, `without_ai_estimate`, `lift_amount`, `breakdown_by_campaign_type`, `control_group_comparison`

---

## Implementation Priority

### Phase 1: Core Dashboard (High Impact)
1. Hero insights endpoint
2. AI status visibility endpoint
3. Smart activity feed endpoint

### Phase 2: Pricing & Onboarding
4. Savings calculator endpoint
5. Enhanced brand voice preview endpoint

### Phase 3: Advanced Features
6. Revenue attribution endpoint
7. Safety status endpoint
8. Upcoming actions endpoint

---

## Design Principles

1. **Narrative over Numbers**: Tell the story of AI impact, don't just show metrics
2. **Intelligence Visibility**: Make the AI feel alive, learning, and optimizing
3. **Trust by Default**: Proactively show safety, compliance, and ethical practices
4. **Outcome-Driven**: Focus on revenue recovered, not emails sent
5. **Emotional Engagement**: Create dopamine moments during onboarding and success
