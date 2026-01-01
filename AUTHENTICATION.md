# Authentication System

This document describes the authentication system implemented for the Email Vendor application.

## Overview

The application now includes a complete authentication system that protects all routes and redirects users to the config page after successful login.

## Features

- **JWT-based Authentication**: Secure token-based authentication using JSON Web Tokens
- **Password Hashing**: Passwords are securely hashed using bcrypt
- **Protected Routes**: All application routes require authentication
- **Auto-redirect**: After successful login, users are automatically redirected to the Config page
- **Token Persistence**: Authentication tokens are stored in localStorage for persistent sessions
- **Auto-logout**: Expired or invalid tokens automatically redirect users to the login page

## Default Credentials

**Username:** `admin`  
**Password:** `admin123`

> ⚠️ **Important**: Please change these credentials after first login using the change password feature.

## Backend Implementation

### New Files
- `backend/app/api/auth.py` - Authentication endpoints and JWT handling

### Authentication Endpoints

#### 1. Login
- **POST** `/api/v1/auth/login`
- **Body**: `{ "username": "admin", "password": "admin123" }`
- **Response**: 
```json
{
  "access_token": "eyJ...",
  "token_type": "bearer",
  "expires_in": 86400,
  "user": {
    "username": "admin",
    "role": "admin"
  }
}
```

#### 2. Get Current User
- **GET** `/api/v1/auth/me`
- **Headers**: `Authorization: Bearer <token>`
- **Response**: 
```json
{
  "username": "admin",
  "role": "admin"
}
```

#### 3. Change Password
- **POST** `/api/v1/auth/change-password`
- **Headers**: `Authorization: Bearer <token>`
- **Body**: 
```json
{
  "current_password": "admin123",
  "new_password": "newpassword"
}
```

#### 4. Logout
- **POST** `/api/v1/auth/logout`
- **Headers**: `Authorization: Bearer <token>`

### Dependencies Added
- `bcrypt==4.1.2` - Password hashing
- `PyJWT==2.8.0` - JWT token handling

### Configuration
Credentials are stored in the `SystemConfig` table in the database:
- Key: `admin_username` - Username for login
- Key: `admin_password_hash` - Bcrypt hashed password

The JWT secret key can be configured via environment variable:
```env
JWT_SECRET_KEY=your-secret-key-change-in-production
```

## Frontend Implementation

### New Files
- `frontend/src/pages/Login.tsx` - Login page component
- `frontend/src/contexts/AuthContext.tsx` - Authentication context provider
- `frontend/src/hooks/useAuth.ts` - Custom hook for authentication
- `frontend/src/components/ProtectedRoute.tsx` - Route protection wrapper

### Updated Files
- `frontend/src/App.tsx` - Added authentication routing and protected routes
- `frontend/src/services/api.ts` - Added authentication API methods and token interceptors

### Authentication Flow

1. **User visits application**
   - If not authenticated → Redirected to `/login`
   - If authenticated → Can access protected routes

2. **User logs in**
   - Credentials sent to `/api/v1/auth/login`
   - Token stored in localStorage
   - User redirected to `/config`

3. **API Requests**
   - Token automatically added to all API requests via axios interceptor
   - Invalid/expired tokens trigger automatic logout and redirect to login

4. **User logs out**
   - Token removed from localStorage
   - User redirected to `/login`

### Protected Routes
All routes except `/login` are protected:
- `/` - Dashboard
- `/emails` - Emails
- `/sessions` - Shipments
- `/vendors` - Vendors
- `/analytics` - Analytics
- `/categories` - Categories
- `/usage` - AI Usage
- `/config` - Settings (default redirect after login)

## Security Considerations

1. **Change Default Credentials**: Always change the default admin credentials in production
2. **JWT Secret**: Set a strong `JWT_SECRET_KEY` environment variable
3. **Token Expiration**: Tokens expire after 24 hours by default
4. **Password Requirements**: Minimum 6 characters (can be increased)
5. **HTTPS**: Always use HTTPS in production to protect tokens in transit

## Usage

### Running the Backend
```bash
cd backend
pip install -r requirements.txt
python start_system.py
```

### Running the Frontend
```bash
cd frontend
npm install
npm run dev
```

### Testing Authentication
1. Navigate to `http://localhost:5173/login`
2. Enter credentials: `admin` / `admin123`
3. Click "Sign In"
4. You'll be redirected to `/config`

## Troubleshooting

### "Could not validate credentials"
- Token may be expired or invalid
- Clear localStorage and login again

### API requests fail with 401
- Token is missing or invalid
- Check browser console for token value
- Try logging out and back in

### Login doesn't redirect
- Check browser console for errors
- Verify backend is running and accessible
- Check API_BASE_URL in `frontend/src/services/api.ts`

## Future Enhancements

- [ ] Role-based access control (RBAC)
- [ ] Multi-user support
- [ ] Password reset functionality
- [ ] Remember me functionality
- [ ] Session management dashboard
- [ ] Two-factor authentication (2FA)
- [ ] OAuth integration
