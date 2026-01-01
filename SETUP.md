# Quick Start Guide - Authentication System

## 🚀 Setup Instructions

### 1. Install Backend Dependencies

```bash
cd backend
pip install -r requirements.txt
```

**New packages added:**
- `bcrypt==4.1.2` - For password hashing
- `PyJWT==2.8.0` - For JWT token generation and validation

### 2. Set Environment Variables (Optional but Recommended)

Create or update `backend/.env`:
```env
# Add this to your existing .env file
JWT_SECRET_KEY=your-super-secret-key-change-this-in-production
```

> If not set, a default key will be used (NOT recommended for production)

### 3. Start the Backend

```bash
cd backend
python start_system.py
```

The backend will:
- Initialize database tables
- Create default admin credentials if they don't exist
  - Username: `admin`
  - Password: `admin123` (hashed with bcrypt)
- Start the FastAPI server

### 4. Start the Frontend

```bash
cd frontend
npm run dev
```

> Frontend dependencies should already be installed. No new packages were added to the frontend.

### 5. Test the Authentication

1. **Open your browser**: Navigate to `http://localhost:5173`

2. **You'll be redirected to login**: `http://localhost:5173/login`

3. **Enter credentials**:
   - Username: `admin`
   - Password: `admin123`

4. **Click "Sign In"**

5. **Success!** You'll be automatically redirected to: `http://localhost:5173/config`

6. **Try other pages**: All routes are now protected and require authentication

7. **Test logout**: Click the logout button in the sidebar (bottom)

## 📋 Verification Checklist

- [ ] Backend starts without errors
- [ ] Frontend starts without errors
- [ ] Accessing any route redirects to `/login` when not authenticated
- [ ] Login form appears with correct styling
- [ ] Login with correct credentials succeeds
- [ ] After login, redirected to `/config`
- [ ] Can navigate to other pages while authenticated
- [ ] Logout button appears in sidebar
- [ ] Clicking logout redirects to `/login`
- [ ] Cannot access protected routes after logout

## 🔧 Troubleshooting

### Backend Issues

**Error: "Import 'jwt' could not be resolved"**
```bash
cd backend
pip install PyJWT==2.8.0
```

**Error: "Import 'bcrypt' could not be resolved"**
```bash
cd backend
pip install bcrypt==4.1.2
```

**Database errors:**
```bash
# Delete the database and restart
cd backend
rm email_vendor.db  # or delete manually
python start_system.py
```

### Frontend Issues

**React errors about missing imports:**
```bash
cd frontend
npm install
npm run dev
```

**"AuthContext not found":**
- Ensure all new files were created correctly
- Check file paths match exactly

**Login doesn't redirect:**
- Open browser console (F12)
- Check for any errors
- Verify backend is running on correct port
- Check API_BASE_URL in `frontend/src/services/api.ts`

### API Connection Issues

**CORS errors:**
- Backend already configured to allow all origins
- If still seeing CORS errors, check if backend is running

**401 Unauthorized on all requests:**
- Clear browser localStorage: `localStorage.clear()` in console
- Try logging in again

**Token expires immediately:**
- Check system time on your computer
- JWT uses UTC timestamps

## 🔐 Security Recommendations

### Before Deploying to Production

1. **Change default credentials**:
   - Login with admin/admin123
   - Use the change password endpoint (can be added to UI)

2. **Set strong JWT secret**:
   ```env
   JWT_SECRET_KEY=use-a-long-random-string-here-at-least-32-characters
   ```

3. **Use environment variables**:
   ```bash
   # Generate a strong secret
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

4. **Enable HTTPS**:
   - Never send tokens over HTTP in production
   - Use proper SSL certificates

5. **Configure token expiration**:
   - Default is 24 hours
   - Adjust in `backend/app/api/auth.py`:
   ```python
   ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24  # Change this value
   ```

## 📚 Documentation

Full documentation available in:
- `AUTHENTICATION.md` - Detailed authentication documentation
- `IMPLEMENTATION_SUMMARY.md` - Summary of changes
- `AUTH_FLOW_DIAGRAM.md` - Visual flow diagrams

## 🎯 What's Next?

After verifying authentication works, you can:

1. **Customize the login page**:
   - Edit `frontend/src/pages/Login.tsx`
   - Change colors, add logo, etc.

2. **Add user profile**:
   - Create a profile page to view/edit user info
   - Allow users to change password from UI

3. **Add more security**:
   - Implement password reset
   - Add 2FA
   - Add session management

4. **Multi-user support**:
   - Add user table to database
   - Implement user registration
   - Add role-based access control

## ✅ You're All Set!

Your Email Vendor application now has:
- ✅ Complete authentication system
- ✅ Protected routes
- ✅ JWT-based security
- ✅ Auto-redirect to config page
- ✅ Logout functionality
- ✅ Beautiful login UI

Happy coding! 🎉
