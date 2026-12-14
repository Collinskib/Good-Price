# Good Price Project - Agent Configuration

## Project Overview
This is a Django-based e-commerce platform with multi-role user support (buyer, store_owner, platform_admin), JWT authentication and async task processing with Celery.

## Technology Stack
- **Backend**: Django 6.0, Django REST Framework
- **Database**: MySQL 8.0
- **Cache/Queue**: Redis
- **Async Tasks**: Celery
- **Authentication**: Phone-number sign-in (password or SMS OTP via Africa’s Talking), JWT (djangorestframework-simplejwt)
- **Testing**: pytest, pytest-django
- **Containerization**: Docker, Docker Compose

## Build and Development Commands

### Local Development
```bash
# Activate virtual environment
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run migrations
python manage.py migrate

# Create superuser
python manage.py createsuperuser

# Start development server
python manage.py runserver

# Rebuild Tailwind CSS (compiled output: static/css/site.css)
# Run after editing classes in templates — no CDN is used anymore.
npm run build:css        # one-off build
npm run watch:css        # rebuild on change during development

# Start Celery worker
celery -A good_price worker -l info

# Start Celery beat
celery -A good_price beat -l info
```

### Docker Development
```bash
# Build and start all containers
docker-compose up --build

# Run migrations in container
docker-compose exec web python manage.py migrate

# Create superuser in container
docker-compose exec web python manage.py createsuperuser

# Stop containers
docker-compose down
```

### Testing
```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=. --cov-report=html

# Run specific test file
pytest tests/test_auth.py

# Run tests with verbose output
pytest -v
```

### Database Operations
```bash
# Create migrations
python manage.py makemigrations

# Apply migrations
python manage.py migrate

# Reset database (destructive)
python manage.py flush

# Fix MySQL AUTO_INCREMENT counters after loaddata / manual PK inserts
python manage.py fix_auto_increment --fix

# Generate thumbnails for product images uploaded before thumbnails existed
python manage.py backfill_thumbnails
```

## Environment Configuration
Key environment variables are defined in `.env`:
- `SECRET_KEY` - Django secret key
- `DEBUG` - Debug mode
- `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` - Database settings
- `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND` - Celery settings
- `REDIS_CACHE_URL` - Django cache backend (Redis if set; otherwise a shared file-based cache in `django_cache/` — the right default for cPanel shared hosting)
- `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY` - Cloudflare Turnstile for register/login human check

## Project Structure
- `accounts/` - User authentication and management
- `stores/` - Store management (to be implemented)
- `catalog/` - Product catalog (to be implemented)
- `orders/` - Order processing (to be implemented)
- `payments/` - Payment processing (to be implemented)
- `good_price/` - Project settings and configuration
- `tests/` - Test suite

## Authentication Features
- Custom User model with phone-number login (USERNAME_FIELD = phone_number)
- Multi-role support (buyer, store_owner, platform_admin)
- JWT authentication with token rotation
- Phone-number registration and login with a human check (Cloudflare Turnstile, or a checkbox fallback when no keys are configured); SMS-OTP password reset
- Role-based permission classes

## Key API Endpoints
- `POST /auth/api/otp/request/` - Request SMS verification code (login/reset)
- `POST /auth/api/register/` - Registration (name + phone + human check; `turnstile_token` when Turnstile is configured, otherwise `human_check`). Kenyan numbers only: `07…`/`01…`/`254…` are normalized to `+254XXXXXXXXX`
- `POST /auth/api/login/` - Login (phone/email/username + password)
- `POST /auth/api/login/phone/` - Login by phone number + human check (no password, no code)
- `POST /auth/api/password/reset/phone/` - Password reset via SMS code
- `POST /auth/api/logout/` - User logout
- `POST /auth/token/refresh/` - Refresh JWT token
- `GET /auth/profile/` - Get user profile
- `PUT /auth/profile/` - Update user profile

## Deployment (cPanel shared hosting)
- Entry point: `passenger_wsgi.py` (cPanel → Setup Python App)
- No Redis / no Celery workers on shared hosting: leave `REDIS_CACHE_URL` unset
  (file-based cache is used and shared across Passenger workers) and keep
  `CELERY_TASK_ALWAYS_EAGER=True` so tasks run inline
- Build CSS before uploading (`npm run build:css` → `static/css/site.css`), then
  run `python manage.py collectstatic` on the server
- After deploy: `python manage.py migrate` and `python manage.py backfill_thumbnails` (use `--force` when switching existing thumbnails to the current WebP format)
- Restart app: `touch tmp/restart.txt` in the app root

## CI/CD
GitHub Actions workflow in `.github/workflows/ci.yml` runs:
- Database migrations
- Test suite with coverage
- Code coverage reporting to Codecov