# Authentication Flow Diagram

## User Journey

```
┌─────────────────────────────────────────────────────────────────┐
│                     User Opens Application                       │
└────────────────────────────┬────────────────────────────────────┘
                             │
                             ▼
                    ┌────────────────┐
                    │ Check Auth     │◄──── localStorage has token?
                    │ Status         │
                    └────┬───────────┘
                         │
            ┌────────────┴────────────┐
            │                         │
      YES   ▼                         ▼  NO
    ┌───────────────┐         ┌──────────────┐
    │ Validate      │         │ Redirect to  │
    │ Token with    │         │ /login       │
    │ Backend       │         └──────┬───────┘
    └────┬──────────┘                │
         │                            │
    ┌────┴─────┐                     │
    │          │                     │
VALID│    INVALID│                   │
    │          │                     │
    ▼          ▼                     ▼
┌──────┐  ┌──────────┐      ┌────────────────┐
│Access│  │Redirect  │      │  Login Form    │
│Routes│  │to /login │      │  - Username    │
└──────┘  └──────────┘      │  - Password    │
                             └────────┬───────┘
                                      │
                                      ▼
                             ┌──────────────────┐
                             │ POST /auth/login │
                             └────────┬─────────┘
                                      │
                         ┌────────────┴─────────────┐
                         │                          │
                    SUCCESS                      FAILURE
                         │                          │
                         ▼                          ▼
              ┌────────────────────┐      ┌─────────────────┐
              │ 1. Store Token     │      │ Show Error      │
              │ 2. Set User State  │      │ Message         │
              │ 3. Redirect to     │      └─────────────────┘
              │    /config         │
              └────────────────────┘
                         │
                         ▼
              ┌────────────────────┐
              │ User Can Access    │
              │ All Protected      │
              │ Routes             │
              └────────────────────┘
```

## API Request Flow

```
┌──────────────────────────────────────────────────────────────┐
│                    User Makes API Request                     │
└────────────────────────────┬─────────────────────────────────┘
                             │
                             ▼
                    ┌──────────────────┐
                    │ Axios Interceptor │
                    │ (Request)         │
                    └────────┬──────────┘
                             │
                             ▼
                  ┌──────────────────────┐
                  │ Add Authorization    │
                  │ Header:              │
                  │ Bearer <token>       │
                  └──────────┬───────────┘
                             │
                             ▼
                  ┌──────────────────────┐
                  │ Send Request to      │
                  │ Backend              │
                  └──────────┬───────────┘
                             │
                ┌────────────┴────────────┐
                │                         │
           SUCCESS                     FAILURE
                │                         │
                ▼                         ▼
       ┌──────────────┐         ┌────────────────┐
       │ Return Data  │         │ Status 401?    │
       └──────────────┘         └────────┬───────┘
                                         │
                                    YES  │  NO
                                ┌────────┴────────┐
                                │                 │
                                ▼                 ▼
                     ┌────────────────────┐  ┌──────────┐
                     │ 1. Clear Token     │  │ Return   │
                     │ 2. Redirect Login  │  │ Error    │
                     └────────────────────┘  └──────────┘
```

## Component Hierarchy

```
App (WrappedApp)
│
├─ Router
│  └─ AuthProvider (Context)
│     │
│     ├─ /login
│     │  └─ LoginRoute
│     │     ├─ If authenticated → Redirect to /config
│     │     └─ If not → Login Component
│     │
│     └─ /* (All other routes)
│        └─ App Component
│           ├─ Sidebar (with logout button)
│           ├─ TopNav
│           └─ Routes
│              ├─ / → ProtectedRoute → Dashboard
│              ├─ /emails → ProtectedRoute → Emails
│              ├─ /sessions → ProtectedRoute → Sessions
│              ├─ /vendors → ProtectedRoute → Vendors
│              ├─ /analytics → ProtectedRoute → Analytics
│              ├─ /categories → ProtectedRoute → Categories
│              ├─ /usage → ProtectedRoute → AIUsage
│              └─ /config → ProtectedRoute → Config
```

## State Management

```
AuthContext
│
├─ State
│  ├─ user: User | null
│  ├─ isAuthenticated: boolean
│  └─ isLoading: boolean
│
├─ Methods
│  ├─ login(username, password)
│  └─ logout()
│
└─ Effects
   └─ On Mount: Check localStorage for token
      ├─ If found → Validate with /auth/me
      │  ├─ Valid → Set user state
      │  └─ Invalid → Clear token
      └─ If not found → User is not authenticated
```

## Backend Authentication

```
POST /api/v1/auth/login
│
├─ Validate Credentials
│  ├─ Check username in SystemConfig
│  └─ Verify password with bcrypt
│
├─ Generate JWT Token
│  ├─ Payload: { sub: username, exp: timestamp }
│  └─ Sign with SECRET_KEY
│
└─ Return
   ├─ access_token
   ├─ token_type: "bearer"
   ├─ expires_in: 86400 (24 hours)
   └─ user: { username, role }


GET /api/v1/auth/me
│
├─ Extract Bearer Token from Header
│
├─ Decode & Verify JWT
│  ├─ Valid → Continue
│  └─ Invalid/Expired → 401 Error
│
└─ Return User Info
   └─ { username, role }
```

## Security Flow

```
Password Storage
│
└─ User Password
   └─ bcrypt.hashpw() → Stored in Database
                        (SystemConfig.admin_password_hash)

Password Verification
│
└─ Login Attempt
   └─ bcrypt.checkpw(plain_password, stored_hash)
      ├─ Match → Generate JWT
      └─ No Match → 401 Error


Token Generation
│
└─ User Authenticated
   └─ JWT Payload: { sub: username, exp: now + 24h }
      └─ jwt.encode(payload, SECRET_KEY, algorithm="HS256")
         └─ Token sent to frontend


Token Validation
│
└─ API Request
   └─ Extract Bearer Token
      └─ jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
         ├─ Valid → Process Request
         └─ Invalid/Expired → 401 Error
```
