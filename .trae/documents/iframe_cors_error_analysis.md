# IFrame CORS Error Analysis Plan

## Error Message
```
Unsafe attempt to load URL `https://shopify-dev.yonamark.com/help` from frame with URL chrome-error://chromewebdata/. Domains, protocols and ports must match.
```

## Root Cause Analysis

### 1. Understanding the Error
This is a **Same-Origin Policy** violation error. The browser is blocking an attempt to load content from `https://shopify-dev.yonamark.com/help` within an iframe that has a different origin (`chrome-error://chromewebdata/`).

The `chrome-error://chromewebdata/` URL indicates:
- The parent frame is a Chrome error page (likely a network error, DNS failure, or connection refused)
- When the parent frame fails to load the intended content, Chrome shows an error page
- Any subsequent attempt to load content within that error page context triggers this security error

### 2. Why This Happens in Shopify Embedded Apps

**Context:** This is a Shopify Embedded App that runs inside the Shopify Admin iframe.

**The Flow:**
1. Merchant is in Shopify Admin
2. Shopify Admin loads the embedded app in an iframe pointing to `https://shopify-dev.yonamark.com`
3. The embedded app tries to navigate to `/help` (Help Center)
4. If there's a network issue, DNS problem, or the dev server is down, Chrome shows an error page
5. Any attempt to load content from that error page context triggers the CORS error

### 3. Current Configuration Issues Found

**In `backend/app/main.py` (Line 39):**
```python
response.headers["X-Frame-Options"] = "DENY"
```
**Problem:** This header DENIES all framing, which will break the Shopify embedded app entirely. Shopify apps MUST be frameable by `https://*.shopify.com`.

**In `backend/app/core/config.py`:**
- `FRONTEND_URL` is set to `http://localhost:3001` (development default)
- `BASE_URL` is set to `http://localhost:8000` (development default)
- Help links in emails use hardcoded `https://shopify-dev.yonamark.com` (see `retriggered_email_b7e469af.html`)

### 4. Specific Issues Identified

1. **X-Frame-Options: DENY** - Prevents the app from loading in Shopify Admin iframe
2. **Missing Content-Security-Policy frame-ancestors** - Should allow framing by Shopify domains
3. **Hardcoded URLs in emails** - Email footers link to `https://shopify-dev.yonamark.com/help` which may not be accessible
4. **No graceful error handling** - When the dev server is unreachable, the error cascades

## Implementation Plan

### Phase 1: Fix Security Headers for Shopify Embedded Apps

**File:** `backend/app/main.py`

1. **Remove or modify X-Frame-Options**
   - Change from `DENY` to allow specific origins OR remove entirely and rely on CSP
   - For Shopify apps, should allow `https://*.shopify.com` and `https://*.myshopify.com`

2. **Update Content-Security-Policy**
   - Add `frame-ancestors` directive to explicitly allow Shopify domains
   - Current CSP doesn't include frame-ancestors which defaults to 'self'

### Phase 2: Fix Help Center URL Configuration

**File:** `backend/app/core/config.py`

1. **Update HELP_CENTER_URL**
   - Currently: `HELP_CENTER_URL: str = "/help"`
   - Should be a full URL or properly constructed relative URL
   - Consider making it environment-aware

2. **Ensure FRONTEND_URL is properly set in production**
   - The `chrome-error://chromewebdata/` suggests the frontend URL might be unreachable

### Phase 3: Fix Email Footer Links

**File:** `backend/app/services/email_service.py` and related email template files

1. **Use configurable URLs instead of hardcoded ones**
   - Found hardcoded `https://shopify-dev.yonamark.com/help` in email footers
   - Should use `settings.FRONTEND_URL` or `settings.BASE_URL`

### Phase 4: Add Error Handling for Network Issues

1. **Add retry logic** for iframe loading
2. **Add fallback content** when Help Center is unreachable
3. **Improve error messages** to be more user-friendly

## Detailed Implementation Steps

### Step 1: Fix X-Frame-Options and CSP in main.py

```python
# In SecurityHeadersMiddleware.dispatch()

# Option A: Remove X-Frame-Options entirely (rely on CSP frame-ancestors)
# response.headers["X-Frame-Options"] = "DENY"  # REMOVE THIS LINE

# Option B: Allow specific origins (Shopify domains)
# Note: X-Frame-Options only supports DENY or SAMEORIGIN, not specific origins
# So we should remove it and use CSP frame-ancestors instead

# Update CSP to include frame-ancestors
response.headers["Content-Security-Policy"] = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://cdn.shopify.com; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: https:; "
    "font-src 'self'; "
    "connect-src 'self' https://*.shopify.com; "
    "frame-ancestors 'self' https://*.shopify.com https://*.myshopify.com;"  # ADD THIS
)
```

### Step 2: Update Help Center URL Configuration

```python
# In config.py, update HELP_CENTER_URL to be environment-aware
@property
def HELP_CENTER_FULL_URL(self) -> str:
    """Full URL to Help Center"""
    if self.HELP_CENTER_URL.startswith("http"):
        return self.HELP_CENTER_URL
    return f"{self.FRONTEND_URL.rstrip('/')}/{self.HELP_CENTER_URL.lstrip('/')}"
```

### Step 3: Fix Email Footer Links

In email generation code, replace hardcoded URLs:
```python
# Instead of:
# <a href="https://shopify-dev.yonamark.com/help">Help</a>

# Use:
<a href="{settings.HELP_CENTER_FULL_URL}">Help</a>
```

### Step 4: Add Shopify App Bridge Error Handling

For the frontend (if using React/Vue), add error boundaries:
```javascript
// Handle iframe loading errors gracefully
window.addEventListener('error', (e) => {
  if (e.message.includes('Unsafe attempt to load URL')) {
    // Show user-friendly error message
    console.error('Failed to load Help Center. Please check your connection.');
  }
});
```

## Testing Plan

1. **Test in Shopify Admin:**
   - Load the app in Shopify Admin
   - Navigate to Help section
   - Verify no console errors

2. **Test error scenarios:**
   - Disconnect dev server
   - Verify graceful error handling
   - Check that error messages are user-friendly

3. **Test email links:**
   - Send test emails
   - Verify Help links work correctly
   - Check unsubscribe links

## Summary

The error occurs because:
1. The app is trying to load `/help` within an iframe context
2. When the parent frame encounters an error (network issue), Chrome shows an error page
3. Loading content from that error page context violates Same-Origin Policy

**Key fixes needed:**
1. Remove `X-Frame-Options: DENY` and use CSP `frame-ancestors` instead
2. Allow Shopify domains in frame-ancestors
3. Use configurable URLs instead of hardcoded ones
4. Add better error handling for network failures
