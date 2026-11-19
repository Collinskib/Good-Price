# Good Price - E-commerce Platform

A Django-based e-commerce platform with multi-role support for buyers, store owners, and platform administrators.

## Features

- **Custom User Model** with email-based authentication
- **Multi-role Support**: Users can have multiple roles (buyer, store_owner, platform_admin)
- **JWT Authentication** using djangorestframework-simplejwt
- **Google OAuth** integration for social authentication
- **Role-based Permissions**: Custom permission classes for different user roles
- **Async Task Processing** with Celery + Redis
- **Docker Compose** setup for local development
- **Comprehensive Test Suite** with pytest
- **CI/CD Pipeline** with GitHub Actions

## Project Structure

```
good_price/
├── accounts/          # User authentication and management
├── stores/            # Store management (to be implemented)
├── catalog/           # Product catalog (to be implemented)
├── orders/            # Order processing (to be implemented)
├── payments/          # Payment processing (to be implemented)
└── good_price/        # Project settings and configuration
```

## Technology Stack

- **Backend**: Django 6.0, Django REST Framework
- **Database**: MySQL 8.0
- **Cache/Queue**: Redis
- **Async Tasks**: Celery
- **Authentication**: JWT (djangorestframework-simplejwt), Google OAuth
- **Testing**: pytest, pytest-django
- **Containerization**: Docker, Docker Compose

## Setup Instructions

### Prerequisites

- Python 3.13+
- MySQL 8.0+
- Redis 7+
- Docker and Docker Compose (optional, for containerized setup)

### Local Development Setup

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd "Good Price"
   ```

2. **Create a virtual environment**
   ```bash
   python3 -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment variables**
   ```bash
   cp .env.example .env
   # Edit .env with your configuration
   ```

5. **Set up MySQL database**
   ```bash
   # Create database
   mysql -u root -p -e "CREATE DATABASE good_price CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
   ```

6. **Run migrations**
   ```bash
   python manage.py migrate
   ```

7. **Create a superuser**
   ```bash
   python manage.py createsuperuser
   ```

8. **Start Redis server**
   ```bash
   redis-server
   ```

9. **Start Celery worker**
   ```bash
   celery -A good_price worker -l info
   ```

10. **Start the development server**
    ```bash
    python manage.py runserver
    ```

### Docker Compose Setup

1. **Build and start containers**
   ```bash
   docker-compose up --build
   ```

2. **Run migrations**
   ```bash
   docker-compose exec web python manage.py migrate
   ```

3. **Create a superuser**
   ```bash
   docker-compose exec web python manage.py createsuperuser
   ```

## API Endpoints

### Authentication

- `POST /auth/register/` - User registration
- `POST /auth/login/` - User login (email or username)
- `POST /auth/logout/` - User logout
- `POST /auth/token/refresh/` - Refresh JWT token
- `POST /auth/token/verify/` - Verify JWT token
- `GET /auth/profile/` - Get user profile
- `PUT /auth/profile/` - Update user profile

### Password Management

- `POST /auth/password/reset/` - Request password reset
- `POST /auth/password/reset/confirm/` - Confirm password reset
- `POST /auth/password/change/` - Change password

### Google OAuth

- `/auth/google/` - Google OAuth endpoints

## User Roles

### Buyer
- Can browse products
- Can place orders
- Can manage their profile

### Store Owner
- Can manage stores
- Can manage products
- Can process orders
- Can also be a buyer

### Platform Admin
- Full platform access
- Can manage all users
- Can manage platform settings
- Can also be a buyer and/or store owner

## Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=. --cov-report=html

# Run specific test file
pytest tests/test_auth.py
```

## Configuration

### Environment Variables

Key environment variables (see `.env.example`):

- `SECRET_KEY` - Django secret key
- `DEBUG` - Debug mode (True/False)
- `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` - MySQL database configuration
- `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND` - Celery configuration
- `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET` - Google OAuth credentials

### JWT Settings

JWT tokens are configured with:
- Access token lifetime: 60 minutes
- Refresh token lifetime: 7 days
- Token rotation enabled
- Blacklist after rotation enabled

## Development Workflow

1. Create a feature branch
2. Make your changes
3. Run tests: `pytest`
4. Commit your changes
5. Push and create a pull request

## License

[Your License Here]

## Contributing

[Your Contributing Guidelines Here]