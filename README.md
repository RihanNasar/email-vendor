# Email Vendor Agent System

An intelligent email management system with AI-powered categorization and automated response capabilities. The system monitors incoming emails, categorizes them by vendor, and provides analytics for email handling.

## 🌟 Features

- **Automated Email Monitoring**: Continuously monitors email inbox (configurable 10-second intervals)
- **AI-Powered Categorization**: Uses LangChain and OpenAI to intelligently categorize emails by vendor
- **Multi-Service Support**: Supports Gmail (SMTP/IMAP), Outlook API, and generic SMTP
- **Real-time Dashboard**: Modern React-based frontend for managing emails and vendors
- **Vendor Management**: Create, update, and track email vendors with custom categories
- **Analytics & Insights**: Track email volumes, response times, and AI usage patterns
- **Session Tracking**: Monitor email processing sessions with detailed metrics
- **Responsive Design**: Mobile-friendly interface with dark theme support

## 🏗️ Architecture

### Backend (FastAPI + Python)
- **Framework**: FastAPI with async support
- **Database**: PostgreSQL with SQLAlchemy ORM
- **AI/ML**: LangChain + OpenAI for email categorization
- **Email Handling**: Multi-protocol support (SMTP, IMAP, Outlook API)
- **Background Tasks**: Asyncio-based email monitoring loop
- **API**: RESTful API with OpenAPI documentation

### Frontend (React + TypeScript)
- **Framework**: React 19 with TypeScript
- **Build Tool**: Vite
- **Styling**: TailwindCSS with custom themes
- **State Management**: React hooks and context
- **Charts**: Recharts for analytics visualization
- **Routing**: React Router for SPA navigation

## 📦 Project Structure

```
emailvendor/
├── backend/
│   ├── app/
│   │   ├── agents/          # LangGraph AI agents
│   │   ├── api/             # API endpoints
│   │   ├── models/          # Database models & schemas
│   │   ├── services/        # Business logic services
│   │   ├── config.py        # Configuration management
│   │   └── main.py          # FastAPI application entry
│   ├── Dockerfile           # Backend containerization
│   └── requirements.txt     # Python dependencies
│
└── frontend/
    ├── src/
    │   ├── components/      # Reusable UI components
    │   ├── pages/           # Page components
    │   ├── services/        # API client services
    │   └── types/           # TypeScript type definitions
    ├── package.json         # Node dependencies
    └── vite.config.ts       # Vite configuration
```

## 🚀 Quick Start

### Prerequisites
- Docker Desktop (for containerized deployment)
- Node.js 18+ (for local frontend development)
- Python 3.11+ (for local backend development)
- PostgreSQL 14+ (if running without Docker)

### Environment Setup

1. Clone the repository:
```bash
git clone <repository-url>
cd emailvendor
```

2. Create backend `.env` file:
```bash
cd backend
cp .env.example .env  # Edit with your configuration
```

3. Create frontend `.env` file:
```bash
cd frontend
cp .env.example .env  # Edit with your API URL
```

### Development Mode

#### Backend
```bash
cd backend
python -m venv emailvendor
source emailvendor/Scripts/activate  # Windows
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

#### Frontend
```bash
cd frontend
pnpm install
pnpm dev
```

### Production Deployment

See [DEPLOYMENT.md](./DEPLOYMENT.md) for detailed deployment instructions.

## 🔧 Configuration

### Required Environment Variables

#### Backend (`backend/.env`)
```env
# Database
DATABASE_HOST=localhost
DATABASE_PORT=5432
DATABASE_NAME=emailvendor
DATABASE_USER=your_user
DATABASE_PASSWORD=your_password

# Email Service (choose one)
EMAIL_SERVICE_TYPE=smtp  # Options: smtp, outlook, gmail

# SMTP/IMAP (for Gmail or generic SMTP)
SMTP_SERVER=smtp.gmail.com
SMTP_PORT=587
IMAP_SERVER=imap.gmail.com
IMAP_PORT=993
EMAIL_ADDRESS=your-email@gmail.com
EMAIL_PASSWORD=your-app-password

# OpenAI API
OPENAI_API_KEY=sk-your-api-key

# Optional: Company Info
USER_NAME=Your Name
USER_POSITION=Your Position
COMPANY_NAME=Your Company

# Email Monitoring
ENABLE_EMAIL_MONITORING=true
EMAIL_CHECK_INTERVAL=10
MAX_EMAILS_PER_CHECK=50
```

#### Frontend (`frontend/.env`)
```env
VITE_API_BASE_URL=http://localhost:8000
```

## 📚 API Documentation

Once the backend is running, access the interactive API documentation at:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

### Key API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/health` | GET | Health check endpoint |
| `/api/v1/emails` | GET | List all emails with filtering |
| `/api/v1/emails/{id}` | GET | Get specific email details |
| `/api/v1/vendors` | GET/POST | Manage vendors |
| `/api/v1/categories` | GET/POST | Manage categories |
| `/api/v1/analytics` | GET | Get analytics data |
| `/api/v1/sessions` | GET | List processing sessions |
| `/api/v1/ai-usage` | GET | AI usage statistics |

## 🔐 Security

- API keys and credentials should be stored in environment variables
- Use app passwords for Gmail (not your main password)
- CORS is configured for production domains
- Database connections use connection pooling
- Secrets should never be committed to version control

## 🧪 Testing

```bash
# Backend tests
cd backend
pytest

# Frontend tests
cd frontend
pnpm test
```

## 📈 Monitoring & Health Checks

- **Health Endpoint**: `/api/v1/health` returns system status
- **Docker Health Check**: Configured with 30s interval
- **Logs**: Structured logging to stdout/stderr for container orchestration

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## 📝 License

[Add your license information here]

## 🆘 Support

For issues, questions, or contributions, please:
- Open an issue on GitHub
- Contact the development team
- Check the documentation in the `/docs` folder

## 📅 Version History

- **v7** (Current) - Latest stable release with Azure deployment
  - Enhanced email monitoring
  - Improved AI categorization
  - Mobile-responsive UI
  - Performance optimizations

## 🙏 Acknowledgments

- FastAPI for the excellent web framework
- LangChain for AI orchestration
- React team for the powerful frontend library
- All contributors and supporters
