from django.db import migrations


def fix_autoincrement(apps, schema_editor):
    """Set MySQL AUTO_INCREMENT counters to MAX(id) + 1 for social/auth tables."""
    if schema_editor.connection.vendor != 'mysql':
        return

    tables = [
        'auth_user',
        'socialaccount_socialaccount',
        'socialaccount_socialtoken',
        'account_emailaddress',
    ]

    with schema_editor.connection.cursor() as cursor:
        for table in tables:
            cursor.execute(f'SELECT MAX(`id`) FROM `{table}`')
            row = cursor.fetchone()
            max_id = row[0] if row and row[0] is not None else 0
            next_id = max_id + 1
            cursor.execute(f'ALTER TABLE `{table}` AUTO_INCREMENT = %s', [next_id])


def reverse_fix(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0008_fix_mysql_autoincrement'),
    ]

    operations = [
        migrations.RunPython(fix_autoincrement, reverse_fix),
    ]
