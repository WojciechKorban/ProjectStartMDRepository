# PMS Phase 5 — Security Model

**Document version:** 1.0
**Date:** 2026-03-16
**Based on:** Phase 1 (Problem Analyst), Phase 2 (DDD), Phase 3 (Backend Architecture), Phase 4 (Database Schema)
**Author role:** Security Engineer
**Runtime:** Java 21 + Spring Boot 3 + Spring Security 6

---

## Table of Contents

1. [Authentication Flows](#1-authentication-flows)
   - 1.1 Registration
   - 1.2 Email Verification
   - 1.3 Login
   - 1.4 Token Refresh
   - 1.5 Logout
   - 1.6 Forgot Password
   - 1.7 Reset Password
2. [JWT Design](#2-jwt-design)
3. [Spring Security Configuration](#3-spring-security-configuration)
4. [Authorization Model](#4-authorization-model)
5. [Password Reset Lifecycle](#5-password-reset-lifecycle)
6. [Rate Limiting with Bucket4j and Redis](#6-rate-limiting-with-bucket4j-and-redis)
7. [File Access Security (Pre-signed URLs)](#7-file-access-security-pre-signed-urls)
8. [Audit Logging Strategy](#8-audit-logging-strategy)
9. [Security Risks and Mitigations](#9-security-risks-and-mitigations)
10. [Security Headers and CORS](#10-security-headers-and-cors)
11. [Key Management and Secrets](#11-key-management-and-secrets)

---

## 1. Authentication Flows

### Design Philosophy

Every flow is designed assuming the attacker has at minimum one valid user account. The threat model for a property financial system includes:

- An authenticated USER attempting to read another USER's property data by guessing or enumerating UUIDs
- An attacker who has intercepted a refresh token (e.g., from device logs or XSS)
- An attacker with access to the reset-password email link (compromised email account)
- A brute-force campaign against login from a botnet across many IPs

The flows below are designed to defeat all four threat categories.

---

### 1.1 Registration

**Endpoint:** `POST /api/v1/auth/register`
**Authentication:** PUBLIC (no token required)
**Rate limit:** 3 registrations per IP per hour

**Step-by-step sequence:**

```
1. Client sends: POST /api/v1/auth/register
   Body: { email, password, firstName, lastName }

2. Spring MVC @Valid validates request:
   - email: @NotBlank, @Email, length <= 254 characters
   - password: @NotBlank, @Size(min=12, max=72)
     [Note: Phase 3 specifies min=8; Phase 5 raises this to min=12 per security standard]
   - firstName, lastName: @NotBlank
   If validation fails → 400 with field error list

3. Rate limit check (Bucket4j, keyed on IP address):
   If exceeded → 429 Too Many Requests with Retry-After header

4. Normalize email: lowercase, trim whitespace

5. Duplicate email check:
   SELECT 1 FROM identity.user_accounts WHERE email = :email
   (Index: ix_user_accounts_email_active covers active accounts;
    also need to check soft-deleted accounts to prevent re-registration)
   If duplicate → 409 Conflict { "code": "EMAIL_ALREADY_REGISTERED" }
   [Note: This reveals that the email is known. The alternative is to send a silent
    "you already have an account" email. V1 uses 409 for UX clarity; V2 consider silent email]

6. Hash password:
   BCryptPasswordEncoder(strength=12).encode(password)
   [BCrypt is the constraint per technology specification; Argon2 would be preferred
    but Phase 3 specifies BCrypt(12)]

7. Generate email verification token:
   String rawToken = UUID.randomUUID().toString(); // 128 bits of randomness via SecureRandom
   String tokenHash = sha256Hex(rawToken);          // stored in DB
   Instant expiresAt = Instant.now().plus(24, HOURS);

8. Database writes (single @Transactional block):
   INSERT INTO identity.user_accounts
     (id, email, password_hash, role, status, first_name, last_name, created_at)
   VALUES
     (gen_random_uuid(), :email, :hash, 'USER', 'PENDING_VERIFICATION', :firstName, :lastName, now());

   INSERT INTO identity.email_verification_tokens
     (id, user_id, token_hash, expires_at, created_at)
   VALUES
     (gen_random_uuid(), :userId, :tokenHash, :expiresAt, now());

9. Publish UserRegisteredEvent to transactional outbox:
   INSERT INTO shared.outbox_events (event_type, aggregate_type, aggregate_id, payload, status)
   VALUES ('USER_REGISTERED', 'UserAccount', :userId, :payloadJson, 'PENDING');
   [Outbox poller sends verification email: https://app.example.com/verify-email?token={rawToken}]

10. Write to audit log:
    INSERT INTO shared.audit_log (event_type, aggregate_type, aggregate_id, actor_user_id, payload, ip_address)
    VALUES ('USER_REGISTERED', 'UserAccount', :userId, :userId,
            '{"email":":email"}', :ipAddress);

11. Return 201 Created:
    Body: { "message": "Registration successful. Please check your email to verify your account." }
    [No tokens returned — user must verify email before login]
```

**Error cases:**

| Condition | HTTP Status | Error Code |
|---|---|---|
| Validation failure (missing/invalid fields) | 400 | `VALIDATION_ERROR` with field details |
| Email already registered | 409 | `EMAIL_ALREADY_REGISTERED` |
| Rate limit exceeded | 429 | `RATE_LIMIT_EXCEEDED` |

**Tables read:** `identity.user_accounts` (duplicate check)
**Tables written:** `identity.user_accounts`, `identity.email_verification_tokens`, `shared.outbox_events`, `shared.audit_log`

---

### 1.2 Email Verification

**Endpoint:** `POST /api/v1/auth/verify-email`
**Authentication:** PUBLIC
**Rate limit:** 10 per IP per hour (prevent token-grinding)

```
1. Client sends: POST /api/v1/auth/verify-email
   Body: { "token": "<rawToken from email link>" }

2. Hash the received token:
   String tokenHash = sha256Hex(receivedToken);

3. Look up token in DB:
   SELECT id, user_id, expires_at, used_at
   FROM identity.email_verification_tokens
   WHERE token_hash = :tokenHash
   (Index: ix_email_verification_tokens_hash WHERE used_at IS NULL)

4. Validate token:
   a. If not found → 404 { "code": "TOKEN_INVALID" }
      [Same response whether token never existed or was already used —
       no information leakage about token state]
   b. If expires_at < NOW() → 410 Gone { "code": "TOKEN_EXPIRED" }
      [Allow expired tokens to be detected so user can request new verification email]
   c. If used_at IS NOT NULL → 410 Gone { "code": "TOKEN_ALREADY_USED" }

5. Mark token as used and activate account (single transaction):
   UPDATE identity.email_verification_tokens
   SET used_at = now()
   WHERE id = :tokenId;

   UPDATE identity.user_accounts
   SET status = 'ACTIVE', updated_at = now()
   WHERE id = :userId AND status = 'PENDING_VERIFICATION';
   [Guard: only transition from PENDING_VERIFICATION, not from SUSPENDED]

6. Write to audit log:
   INSERT INTO shared.audit_log (event_type, aggregate_type, aggregate_id, actor_user_id, payload, ip_address)
   VALUES ('EMAIL_VERIFIED', 'UserAccount', :userId, :userId, '{}', :ipAddress);

7. Return 200 OK:
   Body: { "message": "Email verified. You can now log in." }
```

**Error cases:**

| Condition | HTTP Status | Error Code |
|---|---|---|
| Token not found (never existed) | 404 | `TOKEN_INVALID` |
| Token expired | 410 | `TOKEN_EXPIRED` |
| Token already used | 410 | `TOKEN_ALREADY_USED` |

**Tables read:** `identity.email_verification_tokens`
**Tables written:** `identity.email_verification_tokens`, `identity.user_accounts`, `shared.audit_log`

---

### 1.3 Login

**Endpoint:** `POST /api/v1/auth/login`
**Authentication:** PUBLIC
**Rate limits:**
- 10 attempts per IP per 15 minutes (then lockout 15 minutes)
- 5 failed attempts per email per 15 minutes

```
1. Client sends: POST /api/v1/auth/login
   Body: { "email": "user@example.com", "password": "..." }

2. Spring MVC @Valid validates: @NotBlank @Email on email, @NotBlank on password

3. Rate limit checks (both must pass):
   a. IP-based: Bucket4j key = "rate:login:ip:{ip}" → 429 if exceeded
   b. Email-based (only on subsequent check): "rate:login:email:{email}" → 429 if exceeded

4. Normalize email: lowercase, trim

5. Look up user by email:
   SELECT id, email, password_hash, role, status
   FROM identity.user_accounts
   WHERE email = :email AND deleted_at IS NULL
   (Index: ix_user_accounts_email_active)

6. If user not found:
   BCryptPasswordEncoder.matches("dummy", DUMMY_HASH); // constant-time operation
   [CRITICAL: always run BCrypt even when user not found, to prevent timing-based
    email enumeration. A fast return when user not found leaks information.]
   Return 401 { "code": "INVALID_CREDENTIALS" }
   Write audit_log: LOGIN_FAILED with email (not userId, since user may not exist)

7. Verify password:
   boolean matches = passwordEncoder.matches(providedPassword, storedHash);
   If false:
   - Increment email-keyed rate limit bucket
   - Write audit_log: LOGIN_FAILED, email, ip
   - Return 401 { "code": "INVALID_CREDENTIALS" }
   [Same error code for wrong email AND wrong password — no username enumeration]

8. Check account status:
   If status = 'PENDING_VERIFICATION':
     Return 403 { "code": "EMAIL_NOT_VERIFIED",
                  "message": "Please verify your email address before logging in." }
   If status = 'SUSPENDED':
     Return 403 { "code": "ACCOUNT_SUSPENDED" }

9. Generate access token (RS256 JWT, 15 minute TTL):
   Claims:
   {
     "iss": "pms-api",
     "sub": "<userId UUID>",
     "aud": "pms-client",
     "iat": <now>,
     "exp": <now + 900 seconds>,
     "jti": "<UUID>",
     "email": "user@example.com",
     "role": "USER",
     "ver": 1
   }
   Signed with RSA private key (from JWT_PRIVATE_KEY env var)

10. Generate refresh token:
    String rawRefreshToken = UUID.randomUUID().toString(); // opaque, not JWT
    String refreshTokenHash = sha256Hex(rawRefreshToken);
    UUID familyId = UUID.randomUUID();                      // new family per login

11. Store refresh token in DB:
    INSERT INTO identity.refresh_tokens
      (id, user_id, token_hash, family_id, expires_at, created_at)
    VALUES
      (gen_random_uuid(), :userId, :refreshTokenHash, :familyId,
       now() + interval '30 days', now());
    [Note: phase4 schema has expires_at, revoked_at, created_at;
     family_id column must be added via Flyway migration V1.1]

12. Write audit log:
    INSERT INTO shared.audit_log (event_type, aggregate_type, aggregate_id, actor_user_id,
      payload, ip_address)
    VALUES ('LOGIN_SUCCESS', 'UserAccount', :userId, :userId,
            jsonb_build_object('userAgent', :ua), :ip);

13. Return 200 OK:
    {
      "accessToken": "<signed JWT>",
      "tokenType": "Bearer",
      "expiresIn": 900,
      "refreshToken": "<rawRefreshToken>"
    }
    [No HttpOnly cookie in V1 — see Section 2 for transport discussion]
```

**Error cases:**

| Condition | HTTP Status | Error Code |
|---|---|---|
| Missing/invalid fields | 400 | `VALIDATION_ERROR` |
| Wrong email or password | 401 | `INVALID_CREDENTIALS` |
| Email not verified | 403 | `EMAIL_NOT_VERIFIED` |
| Account suspended | 403 | `ACCOUNT_SUSPENDED` |
| Rate limit exceeded | 429 | `RATE_LIMIT_EXCEEDED` |

**Tables read:** `identity.user_accounts`
**Tables written:** `identity.refresh_tokens`, `shared.audit_log`

---

### 1.4 Token Refresh

**Endpoint:** `POST /api/v1/auth/refresh`
**Authentication:** PUBLIC (uses refresh token, not access token)
**Rate limit:** 20 attempts per userId per minute (extracted from token lookup, not JWT)

This is the most security-critical endpoint in the system. Refresh token rotation with family-based theft detection protects against token interception.

```
1. Client sends: POST /api/v1/auth/refresh
   Body: { "refreshToken": "<rawRefreshToken>" }

2. Hash the received token:
   String receivedHash = sha256Hex(receivedRefreshToken);

3. Look up token in DB (must use SELECT FOR UPDATE to prevent race conditions):
   SELECT id, user_id, family_id, expires_at, revoked_at, used_at
   FROM identity.refresh_tokens
   WHERE token_hash = :receivedHash
   FOR UPDATE;
   [Index: ix_refresh_tokens_hash — NOTE: the phase 4 index is WHERE revoked_at IS NULL;
    for theft detection we need to find REVOKED tokens too, so query without the partial index
    hint, or maintain a separate full-table lookup]

4. If token not found in DB at all:
   Return 401 { "code": "INVALID_REFRESH_TOKEN" }

5. THEFT DETECTION — Critical security check:
   If token.revoked_at IS NOT NULL OR token.used_at IS NOT NULL:
     [Token was already used or revoked — this is either replay or theft]
     → Revoke entire token family:
       UPDATE identity.refresh_tokens
       SET revoked_at = now()
       WHERE family_id = :familyId AND revoked_at IS NULL;
     → Write audit log: TOKEN_THEFT_DETECTED
       INSERT INTO shared.audit_log (event_type, aggregate_type, aggregate_id, actor_user_id,
         payload, ip_address)
       VALUES ('TOKEN_THEFT_DETECTED', 'RefreshToken', :tokenId, :userId,
               jsonb_build_object('familyId', :familyId, 'ip', :ip), :ip);
     → Return 401 { "code": "SESSION_INVALIDATED",
                    "message": "Security alert: all sessions have been invalidated." }

6. Check expiry:
   If token.expires_at < NOW():
     UPDATE identity.refresh_tokens SET revoked_at = now() WHERE id = :tokenId;
     Return 401 { "code": "REFRESH_TOKEN_EXPIRED" }

7. Load user account to get current role (role may have changed since last login):
   SELECT id, email, role, status FROM identity.user_accounts WHERE id = :userId;
   If status != 'ACTIVE':
     Revoke this token; return 403

8. Mark old token as used (rotation — old token cannot be reused):
   UPDATE identity.refresh_tokens
   SET used_at = now(), revoked_at = now()
   WHERE id = :tokenId;
   [Setting both used_at and revoked_at: used_at records when rotation happened,
    revoked_at ensures the index WHERE revoked_at IS NULL excludes it]

9. Generate new access token (RS256 JWT, 15 min TTL):
   Same claims structure as in 1.3 step 9, with fresh iat/exp/jti

10. Generate new refresh token (same family_id — preserves the rotation chain):
    String newRawToken = UUID.randomUUID().toString();
    String newHash = sha256Hex(newRawToken);
    INSERT INTO identity.refresh_tokens
      (id, user_id, token_hash, family_id, expires_at, created_at)
    VALUES
      (gen_random_uuid(), :userId, :newHash, :familyId,
       now() + interval '30 days', now());
    [Family ID is INHERITED from the old token — this links the whole chain]

11. Return 200:
    {
      "accessToken": "<new JWT>",
      "tokenType": "Bearer",
      "expiresIn": 900,
      "refreshToken": "<newRawToken>"
    }
```

**Why family-based theft detection works:**

When an attacker steals a refresh token and uses it before the legitimate client, they receive a new token. When the legitimate client then tries to use the same (now-rotated) token, step 5 detects that a used token is being presented. The system cannot know which presenter is the attacker, so it revokes all tokens in the family, forcing re-authentication. This limits the window of compromise to the interval between theft and the legitimate client's next refresh.

**Tables read:** `identity.refresh_tokens`, `identity.user_accounts`
**Tables written:** `identity.refresh_tokens`, `shared.audit_log`

---

### 1.5 Logout

**Endpoint:** `POST /api/v1/auth/logout`
**Authentication:** USER (valid access token required in Authorization header)

```
Single-device logout:
1. Client sends: POST /api/v1/auth/logout
   Headers: Authorization: Bearer <accessToken>
   Body: { "refreshToken": "<rawRefreshToken>" }

2. JwtAuthenticationFilter validates access token → establishes SecurityContext

3. Extract userId from JWT claims (sub claim)

4. Hash the provided refresh token:
   String receivedHash = sha256Hex(receivedRefreshToken);

5. Look up and validate ownership:
   SELECT id, user_id FROM identity.refresh_tokens
   WHERE token_hash = :receivedHash AND revoked_at IS NULL;
   [Verify that token.user_id == authenticated userId — prevents one user revoking
    another user's tokens]
   If not found or user_id mismatch → 404 (token not found or not owned)

6. Revoke the token:
   UPDATE identity.refresh_tokens
   SET revoked_at = now()
   WHERE id = :tokenId;

7. Return 204 No Content

---

All-device logout (logout-all):
POST /api/v1/auth/logout-all
Headers: Authorization: Bearer <accessToken>

1. Validate JWT → extract userId
2. Revoke all active refresh tokens for user:
   UPDATE identity.refresh_tokens
   SET revoked_at = now()
   WHERE user_id = :userId AND revoked_at IS NULL;
   (Index: ix_refresh_tokens_user_active)
3. Return 204 No Content
```

**Note on access token revocation:** The 15-minute access token cannot be individually revoked in V1 (no token blacklist). After logout, the access token remains technically valid until expiry. This is an accepted trade-off for stateless JWT systems. Mitigated by the short 15-minute TTL. A token blacklist using Redis can be added in V2 using the `jti` claim as the revocation key.

**Tables read:** `identity.refresh_tokens`
**Tables written:** `identity.refresh_tokens`

---

### 1.6 Forgot Password

**Endpoint:** `POST /api/v1/auth/forgot-password`
**Authentication:** PUBLIC
**Rate limit:** 3 attempts per IP+email per hour

```
1. Client sends: POST /api/v1/auth/forgot-password
   Body: { "email": "user@example.com" }

2. Rate limit check on IP + normalized email composite key

3. ALWAYS return 200 immediately after rate limit check, regardless of whether the
   email exists. The actual work happens asynchronously.
   Response: 200 { "message": "If an account exists for this email, a reset link has been sent." }
   [Returning 200 unconditionally is the ONLY mechanism that prevents email enumeration.
    Any different response path (timing or body) for existing vs non-existing email leaks data]

4. Asynchronously (or in background after response committed):
   a. Look up user by email (lowercase):
      SELECT id FROM identity.user_accounts
      WHERE email = :email AND status = 'ACTIVE' AND deleted_at IS NULL;
      If not found → stop here (no email sent, no DB write)

   b. Invalidate any existing unused reset tokens for this user:
      UPDATE identity.password_reset_tokens
      SET used_at = now()
      WHERE user_id = :userId AND used_at IS NULL;
      [One active token at a time — prevents token accumulation if user spams the endpoint]

   c. Generate new reset token:
      byte[] randomBytes = new byte[32];
      new SecureRandom().nextBytes(randomBytes);
      String rawToken = Base64.getUrlEncoder().withoutPadding().encodeToString(randomBytes);
      String tokenHash = sha256Hex(rawToken);
      Instant expiresAt = Instant.now().plus(1, HOURS);  // 1 hour TTL per FR-005

   d. Store token:
      INSERT INTO identity.password_reset_tokens
        (id, user_id, token_hash, expires_at, created_at)
      VALUES
        (gen_random_uuid(), :userId, :tokenHash, :expiresAt, now());

   e. Publish PasswordResetRequestedEvent to outbox:
      Payload includes: userId, rawToken, expiresAt
      Outbox poller sends email: https://app.example.com/reset-password?token={rawToken}

   f. Write audit log:
      INSERT INTO shared.audit_log
      VALUES ('PASSWORD_RESET_REQUESTED', 'UserAccount', :userId, :userId,
              '{}', :ip);
```

**Tables read:** `identity.user_accounts`
**Tables written:** `identity.password_reset_tokens` (invalidate old), `identity.password_reset_tokens` (insert new), `shared.outbox_events`, `shared.audit_log`

---

### 1.7 Reset Password

**Endpoint:** `POST /api/v1/auth/reset-password`
**Authentication:** PUBLIC
**Rate limit:** 5 attempts per token per 15 minutes (prevent brute-force on short tokens)

```
1. Client sends: POST /api/v1/auth/reset-password
   Body: { "token": "<rawToken>", "newPassword": "<newPassword>" }

2. Validate request: @NotBlank token, @NotBlank @Size(min=12, max=72) newPassword

3. Rate limit check keyed on raw token hash (prevents brute-force of token space)

4. Hash the received token:
   String receivedHash = sha256Hex(receivedToken);

5. Look up token:
   SELECT id, user_id, expires_at, used_at
   FROM identity.password_reset_tokens
   WHERE token_hash = :receivedHash;
   (Index: ix_password_reset_tokens_hash WHERE used_at IS NULL)
   [Note: query without partial index filter — used_at IS NULL is in the WHERE clause above
    but we need to detect used tokens for step 6b]

6. Validate token:
   a. Not found → 404 { "code": "TOKEN_INVALID" }
   b. used_at IS NOT NULL → 410 { "code": "TOKEN_ALREADY_USED" }
   c. expires_at < NOW() → 410 { "code": "TOKEN_EXPIRED" }

7. IMMEDIATELY mark token as used (before password update):
   UPDATE identity.password_reset_tokens
   SET used_at = now()
   WHERE id = :tokenId;
   [Marking used FIRST prevents a race condition where two concurrent requests with
    the same token both succeed. The second request will find used_at IS NOT NULL.]

8. Hash new password:
   String newHash = BCryptPasswordEncoder(12).encode(newPassword);

9. Update password:
   UPDATE identity.user_accounts
   SET password_hash = :newHash, updated_at = now()
   WHERE id = :userId;

10. Revoke ALL refresh tokens for this user (all devices logged out):
    UPDATE identity.refresh_tokens
    SET revoked_at = now()
    WHERE user_id = :userId AND revoked_at IS NULL;
    (Index: ix_refresh_tokens_user_active)
    [Security invariant: password change = all sessions dead. An attacker who had
     a stolen session can no longer use it after the victim resets their password.]

11. Write audit log:
    INSERT INTO shared.audit_log
    VALUES ('PASSWORD_RESET_COMPLETED', 'UserAccount', :userId, :userId,
            '{}', :ip);

12. Return 200 { "message": "Password updated. Please log in with your new password." }
```

**Error cases:**

| Condition | HTTP Status | Error Code |
|---|---|---|
| Invalid/unknown token | 404 | `TOKEN_INVALID` |
| Already used token | 410 | `TOKEN_ALREADY_USED` |
| Expired token | 410 | `TOKEN_EXPIRED` |
| Password too short/weak | 400 | `VALIDATION_ERROR` |

**Tables read:** `identity.password_reset_tokens`
**Tables written:** `identity.password_reset_tokens`, `identity.user_accounts`, `identity.refresh_tokens`, `shared.audit_log`

---

## 2. JWT Design

### Access Token (RS256, 15-minute TTL)

```json
{
  "iss": "pms-api",
  "sub": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "aud": "pms-client",
  "iat": 1742122800,
  "exp": 1742123700,
  "jti": "f9e8d7c6-b5a4-3210-fedc-ba9876543210",
  "email": "owner@example.com",
  "role": "USER",
  "ver": 1
}
```

### Claims Design Decisions

**`sub` = userId (UUID), not email**

The `sub` claim is the stable identity anchor for the token. Email addresses can change; a UUID primary key never changes. Any downstream service that caches or logs the `sub` value maintains a correct reference even after an email change operation is implemented in V2.

**`role` in token (to avoid DB lookup per request)**

Every authenticated API request would require a DB round-trip if role were not in the JWT. With virtual threads and sub-millisecond DB latency this is tolerable, but the JWT claim approach is idiomatic and correct for stateless authorization. The trade-off: role changes (e.g., USER promoted to ADMIN) do not take effect until the current access token expires (up to 15 minutes). For this system, that window is acceptable. If immediate role revocation is needed in V2, use the `jti` blacklist in Redis.

**What is NOT in the JWT:**

- Property IDs or lists of owned resources — JWTs are sent on every request and growing them with resource lists creates bloat, stale-data problems, and would require token re-issuance on every property creation
- Permissions lists — RBAC is two roles only; a full permissions list is unnecessary and creates maintenance overhead
- Name or phone — PII minimization; these are not needed for authorization decisions
- Password hash — obviously never
- The refresh token — the refresh token is returned in the response body separately

**`jti` (JWT ID) for future revocation**

The `jti` is a unique UUID per token. In V1 it is not actively used (no blacklist). In V2, a logout can write `jti` to a Redis set with TTL = remaining token lifetime. The `JwtAuthenticationFilter` checks Redis for blacklisted `jti` values. This enables true immediate logout even before token expiry.

**`ver` (version) for credential rotation**

When the RSA key pair is rotated, all tokens signed with the old key must be rejected. The `ver` field allows gradual key rotation: the new key issues `ver=2` tokens; the filter accepts both during the overlap window; old-key tokens expire naturally within 15 minutes.

### Signing Algorithm: RS256 (Asymmetric)

```
Private key (JWT_PRIVATE_KEY env var):
  - Held exclusively by the auth service (IdentityModule)
  - Used only to SIGN new tokens
  - Never exposed to other modules or services

Public key (JWT_PUBLIC_KEY env var):
  - Used to VERIFY token signatures
  - Can be distributed to future microservices without exposing the signing secret
  - In V2: served at /.well-known/jwks.json for service discovery
```

The asymmetric choice matters for the modular monolith to microservices migration path described in Phase 3. When the ProfitabilityModule is extracted to a separate service, it needs to verify JWTs without calling back to the identity service. With RS256, the public key can be embedded in each service's configuration or fetched from the JWKS endpoint.

### Refresh Token Design

The refresh token is intentionally NOT a JWT:

- It is a 256-bit random value (UUID.randomUUID() provides 122 bits; for additional entropy use `new SecureRandom().nextBytes(32)` and Base64URL-encode)
- It has no structure, no claims, no expiry embedded in it
- Its validity is entirely determined by the database record
- Stored as SHA-256 hash in `identity.refresh_tokens.token_hash`
- The plain token is returned to the client exactly once in the login/refresh response body
- The token can be immediately revoked by updating the DB record — unlike a JWT

**Transport decision: Response body JSON vs HttpOnly cookie**

| Option | Pros | Cons |
|---|---|---|
| Response body JSON (V1 choice) | Simple; works for mobile clients, SPAs, and server-side clients equally | Requires JS to store the token; vulnerable to XSS if token is stored in localStorage |
| HttpOnly cookie | XSS-proof for refresh token; browser manages expiry | CSRF must be mitigated; cross-origin complexity; does not work well for native mobile apps |

V1 recommendation: return in response body and document that the client must store the refresh token in a secure location (for SPAs: use `sessionStorage` or in-memory state, not `localStorage`). HttpOnly cookie is the V2 upgrade path for browser-only clients.

### Key Management

```bash
# Generate RSA 2048-bit key pair
openssl genrsa -out pms-private.pem 2048
openssl rsa -in pms-private.pem -pubout -out pms-public.pem

# Convert to single-line format for env var
JWT_PRIVATE_KEY=$(cat pms-private.pem | base64 -w 0)
JWT_PUBLIC_KEY=$(cat pms-public.pem | base64 -w 0)
```

---

## 3. Spring Security Configuration

### SecurityConfig

```java
package com.pms.identity.infrastructure.security;

import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.security.config.annotation.method.configuration.EnableMethodSecurity;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configuration.EnableWebSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.authentication.UsernamePasswordAuthenticationFilter;
import org.springframework.web.cors.CorsConfiguration;
import org.springframework.web.cors.CorsConfigurationSource;
import org.springframework.web.cors.UrlBasedCorsConfigurationSource;

import java.util.List;

@Configuration
@EnableWebSecurity
@EnableMethodSecurity(prePostEnabled = true)
public class SecurityConfig {

    private final JwtAuthenticationFilter jwtAuthenticationFilter;
    private final CustomAuthenticationEntryPoint authEntryPoint;
    private final CustomAccessDeniedHandler accessDeniedHandler;
    private final SecurityProperties securityProperties;

    public SecurityConfig(
            JwtAuthenticationFilter jwtAuthenticationFilter,
            CustomAuthenticationEntryPoint authEntryPoint,
            CustomAccessDeniedHandler accessDeniedHandler,
            SecurityProperties securityProperties) {
        this.jwtAuthenticationFilter = jwtAuthenticationFilter;
        this.authEntryPoint = authEntryPoint;
        this.accessDeniedHandler = accessDeniedHandler;
        this.securityProperties = securityProperties;
    }

    @Bean
    public SecurityFilterChain filterChain(HttpSecurity http) throws Exception {
        http
            // No sessions — this is a stateless JWT API
            .sessionManagement(session ->
                session.sessionCreationPolicy(SessionCreationPolicy.STATELESS))

            // Disable CSRF — stateless JWT APIs have no session cookies to protect
            // If HttpOnly cookie for refresh token is adopted in V2, re-enable CSRF
            .csrf(csrf -> csrf.disable())

            // CORS — explicit origin whitelist
            .cors(cors -> cors.configurationSource(corsConfigurationSource()))

            // URL-level authorization rules
            .authorizeHttpRequests(auth -> auth
                // Public auth endpoints — no token required
                .requestMatchers(
                    "/api/v1/auth/register",
                    "/api/v1/auth/login",
                    "/api/v1/auth/refresh",
                    "/api/v1/auth/verify-email",
                    "/api/v1/auth/forgot-password",
                    "/api/v1/auth/reset-password"
                ).permitAll()

                // JWKS endpoint for V2 key discovery (public)
                .requestMatchers("/.well-known/jwks.json").permitAll()

                // Health and metrics — restricted to internal network in prod via ingress
                .requestMatchers("/actuator/health", "/actuator/info").permitAll()
                .requestMatchers("/actuator/**").hasRole("ADMIN")

                // Audit log — ADMIN only (enforced both here and via @PreAuthorize)
                .requestMatchers("/api/v1/audit/**").hasRole("ADMIN")

                // All other endpoints require authentication
                .anyRequest().authenticated()
            )

            // JWT filter runs before Spring's UsernamePasswordAuthenticationFilter
            .addFilterBefore(jwtAuthenticationFilter,
                UsernamePasswordAuthenticationFilter.class)

            // Custom 401 and 403 handlers (return JSON, not redirect to login page)
            .exceptionHandling(ex -> ex
                .authenticationEntryPoint(authEntryPoint)
                .accessDeniedHandler(accessDeniedHandler)
            )

            // Security headers (additional headers via HeadersConfig below)
            .headers(headers -> headers
                .frameOptions(frame -> frame.deny())
                .contentTypeOptions(cto -> {})
                .httpStrictTransportSecurity(hsts -> hsts
                    .maxAgeInSeconds(31536000)
                    .includeSubDomains(true))
                // Disable X-XSS-Protection (deprecated; CSP is the correct control for APIs)
                .xssProtection(xss -> xss.disable())
            );

        return http.build();
    }

    @Bean
    public BCryptPasswordEncoder passwordEncoder() {
        // Strength 12 is the specification constraint.
        // At strength 12, BCrypt takes ~250ms per hash on a modern server,
        // which is acceptable for login but expensive under brute-force.
        // Rate limiting (Section 6) is the primary brute-force defense.
        return new BCryptPasswordEncoder(12);
    }

    @Bean
    public CorsConfigurationSource corsConfigurationSource() {
        CorsConfiguration config = new CorsConfiguration();

        // Explicit allowed origins from configuration — never wildcard in production
        config.setAllowedOrigins(securityProperties.getAllowedOrigins());
        // No wildcard; mobile apps use native HTTP and do not send Origin header

        config.setAllowedMethods(List.of("GET", "POST", "PUT", "DELETE", "OPTIONS"));
        config.setAllowedHeaders(List.of(
            "Authorization",
            "Content-Type",
            "X-Request-ID",
            "X-Correlation-ID"
        ));
        config.setExposedHeaders(List.of(
            "X-Request-ID",
            "Retry-After"  // rate limit headers
        ));
        config.setAllowCredentials(true);
        config.setMaxAge(3600L);  // preflight cache 1 hour

        UrlBasedCorsConfigurationSource source = new UrlBasedCorsConfigurationSource();
        source.registerCorsConfiguration("/api/**", config);
        return source;
    }
}
```

### JwtAuthenticationFilter

```java
package com.pms.identity.infrastructure.security;

import com.nimbusds.jose.JOSEException;
import com.nimbusds.jose.crypto.RSASSAVerifier;
import com.nimbusds.jwt.JWTClaimsSet;
import com.nimbusds.jwt.SignedJWT;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

import java.io.IOException;
import java.text.ParseException;
import java.time.Instant;
import java.util.List;
import java.util.UUID;

@Component
public class JwtAuthenticationFilter extends OncePerRequestFilter {

    private final RSASSAVerifier verifier;
    // Verifier is initialized from the RSA public key loaded via JwtKeyConfig

    public JwtAuthenticationFilter(RSASSAVerifier verifier) {
        this.verifier = verifier;
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request,
                                    HttpServletResponse response,
                                    FilterChain chain)
            throws ServletException, IOException {

        String authHeader = request.getHeader("Authorization");

        // No Authorization header — let the request proceed unauthenticated
        // The URL-level rules in SecurityConfig will reject it if auth is required
        if (authHeader == null || !authHeader.startsWith("Bearer ")) {
            chain.doFilter(request, response);
            return;
        }

        String token = authHeader.substring(7);

        try {
            SignedJWT signedJWT = SignedJWT.parse(token);

            // Verify RSA signature using public key
            if (!signedJWT.verify(verifier)) {
                // Invalid signature — do not set context; filter continues
                chain.doFilter(request, response);
                return;
            }

            JWTClaimsSet claims = signedJWT.getJWTClaimsSet();

            // Verify expiry (Nimbus parses exp as Date; convert to Instant)
            if (claims.getExpirationTime().toInstant().isBefore(Instant.now())) {
                // Expired token — do not set context
                chain.doFilter(request, response);
                return;
            }

            // Verify issuer and audience
            if (!"pms-api".equals(claims.getIssuer())) {
                chain.doFilter(request, response);
                return;
            }
            if (!claims.getAudience().contains("pms-client")) {
                chain.doFilter(request, response);
                return;
            }

            // Extract claims
            UUID userId = UUID.fromString(claims.getSubject());
            String role = claims.getStringClaim("role");

            // Build Spring Security principal
            // ROLE_ prefix is required by Spring Security for hasRole() checks
            List<SimpleGrantedAuthority> authorities =
                List.of(new SimpleGrantedAuthority("ROLE_" + role));

            // Principal holds userId UUID for use in service layer
            PmsUserPrincipal principal = new PmsUserPrincipal(userId, role, authorities);

            UsernamePasswordAuthenticationToken authentication =
                new UsernamePasswordAuthenticationToken(principal, null, authorities);
            authentication.setDetails(
                new WebAuthenticationDetails(request)); // stores remote address, session ID

            SecurityContextHolder.getContext().setAuthentication(authentication);

        } catch (ParseException | JOSEException e) {
            // Malformed token — clear context and let downstream handle 401
            SecurityContextHolder.clearContext();
        }

        chain.doFilter(request, response);
    }
}
```

### PmsUserPrincipal

```java
package com.pms.identity.infrastructure.security;

import org.springframework.security.core.GrantedAuthority;
import java.util.Collection;
import java.util.UUID;

/**
 * The authenticated principal stored in SecurityContext.
 * Accessible in any controller or service via:
 *   @AuthenticationPrincipal PmsUserPrincipal principal
 * Or via SecurityContextHolder.getContext().getAuthentication().getPrincipal()
 */
public record PmsUserPrincipal(
    UUID userId,
    String role,
    Collection<? extends GrantedAuthority> authorities
) implements org.springframework.security.core.userdetails.UserDetails {

    @Override public String getUsername() { return userId.toString(); }
    @Override public String getPassword() { return null; } // never used
    @Override public Collection<? extends GrantedAuthority> getAuthorities() { return authorities; }
    @Override public boolean isAccountNonExpired() { return true; }
    @Override public boolean isAccountNonLocked() { return true; }
    @Override public boolean isCredentialsNonExpired() { return true; }
    @Override public boolean isEnabled() { return true; }
}
```

### Custom AuthenticationEntryPoint (JSON 401)

```java
package com.pms.identity.infrastructure.security;

import com.fasterxml.jackson.databind.ObjectMapper;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.http.MediaType;
import org.springframework.security.core.AuthenticationException;
import org.springframework.security.web.AuthenticationEntryPoint;
import org.springframework.stereotype.Component;

import java.io.IOException;
import java.util.Map;

/**
 * Returns a JSON 401 response instead of the default Spring Security HTML redirect.
 * This is critical: a redirect to /login makes no sense for a REST API.
 */
@Component
public class CustomAuthenticationEntryPoint implements AuthenticationEntryPoint {

    private final ObjectMapper objectMapper;

    public CustomAuthenticationEntryPoint(ObjectMapper objectMapper) {
        this.objectMapper = objectMapper;
    }

    @Override
    public void commence(HttpServletRequest request,
                         HttpServletResponse response,
                         AuthenticationException authException) throws IOException {
        response.setStatus(HttpServletResponse.SC_UNAUTHORIZED);
        response.setContentType(MediaType.APPLICATION_JSON_VALUE);
        response.setHeader("Cache-Control", "no-store");
        objectMapper.writeValue(response.getWriter(), Map.of(
            "code", "UNAUTHORIZED",
            "message", "Authentication required"
        ));
    }
}
```

### Custom AccessDeniedHandler (JSON 403)

```java
@Component
public class CustomAccessDeniedHandler implements AccessDeniedHandler {

    private final ObjectMapper objectMapper;

    @Override
    public void handle(HttpServletRequest request,
                       HttpServletResponse response,
                       AccessDeniedException accessDeniedException) throws IOException {
        response.setStatus(HttpServletResponse.SC_FORBIDDEN);
        response.setContentType(MediaType.APPLICATION_JSON_VALUE);
        objectMapper.writeValue(response.getWriter(), Map.of(
            "code", "FORBIDDEN",
            "message", "Insufficient permissions"
        ));
    }
}
```

### JwtKeyConfig

```java
package com.pms.identity.infrastructure.security;

import com.nimbusds.jose.crypto.RSASSASigner;
import com.nimbusds.jose.crypto.RSASSAVerifier;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

import java.security.KeyFactory;
import java.security.interfaces.RSAPrivateKey;
import java.security.interfaces.RSAPublicKey;
import java.security.spec.PKCS8EncodedKeySpec;
import java.security.spec.X509EncodedKeySpec;
import java.util.Base64;

@Configuration
public class JwtKeyConfig {

    @Value("${jwt.private-key}")  // base64-encoded PEM from env var JWT_PRIVATE_KEY
    private String privateKeyBase64;

    @Value("${jwt.public-key}")   // base64-encoded PEM from env var JWT_PUBLIC_KEY
    private String publicKeyBase64;

    @Bean
    public RSAPrivateKey rsaPrivateKey() throws Exception {
        byte[] keyBytes = Base64.getDecoder().decode(privateKeyBase64);
        // Strip PEM headers if present
        String pem = new String(keyBytes)
            .replace("-----BEGIN PRIVATE KEY-----", "")
            .replace("-----END PRIVATE KEY-----", "")
            .replaceAll("\\s", "");
        byte[] derBytes = Base64.getDecoder().decode(pem);
        PKCS8EncodedKeySpec spec = new PKCS8EncodedKeySpec(derBytes);
        return (RSAPrivateKey) KeyFactory.getInstance("RSA").generatePrivate(spec);
    }

    @Bean
    public RSAPublicKey rsaPublicKey() throws Exception {
        byte[] keyBytes = Base64.getDecoder().decode(publicKeyBase64);
        String pem = new String(keyBytes)
            .replace("-----BEGIN PUBLIC KEY-----", "")
            .replace("-----END PUBLIC KEY-----", "")
            .replaceAll("\\s", "");
        byte[] derBytes = Base64.getDecoder().decode(pem);
        X509EncodedKeySpec spec = new X509EncodedKeySpec(derBytes);
        return (RSAPublicKey) KeyFactory.getInstance("RSA").generatePublic(spec);
    }

    @Bean
    public RSASSASigner jwtSigner(RSAPrivateKey privateKey) throws Exception {
        return new RSASSASigner(privateKey);
    }

    @Bean
    public RSASSAVerifier jwtVerifier(RSAPublicKey publicKey) throws Exception {
        return new RSASSAVerifier(publicKey);
    }
}
```

---

## 4. Authorization Model

### 4.1 Role-Based Access Control

The system has exactly two roles:

**`ROLE_USER`** — Standard authenticated property owner. Can manage all data scoped to properties they created. Cannot access any data created by another USER. The access boundary is the `owner_user_id` column present on `property.properties` and the `owner_user_id` column on `occupancy.tenants`.

**`ROLE_ADMIN`** — Platform administrator. Read access to all data across all users. Write scope is ambiguous (open question A-10 from Phase 1). V1 design treats ADMIN as read-write across all properties, but all ADMIN writes are recorded in the audit log with an `ADMIN_ACTION` marker.

### 4.2 Object-Level Authorization (Ownership Check)

This is the most critical security control in the system. IDOR (Insecure Direct Object Reference) vulnerabilities occur when an application uses a user-supplied identifier to access a resource without verifying the requesting user owns that resource.

**Attack scenario:** USER A has property `uuid-aaaa`. USER A knows that UUIDs are 128-bit random values. USER A tries `GET /api/v1/properties/uuid-bbbb` where `uuid-bbbb` belongs to USER B. Without an ownership check, USER A sees USER B's property financial data.

**Defense:** Every service method that accesses a property (or any resource descended from a property) MUST verify ownership before returning data or performing any write.

```java
package com.pms.shared.security;

import com.pms.shared.exception.ResourceNotFoundException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.UUID;

/**
 * PropertyAuthorizationService — the single source of truth for property ownership checks.
 *
 * SECURITY INVARIANT: For USER role, if a property exists but is not owned by the
 * requesting user, throw ResourceNotFoundException (maps to HTTP 404), NOT
 * AccessDeniedException (403).
 *
 * REASON: HTTP 403 reveals the resource exists. HTTP 404 reveals nothing.
 * An attacker enumerating UUIDs receives only 404s — they cannot distinguish
 * "property does not exist" from "property exists but belongs to someone else."
 */
@Service
public class PropertyAuthorizationService {

    private final PropertyAuthorizationRepository repository;

    public PropertyAuthorizationService(PropertyAuthorizationRepository repository) {
        this.repository = repository;
    }

    /**
     * Verifies the property exists and is owned by userId.
     * Throws ResourceNotFoundException (404) if not found or not owned.
     * Returns the property's owner_user_id for downstream use.
     *
     * Use this for all USER role access. Never catch and suppress the exception.
     */
    @Transactional(readOnly = true)
    public UUID verifyOwnership(UUID propertyId, UUID userId) {
        // For ADMIN: bypass ownership check
        // For USER: must own the property
        boolean owned = repository.existsByIdAndOwnerUserId(propertyId, userId);
        if (!owned) {
            // Do NOT distinguish between "not found" and "not owned" in the exception message
            throw new ResourceNotFoundException("Property not found");
            // ResourceNotFoundException is mapped to 404 by GlobalExceptionHandler
        }
        return userId;
    }

    /**
     * For ADMIN access: verifies only that the property exists (no ownership filter).
     * Throws ResourceNotFoundException (404) if the property does not exist.
     */
    @Transactional(readOnly = true)
    public UUID getPropertyOwner(UUID propertyId) {
        return repository.findOwnerUserIdById(propertyId)
            .orElseThrow(() -> new ResourceNotFoundException("Property not found"));
    }
}
```

**Repository implementation:**

```java
// Query: SELECT EXISTS (SELECT 1 FROM property.properties
//         WHERE id = :propertyId AND owner_user_id = :userId AND deleted_at IS NULL)
boolean existsByIdAndOwnerUserId(UUID propertyId, UUID userId);
```

**Where the check must happen:** In the SERVICE layer, not only in the controller. The controller's `@PreAuthorize` checks role (USER vs ADMIN) but NOT resource ownership. Resource ownership is checked inside the service method, before any DB read or write on the resource.

```java
// CORRECT pattern — ownership checked in service
@Service
public class MeteringService {
    @Transactional
    public MeterReadingResponse recordReading(UUID meterChainId,
                                              UUID requestingUserId,
                                              CreateMeterReadingRequest req) {
        // Step 1: Get chain and resolve property
        MeterChainJpaEntity chain = meterChainRepository.findById(meterChainId)
            .orElseThrow(() -> new ResourceNotFoundException("Meter chain not found"));

        // Step 2: Verify property ownership (throws 404 if not owned)
        propertyAuthorizationService.verifyOwnership(chain.getPropertyId(), requestingUserId);

        // Step 3: Proceed with business logic
        // ...
    }
}

// WRONG pattern — ownership only in controller annotation
// @PreAuthorize does not know about resource ownership, only roles
```

### 4.3 Authorization Matrix

| Endpoint Group | GUEST | USER | ADMIN |
|---|---|---|---|
| POST /auth/register | Allowed | Allowed | Allowed |
| POST /auth/login | Allowed | Allowed | Allowed |
| POST /auth/refresh | Allowed | Allowed | Allowed |
| POST /auth/verify-email | Allowed | Allowed | Allowed |
| POST /auth/forgot-password | Allowed | Allowed | Allowed |
| POST /auth/reset-password | Allowed | Allowed | Allowed |
| POST /auth/logout | Denied | Allowed | Allowed |
| POST /auth/logout-all | Denied | Allowed | Allowed |
| GET /auth/me | Denied | Allowed (own) | Allowed (own) |
| GET /properties | Denied | Own only | All |
| POST /properties | Denied | Allowed | Allowed |
| GET /properties/{id} | Denied | Own only → 404 if foreign | All |
| PUT /properties/{id} | Denied | Own only → 404 if foreign | Allowed |
| DELETE /properties/{id} | Denied | Own only → 404 if foreign | Allowed |
| GET /properties/{id}/equipment | Denied | Own only | All |
| POST /properties/{id}/equipment | Denied | Own only | Allowed |
| DELETE /properties/{id}/equipment/{eid} | Denied | Own only | Allowed |
| GET /properties/{id}/meter-chains | Denied | Own only | All |
| POST /properties/{id}/meter-chains | Denied | Own only | Allowed |
| GET /meter-chains/{chainId} | Denied | Own only → 404 if foreign | All |
| POST /meter-chains/{chainId}/readings | Denied | Own only | Allowed |
| POST /meter-chains/{chainId}/replace-meter | Denied | Own only | Allowed |
| GET /properties/{id}/tariffs | Denied | Own only | All |
| POST /properties/{id}/tariffs | Denied | Own only | Allowed |
| GET /properties/{id}/fixed-cost-items | Denied | Own only | All |
| POST /properties/{id}/fixed-cost-items | Denied | Own only | Allowed |
| GET /fixed-cost-items/{itemId} | Denied | Own only → 404 if foreign | All |
| POST /fixed-cost-items/{itemId}/periods | Denied | Own only | Allowed |
| GET /tenants | Denied | Own only | All |
| POST /tenants | Denied | Allowed | Allowed |
| GET /tenants/{id} | Denied | Own only → 404 if foreign | All |
| GET /properties/{id}/occupancies | Denied | Own only | All |
| POST /properties/{id}/occupancies | Denied | Own only | Allowed |
| GET /properties/{id}/contracts | Denied | Own only | All |
| POST /properties/{id}/contracts | Denied | Own only | Allowed |
| GET /contracts/{id} | Denied | Own only → 404 if foreign | All |
| POST /contracts/{id}/documents/upload-url | Denied | Own only | Allowed |
| GET /properties/{id}/profitability | Denied | Own only | All |
| POST /files/upload-url | Denied | Allowed | Allowed |
| GET /files/{fileId}/download-url | Denied | Own only → 404 if foreign | All |
| DELETE /files/{fileId} | Denied | Own only | Allowed |
| GET /api/v1/audit | Denied | Denied | Allowed |
| GET /actuator/** | Denied | Denied | Allowed |

### 4.4 Data Scoping Rules

**Rule 1: All USER list queries include `WHERE owner_user_id = :userId`**

This is enforced at the repository/query level, not just as application logic. The SQL index `ix_properties_owner_active ON property.properties (owner_user_id) WHERE deleted_at IS NULL` serves this query. No query against `property.properties` in a USER context omits this filter.

**Rule 2: Soft-deleted resources are treated as non-existent for USER**

A USER accessing a soft-deleted property receives 404, not a "deleted" response. The deleted resource's data is preserved for audit purposes but inaccessible via the standard API. ADMIN access can optionally include soft-deleted resources with a query parameter.

**Rule 3: Cross-module ID references are validated before writes**

When MeteringService records a reading, it must verify the `meterChainId` belongs to a property owned by the requesting user. This check happens via `PropertyAuthorizationService` — the MeteringModule does NOT have a direct FK to `property.properties` (cross-schema FK rule), so it must call the PropertyModule's service interface to resolve ownership.

**Rule 4: ADMIN actions are always logged**

When an ADMIN accesses data that does not belong to them, the `shared.audit_log` receives an entry with `event_type = 'ADMIN_DATA_ACCESS'` and the target property's ID. This creates a read trail for ADMIN operations.

```java
// In PropertyService.getProperty():
if (principal.role().equals("ADMIN") && !property.ownerUserId().equals(principal.userId())) {
    auditService.recordEvent(new AuditEntryRequest(
        "ADMIN_DATA_ACCESS", "Property", propertyId,
        principal.userId(), toJson(Map.of("ownerUserId", property.ownerUserId()))
    ));
}
```

---

## 5. Password Reset Lifecycle

### Token Generation

```java
// In AuthService.requestPasswordReset()
byte[] randomBytes = new byte[32];   // 256 bits of entropy
secureRandom.nextBytes(randomBytes);
String rawToken = Base64.getUrlEncoder().withoutPadding().encodeToString(randomBytes);
// Result: 43-character URL-safe Base64 string with ~256 bits of entropy

String tokenHash = DigestUtils.sha256Hex(rawToken);
// SHA-256 of the raw token; 64-character hex string stored in DB
// If the DB is breached, the attacker cannot recover raw tokens from SHA-256 hashes
// (no brute-force on 256-bit space within 1-hour window)
```

### Token Delivery

The email link format:
```
https://app.example.com/reset-password?token={rawToken}
```

The link is valid for exactly 1 hour from generation (FR-005). The frontend sends the raw token in the POST body to `/api/v1/auth/reset-password`.

### Single-Use Enforcement

The `used_at` column is the enforcement mechanism. The reset flow marks `used_at = now()` BEFORE updating the password. This is a deliberate ordering:

1. Mark used_at (token is now spent even if step 2 fails)
2. Update password
3. Revoke refresh tokens

If step 2 fails (e.g., DB error), the token is consumed but the password is not changed. The user must request a new reset. This is the correct trade-off: a consumed token that did not update the password is recoverable (re-request); a token that could be replayed after a partial failure is a security bug.

### Race Condition on Concurrent Requests

If the same reset link is clicked twice simultaneously by two browser tabs:

```sql
-- Both requests hash the same raw token and query by hash
-- Both find the same row with used_at IS NULL

-- Request 1 executes first:
UPDATE identity.password_reset_tokens SET used_at = now() WHERE id = :id;
-- used_at is now set

-- Request 2 executes:
UPDATE identity.password_reset_tokens SET used_at = now() WHERE id = :id;
-- Succeeds (UPDATE on already-updated row does not error)
-- Then checks the loaded state — sees used_at was already set
```

The solution is to use a conditional update and check affected rows:

```sql
UPDATE identity.password_reset_tokens
SET used_at = now()
WHERE id = :tokenId AND used_at IS NULL;
-- Returns 0 rows affected if already used
```

If 0 rows affected, the token was already consumed — return 410 GONE.

### One Token Per User

When a new reset is requested, all previous unused tokens for that user are invalidated:

```sql
UPDATE identity.password_reset_tokens
SET used_at = now()
WHERE user_id = :userId AND used_at IS NULL;
-- Marks ALL previous tokens as used, not just the latest
```

This prevents a scenario where an attacker receives an old reset email link (e.g., from a forwarded email) and uses it after the user has already reset their password.

---

## 6. Rate Limiting with Bucket4j and Redis

### Architecture

```
Request → RateLimitingAspect (Spring AOP) → Bucket4j → Redis → Allow/Reject
```

Bucket4j uses the token bucket algorithm. Each key (e.g., IP+email combination) has a bucket with a maximum capacity. Tokens refill at a defined rate. When the bucket is empty, the next request is rejected with HTTP 429.

Redis is used as the distributed store for bucket state. This ensures rate limits are enforced across multiple application instances (horizontal scaling).

### Dependency Configuration

```xml
<!-- pom.xml -->
<dependency>
    <groupId>com.giffing.bucket4j.spring.boot.starter</groupId>
    <artifactId>bucket4j-spring-boot-starter</artifactId>
    <version>0.12.x</version>
</dependency>
<dependency>
    <groupId>org.springframework.boot</groupId>
    <artifactId>spring-boot-starter-data-redis</artifactId>
</dependency>
```

### Rate Limit Specifications

| Endpoint | Limit | Window | Key Strategy | Enforcement |
|---|---|---|---|---|
| POST /auth/login | 10 attempts | 15 min | IP only (first pass) | 429 after 10 |
| POST /auth/login | 5 failed attempts | 15 min | email (on failure) | 429 after 5 failures |
| POST /auth/register | 3 attempts | 1 hour | IP | 429 after 3 |
| POST /auth/forgot-password | 3 attempts | 1 hour | IP + email | 429 after 3 |
| POST /auth/reset-password | 5 attempts | 15 min | token (SHA-256 key) | 429 after 5 |
| POST /auth/refresh | 20 attempts | 1 min | userId (from DB lookup) | 429 after 20 |
| POST /auth/verify-email | 10 attempts | 1 hour | IP | 429 after 10 |
| All authenticated endpoints | 200 requests | 1 min | userId (from JWT sub) | 429 after 200 |

### Redis Key Format

```
rate:login:ip:{clientIp}              → IP-level login bucket
rate:login:email:{sha256(email)}      → Per-email failed login bucket
rate:register:ip:{clientIp}           → Registration bucket
rate:forgot-pwd:ip_email:{sha256(ip+email)} → Forgot password bucket
rate:reset-pwd:token:{sha256(token)}  → Reset password token bucket
rate:refresh:user:{userId}            → Refresh token rotation bucket
rate:api:user:{userId}                → Global per-user API bucket
```

Note: email addresses are hashed in the Redis key to avoid storing PII in Redis logs.

### RateLimitConfig Bean

```java
package com.pms.shared.ratelimit;

import com.giffing.bucket4j.spring.boot.starter.config.cache.ProxyManagerWrapper;
import io.github.bucket4j.Bandwidth;
import io.github.bucket4j.BucketConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

import java.time.Duration;

@Configuration
public class RateLimitConfig {

    /**
     * Bucket configuration for login endpoint (IP-based).
     * 10 requests per 15 minutes. Refill: greedy (all tokens at once on window reset).
     */
    @Bean
    public BucketConfiguration loginIpBucketConfig() {
        return BucketConfiguration.builder()
            .addLimit(Bandwidth.builder()
                .capacity(10)
                .refillGreedy(10, Duration.ofMinutes(15))
                .build())
            .build();
    }

    /**
     * Bucket configuration for login endpoint (per-email, on failure).
     * 5 failed attempts per 15 minutes.
     */
    @Bean
    public BucketConfiguration loginEmailBucketConfig() {
        return BucketConfiguration.builder()
            .addLimit(Bandwidth.builder()
                .capacity(5)
                .refillGreedy(5, Duration.ofMinutes(15))
                .build())
            .build();
    }

    /**
     * Bucket configuration for registration.
     * 3 requests per hour.
     */
    @Bean
    public BucketConfiguration registerBucketConfig() {
        return BucketConfiguration.builder()
            .addLimit(Bandwidth.builder()
                .capacity(3)
                .refillGreedy(3, Duration.ofHours(1))
                .build())
            .build();
    }

    /**
     * Bucket configuration for general authenticated API calls.
     * 200 requests per minute per userId.
     */
    @Bean
    public BucketConfiguration apiUserBucketConfig() {
        return BucketConfiguration.builder()
            .addLimit(Bandwidth.builder()
                .capacity(200)
                .refillGreedy(200, Duration.ofMinutes(1))
                .build())
            .build();
    }
}
```

### RateLimitingFilter (for auth endpoints)

```java
package com.pms.shared.ratelimit;

import io.github.bucket4j.Bucket;
import io.github.bucket4j.ConsumptionProbe;
import jakarta.servlet.*;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.stereotype.Component;

import java.io.IOException;
import java.util.concurrent.TimeUnit;

@Component
public class RateLimitingFilter implements Filter {

    private final RateLimiterService rateLimiterService;
    private final ObjectMapper objectMapper;

    @Override
    public void doFilter(ServletRequest request, ServletResponse response,
                         FilterChain chain) throws IOException, ServletException {
        HttpServletRequest httpRequest = (HttpServletRequest) request;
        HttpServletResponse httpResponse = (HttpServletResponse) response;

        String path = httpRequest.getRequestURI();
        String clientIp = extractClientIp(httpRequest);

        // Determine the rate limit key and config based on path
        RateLimitContext ctx = rateLimiterService.getContext(path, httpRequest, clientIp);

        if (ctx != null) {
            Bucket bucket = rateLimiterService.getBucket(ctx.key(), ctx.config());
            ConsumptionProbe probe = bucket.tryConsumeAndReturnRemaining(1);

            if (!probe.isConsumed()) {
                long waitSeconds = TimeUnit.NANOSECONDS.toSeconds(probe.getNanosToWaitForRefill());
                httpResponse.setStatus(429);
                httpResponse.setHeader("Retry-After", String.valueOf(waitSeconds));
                httpResponse.setHeader("X-RateLimit-Limit", String.valueOf(ctx.limit()));
                httpResponse.setHeader("X-RateLimit-Remaining", "0");
                httpResponse.setContentType("application/json");
                objectMapper.writeValue(httpResponse.getWriter(), Map.of(
                    "code", "RATE_LIMIT_EXCEEDED",
                    "message", "Too many requests. Please try again after " + waitSeconds + " seconds.",
                    "retryAfterSeconds", waitSeconds
                ));
                return;
            }
            httpResponse.setHeader("X-RateLimit-Remaining",
                String.valueOf(probe.getRemainingTokens()));
        }

        chain.doFilter(request, response);
    }

    private String extractClientIp(HttpServletRequest request) {
        // Check X-Forwarded-For first (from load balancer/proxy)
        String xForwardedFor = request.getHeader("X-Forwarded-For");
        if (xForwardedFor != null && !xForwardedFor.isBlank()) {
            // Take the first IP in the chain (client IP before proxies)
            return xForwardedFor.split(",")[0].trim();
        }
        return request.getRemoteAddr();
    }
}
```

---

## 7. File Access Security (Pre-signed URLs)

### Threat Model for File Access

Without pre-signed URLs:
- Application receives file binary → loads into memory → serves to client: memory exhaustion, no S3 security
- Permanent S3 URLs: anyone with the URL can access the file forever, even after the user is deleted
- Guessable S3 keys: if key contains predictable parts (user ID without UUID), enumeration is possible

With pre-signed URLs:
- Application never handles binary data
- URLs expire in 15 minutes — a leaked URL is useless after expiry
- S3 bucket is private — no public access ever
- Ownership is verified in the application before generating the pre-signed URL

### Upload Flow

```
Step 1: Client requests upload URL
POST /api/v1/files/upload-url
Authorization: Bearer <accessToken>
Body: {
  "usageType": "METER_PHOTO",
  "originalFilename": "reading_2026_03_16.jpg",
  "contentType": "image/jpeg",
  "sizeBytes": 2048576
}

Step 2: Server validates
  a. Authentication: JwtAuthenticationFilter validates token
  b. Content type whitelist check:
     Allowed: ["image/jpeg", "image/png", "image/heic", "application/pdf"]
     "application/octet-stream" and wildcards are REJECTED
  c. Size limit check:
     METER_PHOTO: max 10,485,760 bytes (10MB)
     CONTRACT_DOCUMENT: max 26,214,400 bytes (25MB)
  d. usageType validation: must be in FileUsageType enum

Step 3: Server creates StoredFile record (status = PENDING):
  INSERT INTO filestorage.stored_files
    (id, owner_user_id, usage_type, s3_bucket, s3_key, original_filename,
     content_type, size_bytes, status, created_at)
  VALUES
    (gen_random_uuid(), :userId, :usageType, 'pms-files-prod',
     :s3Key, :originalFilename, :contentType, :sizeBytes, 'PENDING', now());

  S3 key format: {usageType}/{userId}/{fileId}/{sanitizedFilename}
  Example: METER_PHOTO/a1b2c3d4.../f9e8d7c6.../reading_2026_03_16.jpg
  [Path includes userId as second segment — ownership is embedded in the key.
   An attacker with a leaked key cannot trivially determine the file owner,
   but the server-side ownership check (StoredFile.ownerUserId) is the real guard]

  Filename sanitization:
  - Remove path separators (/ \ ..)
  - Keep only alphanumeric, dash, underscore, dot
  - Max 100 characters

Step 4: Server generates S3 pre-signed PUT URL:
  S3Presigner presigner = S3Presigner.create();
  PutObjectRequest putRequest = PutObjectRequest.builder()
      .bucket("pms-files-prod")
      .key(s3Key)
      .contentType(contentType)
      .contentLength(sizeBytes)  // Exact size — S3 will reject if different
      .build();

  PutObjectPresignRequest presignRequest = PutObjectPresignRequest.builder()
      .putObjectRequest(putRequest)
      .signatureDuration(Duration.ofMinutes(10))  // 10 minutes to upload
      .build();

  PresignedPutObjectRequest presigned = presigner.presignPutObject(presignRequest);
  String presignedUrl = presigned.url().toString();

Step 5: Server returns:
  200 {
    "fileId": "<UUID>",
    "uploadUrl": "<presigned S3 PUT URL>",
    "expiresAt": "<ISO-8601 timestamp, 10 minutes from now>"
  }

Step 6: Client uploads directly to S3:
  PUT <presignedUrl>
  Content-Type: image/jpeg
  Content-Length: 2048576
  Body: <binary file data>
  [Application server is NOT involved in this step]
  [S3 enforces: exact Content-Type match, Content-Length match, expiry]

Step 7: Client confirms upload
POST /api/v1/files/{fileId}/confirm
Authorization: Bearer <accessToken>

  Server actions:
  a. Load StoredFile by fileId
  b. Verify ownerUserId == authenticated userId (IDOR check)
     If mismatch → 404 (not 403)
  c. Verify status == PENDING (not already CONFIRMED)
  d. Optional: call S3 HeadObject to verify file actually exists in bucket
     This prevents confirming a file that was never uploaded
  e. Update: status = CONFIRMED, confirmed_at = now()
  f. Return 200 StoredFileResponse
```

### Download Flow

```
GET /api/v1/files/{fileId}/download-url
Authorization: Bearer <accessToken>

1. Load StoredFile by fileId
2. Verify ownerUserId == authenticated userId (or ADMIN role)
   If mismatch → 404
3. Verify status == CONFIRMED
   If PENDING or ORPHANED → 404
4. Generate pre-signed GET URL:
   GetObjectRequest getRequest = GetObjectRequest.builder()
       .bucket(storedFile.s3Bucket())
       .key(storedFile.s3Key())
       .build();
   GetObjectPresignRequest presignRequest = GetObjectPresignRequest.builder()
       .getObjectRequest(getRequest)
       .signatureDuration(Duration.ofMinutes(15))  // 15 minutes to download
       .build();
   String downloadUrl = presigner.presignGetObject(presignRequest).url().toString();

5. Return 200: { "downloadUrl": "<presigned URL>", "expiresAt": "<timestamp>" }
6. Client downloads directly from S3 (server not involved)
```

**Critical rule:** The server NEVER redirects to the pre-signed URL. It returns the URL in a JSON body. If the server redirected (302), the pre-signed URL would appear in browser history, server logs, and proxy logs.

### Orphan Cleanup

Files in PENDING status that were never confirmed represent either:
- Failed uploads (client error, timeout)
- Intentional abandonment
- Partial failures during the upload flow

These orphaned files consume S3 storage. The cleanup job:

```java
@Component
public class OrphanedFileCleanupJob {

    @Scheduled(cron = "0 */30 * * * *")  // Every 30 minutes
    @Transactional
    public void cleanupOrphanedFiles() {
        Instant cutoff = Instant.now().minus(1, ChronoUnit.HOURS);
        // Find files PENDING for more than 1 hour
        List<StoredFileJpaEntity> orphans = repository.findPendingOlderThan(cutoff);

        for (StoredFileJpaEntity orphan : orphans) {
            try {
                // Attempt S3 delete
                s3Client.deleteObject(req -> req
                    .bucket(orphan.s3Bucket())
                    .key(orphan.s3Key()));
                // Mark as orphaned in DB
                orphan.setStatus("ORPHANED");
                orphan.setOrphanedAt(Instant.now());
                repository.save(orphan);
            } catch (S3Exception e) {
                log.warn("Failed to delete orphaned file from S3: {}", orphan.getId(), e);
                // Continue to next — will retry on next run
            }
        }
    }
}
```

### S3 Bucket Policy

The S3 bucket must have ALL public access blocked. No bucket policy should grant `s3:GetObject` to `Principal: "*"`. All access is exclusively via pre-signed URLs generated by the application server after an ownership check.

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "DenyPublicAccess",
      "Effect": "Deny",
      "Principal": "*",
      "Action": "s3:*",
      "Resource": [
        "arn:aws:s3:::pms-files-prod",
        "arn:aws:s3:::pms-files-prod/*"
      ],
      "Condition": {
        "Bool": {
          "aws:SecureTransport": "false"
        }
      }
    }
  ]
}
```

---

## 8. Audit Logging Strategy

### Philosophy

The audit log is a forensic record, not a debugging tool. It must be:
- **Append-only**: no UPDATE, no DELETE operations via any API
- **Complete**: every security-significant action is recorded
- **Durable**: written even when the triggering transaction rolls back (for security events)
- **Queryable**: ADMIN can search by aggregate, actor, time range, and event type

### Audit Log Schema (from Phase 4)

```sql
CREATE TABLE shared.audit_log (
    id              UUID         NOT NULL DEFAULT gen_random_uuid(),
    event_type      VARCHAR(100) NOT NULL,
    aggregate_type  VARCHAR(100) NOT NULL,
    aggregate_id    UUID         NOT NULL,
    actor_user_id   UUID         NULL,        -- NULL for system actions
    before_value    JSONB        NULL,        -- NULL for CREATE events
    after_value     JSONB        NULL,        -- NULL for DELETE events
    payload         JSONB        NOT NULL,    -- full event context
    ip_address      INET         NULL,
    recorded_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT pk_audit_log PRIMARY KEY (id)
);
```

### Events to Log

| Event Type | Trigger | Actor | Aggregate Type | Fields in `payload` |
|---|---|---|---|---|
| `USER_REGISTERED` | POST /auth/register | new userId | UserAccount | email, ip, userAgent |
| `EMAIL_VERIFIED` | POST /auth/verify-email | userId | UserAccount | ip |
| `LOGIN_SUCCESS` | POST /auth/login | userId | UserAccount | ip, userAgent |
| `LOGIN_FAILED` | POST /auth/login (wrong cred) | NULL | UserAccount | email_attempted, ip, userAgent |
| `PASSWORD_RESET_REQUESTED` | POST /auth/forgot-password | userId | UserAccount | ip |
| `PASSWORD_RESET_COMPLETED` | POST /auth/reset-password | userId | UserAccount | ip |
| `TOKEN_THEFT_DETECTED` | POST /auth/refresh (used token) | userId | RefreshToken | familyId, ip, userAgent |
| `SESSIONS_REVOKED` | Password reset, logout-all | userId | UserAccount | revokedCount |
| `PROPERTY_CREATED` | POST /properties | userId | Property | name, address |
| `PROPERTY_UPDATED` | PUT /properties/{id} | userId | Property | before: {...}, after: {...} |
| `PROPERTY_DELETED` | DELETE /properties/{id} | userId | Property | name |
| `TARIFF_CREATED` | POST /properties/{id}/tariffs | userId | UtilityTariff | utilityType, ratePerUnit, validFrom |
| `TARIFF_PERIOD_CLOSED` | System (on new tariff creation) | userId | UtilityTariff | closedAt |
| `CONTRACT_CREATED` | POST /properties/{id}/contracts | userId | Contract | monthlyIncome, currency, tenantIds |
| `CONTRACT_CLOSED` | PUT /contracts/{id}/close | userId | Contract | endDate |
| `METER_READING_RECORDED` | POST /meter-chains/{id}/readings | userId | MeterReading | value, date, meterId |
| `METER_REPLACED` | POST /meter-chains/{id}/replace-meter | userId | MeterChain | oldMeterId, newMeterId |
| `FIXED_COST_PERIOD_STARTED` | POST /fixed-cost-items/{id}/periods | userId | FixedCostPeriod | amount, validFrom |
| `FILE_UPLOADED` | POST /files/{id}/confirm | userId | StoredFile | usageType, contentType, sizeBytes |
| `ADMIN_DATA_ACCESS` | ADMIN reading another user's property | adminUserId | Property | targetOwnerUserId |
| `RATE_LIMIT_EXCEEDED` | Any rate-limited endpoint | NULL | RateLimit | endpoint, key, ip |
| `ACCOUNT_SUSPENDED` | Admin action (V2) | adminUserId | UserAccount | reason |

### Implementation: Security Events vs Business Events

**Security events** (login failures, token theft) must be written EVEN IF the surrounding transaction rolls back. A failed login does not modify any transactional data — but the audit record must survive regardless.

**Business events** (property created, tariff changed) are published via the transactional outbox. They are only recorded after the transaction commits successfully.

```java
package com.pms.audit.infrastructure;

import com.pms.shared.audit.SecurityAuditWriter;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

/**
 * SecurityAuditWriter writes security-critical events directly to the audit_log table
 * using a SEPARATE, NON-TRANSACTIONAL JDBC connection.
 *
 * This ensures that login failures, token theft events, and rate limit violations
 * are persisted even if the calling method's transaction is rolled back or
 * does not exist.
 *
 * This is NOT an @Transactional class intentionally.
 */
@Component
public class DirectSecurityAuditWriter implements SecurityAuditWriter {

    // Separate DataSource or JdbcTemplate configured with autoCommit=true
    private final JdbcTemplate directJdbcTemplate;

    @Override
    public void writeSecurityEvent(String eventType, String aggregateType,
                                   UUID aggregateId, UUID actorUserId,
                                   String payloadJson, String ipAddress) {
        directJdbcTemplate.update(
            """
            INSERT INTO shared.audit_log
              (id, event_type, aggregate_type, aggregate_id,
               actor_user_id, payload, ip_address, recorded_at)
            VALUES
              (gen_random_uuid(), ?, ?, ?, ?, ?::jsonb, ?::inet, now())
            """,
            eventType, aggregateType, aggregateId,
            actorUserId, payloadJson, ipAddress
        );
    }
}
```

```java
/**
 * For business events, use the transactional outbox pattern.
 * The AuditEventOutboxListener writes to audit_log AFTER_COMMIT.
 */
@Component
public class AuditEventOutboxListener {

    @TransactionalEventListener(phase = TransactionPhase.AFTER_COMMIT)
    public void handleAuditEvent(AuditableEvent event) {
        auditService.recordEvent(event.toAuditEntryRequest());
    }
}
```

### Audit Log Access Controls

- **ADMIN only**: read access via `GET /api/v1/audit` with query parameters
- **No UPDATE, no DELETE**: the JPA entity for audit_log has `@Immutable` — Hibernate will not generate UPDATE or DELETE SQL for it
- **No soft-delete**: audit records have no `deleted_at` column
- **Retention**: 7 years (financial data legal requirement in most jurisdictions)
- **The audit log endpoint itself is audited**: every ADMIN query to the audit endpoint creates a `AUDIT_LOG_QUERIED` entry

```java
@Entity
@Table(name = "audit_log", schema = "shared")
@Immutable  // Hibernate will throw on any attempt to UPDATE or DELETE this entity
public class AuditLogJpaEntity {
    @Id
    private UUID id;
    // ... fields
    // NO setter methods — records are written once and never modified
}
```

---

## 9. Security Risks and Mitigations

### Risk Register

| # | Risk | Category | Impact | Likelihood | Mitigation Implemented | Residual Risk |
|---|---|---|---|---|---|---|
| SR-01 | JWT access token theft via network | Confidentiality | High | Low (HTTPS) | HTTPS only; 15-min TTL limits exposure window | Low: token is useless after 15 min |
| SR-02 | JWT access token theft via XSS | Confidentiality | High | Medium | 15-min TTL; Content-Security-Policy; token not in localStorage | Medium: if XSS exists, token is valid for 15 min |
| SR-03 | Refresh token theft and silent reuse | Integrity, Auth | Critical | Low | Family-based rotation: reuse detected → all sessions revoked | Low: theft detected at next legitimate refresh |
| SR-04 | Brute force on login credentials | Auth | High | High | BCrypt(12) ~250ms/attempt; rate limit 5 fails/email/15min; rate limit 10/IP/15min | Low: 5 attempts per 15 min = ~0.3/min max |
| SR-05 | Credential stuffing with leaked credential lists | Auth | High | High | Rate limit by IP; BCrypt cost factor slows per-IP attempts | Medium: distributed attacks across many IPs harder to block |
| SR-06 | Email enumeration via registration or forgot-password | Reconnaissance | Medium | High | Registration returns 409 (acceptable); forgot-password always returns 200 | Low for forgot-password; medium for registration |
| SR-07 | IDOR: USER accesses another USER's property data | Authorization | Critical | Medium | UUID v4 keys (non-sequential, 122 bits); ownership check in service layer; 404 not 403 | Low: cannot guess UUIDs; ownership checked at service layer |
| SR-08 | IDOR on resources descended from property | Authorization | Critical | Medium | Every service method resolves property ownership via PropertyAuthorizationService | Low: multi-layer defense |
| SR-09 | Password reset token interception | Auth | High | Low | Token in email only; 1-hour expiry; SHA-256 stored; single-use with immediate invalidation | Low: attacker needs email access |
| SR-10 | Password reset token replay | Auth | High | Low | Single-use enforcement: used_at set before password update; conditional update prevents race | Low: atomic single-use |
| SR-11 | Session persistence after password reset | Auth | Medium | Medium | All refresh tokens revoked on password reset (step 10 of 1.7 flow) | Low: all devices logged out |
| SR-12 | Permanent S3 URL exposure | Confidentiality | High | Medium | Pre-signed URLs with 15-min expiry; private bucket; no public access | Low: expired URL is useless |
| SR-13 | Malicious file upload (malware in S3) | Integrity | Medium | Medium | Content type whitelist; S3 bucket policy; virus scan (V2); files never executed by server | Medium: server-side execution risk eliminated; client download risk remains |
| SR-14 | Financial data tampering (meter readings) | Integrity | Critical | Low | Meter readings are IMMUTABLE (@Immutable JPA entity); audit log captures all writes | Low: no update path exists |
| SR-15 | Financial data tampering (tariffs, contracts) | Integrity | Critical | Low | Audit log with before/after values; immutable once created except valid_to close | Low: full audit trail |
| SR-16 | SQL injection | Integrity | Critical | Low | Spring Data JPA parameterized queries; no string concatenation in queries; ArchUnit prevents raw JDBC in domain layer | Low: ORM enforces parameterization |
| SR-17 | Mass assignment (binding raw request body to entity) | Integrity | High | Medium | Explicit DTO whitelist (@Valid records); DTOs never extend JPA entities | Low: controller always uses DTOs |
| SR-18 | Privilege escalation (USER → ADMIN) | Authorization | Critical | Low | Role stored in DB; included in JWT; every privileged endpoint has @PreAuthorize("hasRole('ADMIN')") | Low: role is DB-authoritative |
| SR-19 | Admin account compromise | Authorization | Critical | Low | ADMIN accounts require MFA (V2); ADMIN actions fully audited; ADMIN cannot delete audit logs | Medium: MFA not in V1 |
| SR-20 | Token family confusion (cross-user family) | Auth | High | Low | Family ID is stored with user_id; refresh validation checks user_id matches | Low: user_id mismatch detected |
| SR-21 | Tariff gap exploitation (reporting with missing tariff) | Financial | Medium | Medium | Tariff gaps surface as warnings in profitability report; not silently zero | Medium: depends on A-03 resolution |
| SR-22 | Concurrent meter reading submission (race on validation) | Integrity | Medium | Low | Unique constraint (meter_id, reading_date); SELECT FOR UPDATE on meter chain during validation | Low: DB enforces uniqueness |
| SR-23 | Path traversal in S3 object key | Integrity | High | Low | Filename sanitization (alphanumeric only); UUID-based key structure prevents traversal | Low: UUID path segments are safe |
| SR-24 | CORS misconfiguration (wildcard in production) | Confidentiality | High | Low | Explicit allowed origins from config; no wildcard; tested in security scan | Low: config-driven, no code wildcard |
| SR-25 | Security header absence (clickjacking, MIME sniff) | Various | Medium | Low | X-Frame-Options: DENY; X-Content-Type-Options: nosniff; HSTS; CSP | Low: headers configured in SecurityConfig |

### Deep Dive: SR-07 IDOR Defense

The IDOR threat is the highest-priority attack surface for a multi-tenant financial system. The defense has four layers:

**Layer 1: Non-sequential UUIDs (UUID v4)**
PostgreSQL `gen_random_uuid()` generates UUID v4 values. These are 122 bits of randomness. An attacker trying to enumerate UUIDs would need to correctly guess a 122-bit value — approximately 1 in 5.3 × 10^36 chance per guess. Sequential integer IDs (1, 2, 3...) are trivially enumerable; UUID v4 values are not.

**Layer 2: Ownership check in service layer (not just URL matching)**
The URL `/api/v1/properties/{id}` contains the property UUID. The `JwtAuthenticationFilter` only validates the JWT signature and expiry — it does NOT check if the requesting user owns the property with that UUID. The ownership check happens inside `PropertyService.getProperty()` via `PropertyAuthorizationService.verifyOwnership()`. This means even if the URL routing is misconfigured, the service layer still blocks unauthorized access.

**Layer 3: 404 not 403**
Returning 403 when a USER tries to access a foreign property would confirm "this property exists but you cannot see it." This allows an attacker to map out existing properties by observing 403 vs 404 responses. Returning 404 unconditionally means the attacker receives no confirmation of whether any property exists at all.

**Layer 4: Ownership check on all related resources**
A property's resources (meters, readings, tariffs, contracts) all inherit the property's access control. When a USER requests a meter reading by ID, the service must trace the ownership chain: `reading → meter → meter_chain → property → owner_user_id`. If any link in this chain fails the ownership check, the response is 404.

---

## 10. Security Headers and CORS

### Required HTTP Security Headers

These headers are configured in `SecurityConfig.headers()` and supplemented by a `HeaderFilter` for headers not available via Spring Security's builder:

```java
// In SecurityConfig filterChain():
.headers(headers -> headers
    // Prevent clickjacking: deny all framing
    .frameOptions(frame -> frame.deny())

    // Prevent MIME type sniffing: browser must use declared Content-Type
    .contentTypeOptions(cto -> {})  // nosniff is the default

    // HSTS: force HTTPS for 1 year including subdomains
    .httpStrictTransportSecurity(hsts -> hsts
        .maxAgeInSeconds(31536000)
        .includeSubDomains(true)
        .preload(true))

    // Disable deprecated X-XSS-Protection (CSP is the correct control)
    .xssProtection(xss -> xss.disable())

    // Referrer policy: no referrer for sensitive API endpoints
    .referrerPolicy(referrer ->
        referrer.policy(ReferrerPolicyHeaderWriter.ReferrerPolicy.NO_REFERRER))
)
```

Additional headers via `WebMvcConfigurer` or a `Filter`:

```java
// Content-Security-Policy for API-only server (no HTML, no scripts served)
response.setHeader("Content-Security-Policy", "default-src 'none'");

// Cache-Control for auth endpoints — prevent browser or proxy caching of tokens
// Applied specifically to auth endpoints:
response.setHeader("Cache-Control", "no-store, no-cache, must-revalidate");
response.setHeader("Pragma", "no-cache");
```

### Header Reference Table

| Header | Value | Purpose |
|---|---|---|
| `X-Content-Type-Options` | `nosniff` | Prevents MIME type sniffing attacks |
| `X-Frame-Options` | `DENY` | Prevents clickjacking via iframe embedding |
| `X-XSS-Protection` | `0` | Disabled (deprecated; broken in some browsers; CSP supersedes it) |
| `Strict-Transport-Security` | `max-age=31536000; includeSubDomains; preload` | Enforces HTTPS; prevents SSL strip attacks |
| `Content-Security-Policy` | `default-src 'none'` | API has no resources to serve; blocks everything |
| `Referrer-Policy` | `no-referrer` | Prevents sensitive URL data in Referer headers |
| `Cache-Control` (auth endpoints) | `no-store` | Prevents caching of authentication responses |
| `Permissions-Policy` | `geolocation=(), microphone=(), camera=()` | Disable browser features not needed by API |

### CORS Policy

```yaml
# application.yml
security:
  allowed-origins:
    - "https://app.pms.example.com"       # Production SPA
    - "https://staging.pms.example.com"   # Staging
    # Development:
  # application-dev.yml:
  allowed-origins:
    - "http://localhost:3000"
    - "http://localhost:5173"
```

CORS rules enforced:
- No wildcard `*` in `Access-Control-Allow-Origin` — ever
- Credentials are allowed (`allowCredentials: true`) because the app uses `Authorization: Bearer` headers
- Preflight responses are cached for 1 hour (`maxAge: 3600`)
- Only specific methods are allowed: `GET, POST, PUT, DELETE, OPTIONS`

---

## 11. Key Management and Secrets

### RSA Key Pair Generation

```bash
# Generate RSA 2048-bit private key in PKCS8 format (required by Java KeyFactory)
openssl genrsa -out pms-rsa-private.pem 2048
openssl pkcs8 -topk8 -inform PEM -outform PEM -nocrypt \
  -in pms-rsa-private.pem -out pms-private-pkcs8.pem

# Extract public key
openssl rsa -in pms-private-pkcs8.pem -pubout -out pms-public.pem

# Encode for environment variable storage (base64, no line breaks)
export JWT_PRIVATE_KEY=$(cat pms-private-pkcs8.pem | base64 | tr -d '\n')
export JWT_PUBLIC_KEY=$(cat pms-public.pem | base64 | tr -d '\n')
export JWT_KEY_ID="pms-key-2026-03-16"  # identifier for JWKS rotation (V2)

# Secure cleanup
shred -u pms-rsa-private.pem pms-private-pkcs8.pem pms-public.pem
```

### Spring Boot application.yml Structure

```yaml
# application.yml — base configuration (no secrets)
jwt:
  private-key: ${JWT_PRIVATE_KEY}  # injected from environment
  public-key: ${JWT_PUBLIC_KEY}    # injected from environment
  key-id: ${JWT_KEY_ID:pms-key-v1}
  access-token-ttl-seconds: 900     # 15 minutes
  refresh-token-ttl-days: 30

security:
  allowed-origins: ${CORS_ALLOWED_ORIGINS}  # comma-separated in env var

spring:
  datasource:
    url: ${DATABASE_URL}
    username: ${DATABASE_USERNAME}
    password: ${DATABASE_PASSWORD}
  data:
    redis:
      url: ${REDIS_URL}

aws:
  s3:
    bucket-name: ${S3_BUCKET_NAME}
    region: ${AWS_REGION:eu-central-1}
  # AWS credentials loaded from IAM role (EC2/ECS) — never hardcoded

mail:
  host: ${SMTP_HOST}
  port: ${SMTP_PORT:587}
  username: ${SMTP_USERNAME}
  password: ${SMTP_PASSWORD}
```

### Environment Variable Inventory

| Variable | Description | Secret? | Rotation Period |
|---|---|---|---|
| `JWT_PRIVATE_KEY` | RSA private key (base64 PEM) | Yes — critical | 1 year or on compromise |
| `JWT_PUBLIC_KEY` | RSA public key (base64 PEM) | No (public) | With private key |
| `JWT_KEY_ID` | Key identifier for JWKS `kid` | No | With key pair |
| `DATABASE_URL` | PostgreSQL JDBC URL | Yes | On compromise |
| `DATABASE_USERNAME` | DB application user | Yes | Quarterly |
| `DATABASE_PASSWORD` | DB application password | Yes — critical | Quarterly |
| `REDIS_URL` | Redis connection URL with auth | Yes | Quarterly |
| `S3_BUCKET_NAME` | S3 bucket name | No | Never |
| `AWS_ACCESS_KEY_ID` | AWS credentials (if not using IAM role) | Yes — critical | Monthly or use IAM role |
| `AWS_SECRET_ACCESS_KEY` | AWS credentials | Yes — critical | Monthly or use IAM role |
| `SMTP_USERNAME` | Email service credentials | Yes | Quarterly |
| `SMTP_PASSWORD` | Email service credentials | Yes — critical | Quarterly |
| `CORS_ALLOWED_ORIGINS` | Comma-separated allowed origins | No | On new frontend deploy |

### Secrets Management Integration Path

**V1 (Environment variables):**
- Secrets injected via environment variables in container runtime
- Docker Compose: `.env` file (never committed to git)
- Kubernetes: `Secret` objects mounted as env vars
- Risk: secrets visible in container environment listings

**V2 (AWS Secrets Manager / HashiCorp Vault):**

```java
// Spring Cloud AWS integration
@Value("${aws.secretsmanager://pms/prod/jwt-private-key}")
private String jwtPrivateKey;
```

AWS Secrets Manager provides:
- Automatic rotation with Lambda functions
- Audit trail for secret access
- Fine-grained IAM permissions for secret access
- Versioning for zero-downtime rotation

### Key Rotation Procedure

**Planned rotation (no compromise):**

```
Step 1: Generate new RSA key pair (see generation commands above)
Step 2: Store new keys in Secrets Manager as version 2
Step 3: Update application config to also accept the old public key
        (JWT verifier accepts both keys for 15-minute overlap window)
Step 4: Deploy new application version
Step 5: Wait 15 minutes (all old-key tokens expire)
Step 6: Remove old public key from config
Step 7: Deploy again to complete rotation
```

**Emergency rotation (key compromise suspected):**

```
Step 1: Generate new key pair immediately
Step 2: Deploy with ONLY the new key (old key rejected immediately)
Step 3: All existing access tokens are now invalid (users must re-authenticate)
Step 4: All refresh tokens were signed with old key — they must be verified
        with the old key on first use; issue new access tokens signed with new key
        [Note: refresh tokens are opaque UUIDs, not JWTs — they are not affected by key rotation]
Step 5: Revoke all refresh tokens for all users (emergency: force re-login)
        UPDATE identity.refresh_tokens SET revoked_at = now() WHERE revoked_at IS NULL;
Step 6: Post incident: all users re-authenticate with new key from that point
```

### V2: JWKS Endpoint

When the ProfitabilityModule or other modules are extracted to microservices, they need to verify JWTs without calling the identity service. The JWKS (JSON Web Key Set) endpoint provides the public key in standard format:

```json
// GET /.well-known/jwks.json (public endpoint)
{
  "keys": [
    {
      "kty": "RSA",
      "use": "sig",
      "alg": "RS256",
      "kid": "pms-key-2026-03-16",
      "n": "<base64url-encoded modulus>",
      "e": "AQAB"
    }
  ]
}
```

The `kid` (Key ID) claim in the JWT header must match the `kid` in the JWKS entry. This allows multiple keys to coexist during rotation.

### What Must Never Be Logged

The following values must NEVER appear in application logs, structured or otherwise:

- `password`, `password_hash`, `newPassword` — in any form
- `refreshToken` — plain token value
- `token` — password reset or email verification token values
- `JWT_PRIVATE_KEY` — environment variable value
- `DATABASE_PASSWORD`, `SMTP_PASSWORD`, `AWS_SECRET_ACCESS_KEY`
- S3 pre-signed URLs (they contain credentials embedded in query parameters)
- Full `Authorization` header value (log only the presence, not the value)
- Tenant PII (names, emails, phone numbers) in debug logs

```java
// Correct: log presence, not value
log.debug("Processing request with Authorization header present: {}",
    request.getHeader("Authorization") != null);

// Wrong: logs the token
log.debug("Processing token: {}", bearerToken);
```

Jackson must be configured to mask sensitive fields in JSON serialization used for logging:

```java
@JsonProperty(access = JsonProperty.Access.WRITE_ONLY)
private String password;

// Or use a custom Jackson module to mask fields matching patterns:
// "password", "token", "hash", "secret", "key"
```

---

## Appendix A: Schema Additions Required for Phase 5

Phase 4 schema requires the following additions for the security model defined in Phase 5:

### 1. Add `family_id` to `identity.refresh_tokens`

```sql
-- Flyway migration: V1__add_refresh_token_family.sql
ALTER TABLE identity.refresh_tokens
    ADD COLUMN family_id UUID NOT NULL DEFAULT gen_random_uuid();

-- used_at column for rotation tracking (reused token = theft detection)
ALTER TABLE identity.refresh_tokens
    ADD COLUMN used_at TIMESTAMPTZ NULL;

-- Index for family-based revocation (invalidate all tokens in a family)
CREATE INDEX ix_refresh_tokens_family
    ON identity.refresh_tokens (family_id)
    WHERE revoked_at IS NULL;

-- Update the theft detection query: needs to find used OR revoked tokens
-- The existing ix_refresh_tokens_hash (WHERE revoked_at IS NULL) must be supplemented
-- with a full-table index for the theft detection case:
CREATE INDEX ix_refresh_tokens_hash_all
    ON identity.refresh_tokens (token_hash);
-- Used when checking if a used/revoked token is being replayed
```

### 2. Add `ip_address` to `shared.audit_log`

Already present in Phase 4 schema as `ip_address INET NULL`. No change needed.

### 3. Add `before_value` and `after_value` to `shared.audit_log`

Already present in Phase 4 schema. No change needed.

### 4. Create `shared.audit_log` (consolidated location)

Phase 3 defined `audit.audit_entries` and Phase 4 defined `shared.audit_log`. These are the same table. Phase 5 uses `shared.audit_log` as the canonical location, consistent with Phase 4.

---

## Appendix B: Dependency Matrix (pom.xml additions)

Dependencies required for the security features defined in this document:

```xml
<!-- JWT: Nimbus JOSE + JWT (already specified in Phase 3) -->
<dependency>
    <groupId>com.nimbusds</groupId>
    <artifactId>nimbus-jose-jwt</artifactId>
    <version>9.40</version>
</dependency>

<!-- Rate limiting: Bucket4j with Spring Boot integration -->
<dependency>
    <groupId>com.giffing.bucket4j.spring.boot.starter</groupId>
    <artifactId>bucket4j-spring-boot-starter</artifactId>
    <version>0.12.7</version>
</dependency>

<!-- Redis: for distributed rate limit state -->
<dependency>
    <groupId>org.springframework.boot</groupId>
    <artifactId>spring-boot-starter-data-redis</artifactId>
</dependency>

<!-- AWS SDK v2: S3 pre-signed URLs (already specified in Phase 3) -->
<dependency>
    <groupId>software.amazon.awssdk</groupId>
    <artifactId>s3</artifactId>
    <version>2.25.x</version>
</dependency>

<!-- Spring Security 6 (already in Phase 3 via spring-boot-starter-security) -->

<!-- BCrypt password encoder is included in spring-security-crypto
     which is a transitive dependency of spring-boot-starter-security.
     No additional dependency required. -->

<!-- Apache Commons Codec for SHA-256 hex encoding -->
<dependency>
    <groupId>commons-codec</groupId>
    <artifactId>commons-codec</artifactId>
    <!-- Version managed by Spring Boot BOM -->
</dependency>
```

---

## Appendix C: Open Security Questions

The following security-relevant decisions remain open from Phase 1 and must be resolved before production deployment:

| # | Question | Security Impact | Recommendation |
|---|---|---|---|
| A-10 | ADMIN write vs read-only scope | ADMIN write access creates risk of mass data corruption; read-only is safer | Implement ADMIN as read-only in V1; add write scope in V2 with MFA requirement |
| A-09 | Property deletion with active tenants/meters | Soft-delete is safe; hard delete would destroy financial audit trail | Block hard delete; soft-delete only; require manual tenant/meter closure first |
| Unasked | ADMIN multi-factor authentication | ADMIN account compromise exposes all tenant data | Add TOTP-based MFA for ADMIN in V2 before any production ADMIN access |
| Unasked | GDPR data subject rights | Tenant PII (name, email, phone) must be deletable on request | Design anonymization procedure for `occupancy.tenants`; replace with placeholder on deletion request |
| Unasked | Audit log access for tenant USER | Should a USER be able to see audit events for their own properties? | Allow USER to query audit log filtered to their own properties in V2 |
| Unasked | Security incident response | No defined procedure for compromised JWT private key | Define runbook: key rotation procedure, user notification, token invalidation |
| NFR-007 | Rate limit: 10 per email per 15 min | Phase 1 NFR; Phase 5 specifies 5 per email per 15 min | Confirm: 5 is tighter and more secure; use 5 unless UX testing shows excessive false positives |
