# NEXMEX Backend

Backend repository for **AssetFlow**, providing secure REST APIs, authentication, asset management, database integration, real-time updates via WebSockets, and core business logic for the application.

---

## 🚀 Features

- **Robust REST API**: Built on FastAPI with automatic OpenAPI (`/docs`) generation.
- **Role-Based Authentication**: Secure JWT-based registration, login, and authorization.
- **Asset & Resource Management**: Track asset life cycles, audits, allocations, maintenance, and search metrics.
- **Real-Time Synchronisation**: WebSocket connections integrated with Redis Pub/Sub for immediate UI updates.
- **Relational Storage**: PostgreSQL storage powered by SQLAlchemy ORM.
- **Containerized Dev Stack**: Complete Docker Compose setup including PostgreSQL, Redis, and the FastAPI application.

---

## 🛠️ Tech Stack

- **Framework**: FastAPI (Python)
- **ASGI Server**: Uvicorn
- **ORM**: SQLAlchemy
- **Database**: PostgreSQL (Production/Dev), SQLite (Testing)
- **Cache & Pub/Sub**: Redis
- **Authentication**: JWT (python-jose, passlib, bcrypt)
- **Testing**: pytest & HTTPX (for async request testing)

---

## 📂 Project Structure

```text
NEXMEXBackend/
│
├── app/                      # Main application package
│   ├── routers/              # API endpoints organized by domain
│   │   ├── __init__.py
│   │   ├── ai.py             # AI helper endpoints
│   │   ├── allocations.py    # Asset allocation endpoints
│   │   ├── assets.py         # Asset inventory endpoints
│   │   ├── audits.py         # Asset audit endpoints
│   │   ├── auth.py           # Authentications & registration
│   │   ├── bookings.py       # Resource booking endpoints
│   │   ├── logs.py           # System audit logging endpoints
│   │   ├── maintenance.py    # Asset maintenance endpoints
│   │   ├── org.py            # Organization/Workspace configuration
│   │   ├── reports.py        # Analytics & PDF reports endpoints
│   │   └── search.py         # Elastic/Indexed search queries
│   │
│   ├── auth.py               # Password hashing & JWT helpers
│   ├── config.py             # Settings (Pydantic BaseSettings)
│   ├── crud.py               # Database CRUD transactions
│   ├── database.py           # Engine & SessionLocal setup
│   ├── main.py               # App entrypoint and WebSocket routing
│   ├── models.py             # SQLAlchemy models
│   ├── schemas.py            # Pydantic schemas (validation)
│   └── websocket.py          # WebSocket ConnectionManager & Redis listener
│
├── tests/                    # Backend automated tests
│   └── test_api.py
│
├── Dockerfile                # Docker image build recipe
├── docker-compose.yml        # Docker Compose configuration for local run
├── requirements.txt          # Python project dependencies
├── run.py                    # Server startup script
├── seed.py                   # Pre-populates database with mock data
└── .gitignore                # Ignored version-controlled files
```

---

## ⚙️ Local Development Setup

### Option 1: running with Docker Compose (Recommended)

1. Make sure you have **Docker Desktop** installed.
2. Build and launch all services (PostgreSQL, Redis, and FastAPI API):
   ```bash
   docker-compose up --build
   ```
3. Once running, the API will be available at [http://localhost:8000](http://localhost:8000).
4. The interactive API documentation can be accessed at [http://localhost:8000/docs](http://localhost:8000/docs).

### Option 2: running in a Local Python Environment

1. **Clone the repository** and navigate to its folder.
2. **Create a virtual environment**:
   ```bash
   python -m venv venv
   ```
3. **Activate the virtual environment**:
   - On Windows:
     ```bash
     .\venv\Scripts\activate
     ```
   - On macOS/Linux:
     ```bash
     source venv/bin/activate
     ```
4. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```
5. **Set Environment Variables**:
   Create a `.env` file at the root or export them in your terminal:
   ```env
   DATABASE_URL=postgresql://shubham@localhost:5432/assetflow
   REDIS_URL=redis://localhost:6379/0
   JWT_SECRET=supersecretjwtkeyforassetflowhackathonproject
   ```
   *(Note: Ensure PostgreSQL and Redis are running locally on their default ports).*
6. **Seed the database (Optional)**:
   ```bash
   python seed.py
   ```
7. **Start the API server**:
   ```bash
   python run.py
   ```

---

## 🧪 Testing

Automated tests are located in the `tests/` directory and can be run using `pytest`.

```bash
# Run tests
pytest
```
*Note: The test suite uses a temporary file-based SQLite database (`test.db`) by default for isolated, clean test environments.*
