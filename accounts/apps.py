from django.apps import AppConfig
from django.db.backends.signals import connection_created
from django.db.utils import DatabaseError


_autoincrement_fixed = False


def _fix_mysql_autoincrement(sender, connection, **kwargs):
    """Reset MySQL AUTO_INCREMENT counters to MAX(id) + 1 on first DB connect."""
    global _autoincrement_fixed
    if _autoincrement_fixed or connection.vendor != 'mysql':
        return
    _autoincrement_fixed = True

    tables = (
        'auth_user',
        'socialaccount_socialaccount',
        'socialaccount_socialtoken',
        'account_emailaddress',
    )

    try:
        with connection.cursor() as cursor:
            for table in tables:
                try:
                    cursor.execute(f'SELECT MAX(`id`) FROM `{table}`')
                    row = cursor.fetchone()
                    max_id = row[0] if row and row[0] is not None else 0
                    next_id = max_id + 1
                    cursor.execute(f'ALTER TABLE `{table}` AUTO_INCREMENT = {next_id}')
                except DatabaseError:
                    # Table may not exist yet; will be handled on next connection.
                    pass
    except DatabaseError:
        # Database not yet available.
        _autoincrement_fixed = False


class AccountsConfig(AppConfig):
    name = 'accounts'
    verbose_name = 'Accounts'

    def ready(self):
        # Auto-fix MySQL auto-increment counters when the first DB connection opens,
        # preventing primary-key duplicate errors on social sign-ups.
        connection_created.connect(_fix_mysql_autoincrement)
