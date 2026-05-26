# Security Policy

## Supported Versions

| Version | Supported          |
| ------- | ------------------ |
| 1.x     | :white_check_mark: |

## Reporting a Vulnerability

If you discover a security vulnerability, please report it to us as soon as possible.

**Email**: security@yonamark.com

Please include:
- Description of the vulnerability
- Steps to reproduce
- Potential impact
- Suggested fix (if any)

We will acknowledge receipt within 24 hours and provide a timeline for resolution within 72 hours.

## Security Features

### Authentication
- JWT-based authentication with 30-minute token expiration
- Automatic token refresh
- Secure password hashing using Argon2
- API key authentication for service-to-service communication

### Authorization
- Role-based access control
- Admin API key protection for sensitive endpoints
- Tenant isolation for multi-tenant data

### Input Validation
- SQL injection prevention through parameterized queries
- XSS prevention through input sanitization
- Email, UUID, and URL validation
- Shop domain validation (*.myshopify.com)

### Rate Limiting
- General API: 100 requests per minute per IP
- Authentication: 10 requests per minute per IP
- Webhooks: 1000 requests per minute per shop domain

### Security Headers
All responses include:
- `Strict-Transport-Security: max-age=31536000; includeSubDomains`
- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `X-XSS-Protection: 1; mode=block`
- `Content-Security-Policy` (configured for Shopify app)
- `Referrer-Policy: strict-origin-when-cross-origin`

### CSRF Protection
- Double-submit cookie pattern
- CSRF tokens required for state-changing operations
- Safe methods (GET, HEAD, OPTIONS) exempt

### Audit Logging
All security-relevant events are logged in structured JSON format:
- Authentication events (login, logout, failures)
- Billing operations
- Plan changes
- Admin actions
- Data access

## Secure Development Practices

### Secrets Management
- All secrets stored in environment variables
- No hardcoded secrets in source code
- Minimum 32-character length for API keys
- Regular secret rotation recommended

### Database Security
- Direct database access removed from frontend
- All data access through authenticated API
- Parameterized queries prevent SQL injection
- Connection encryption enabled

### CORS Policy
- Wildcard origins not allowed
- Specific origin whitelist required
- Credentials only sent to allowed origins

## Deployment Security

### Required Environment Variables

#### Backend
```bash
# Security (REQUIRED)
SECRET_KEY=your-32-character-secret-key
AI_SERVICE_API_KEY=your-32-character-api-key

# Database (REQUIRED)
DATABASE_URL=postgresql://...

# Shopify (REQUIRED)
SHOPIFY_API_KEY=your-shopify-api-key
SHOPIFY_API_SECRET=your-shopify-secret
```

#### Frontend
```bash
# Required
NEXT_PUBLIC_SHOPIFY_API_KEY=your-shopify-api-key
BACKEND_URL=https://api.yonamark.com
NEXT_PUBLIC_API_URL=https://api.yonamark.com
```

### HTTPS Enforcement
- HTTPS required in production
- HSTS header enforces HTTPS for 1 year
- No HTTP fallback in production

### Security Monitoring
- Failed authentication attempts logged
- Rate limit violations tracked
- Audit logs retained for 90 days

## Incident Response

### Security Incident Classification

| Severity | Description | Response Time |
|----------|-------------|---------------|
| Critical | Data breach, system compromise | Immediate |
| High | Authentication bypass, privilege escalation | 4 hours |
| Medium | XSS, CSRF vulnerabilities | 24 hours |
| Low | Information disclosure, best practice violations | 7 days |

### Incident Response Steps
1. **Detect**: Monitor logs and alerts for suspicious activity
2. **Contain**: Isolate affected systems
3. **Investigate**: Determine scope and root cause
4. **Remediate**: Fix vulnerability and remove threat
5. **Recover**: Restore normal operations
6. **Document**: Record incident and lessons learned

## Compliance

### GDPR
- Data minimization practices
- Right to access and deletion
- Audit logging for data access
- 90-day data retention for logs

### Shopify App Requirements
- OAuth implementation verified
- Webhook signature validation
- Secure data handling
- App Bridge security

## Security Checklist

Before deploying to production:

- [ ] All secrets configured in environment variables
- [ ] HTTPS enabled with valid SSL certificate
- [ ] Rate limiting configured and tested
- [ ] Security headers verified
- [ ] CORS origins restricted
- [ ] Audit logging enabled
- [ ] Database connections encrypted
- [ ] Admin API keys secured
- [ ] Penetration testing completed
- [ ] Security documentation reviewed

## Contact

For security-related questions or concerns:

**Email**: security@yonamark.com  
**Response Time**: Within 24 hours

---

Last Updated: 2026-04-15
