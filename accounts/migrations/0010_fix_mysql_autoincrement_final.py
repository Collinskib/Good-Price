from django.db import migrations


def fix_autoincrement(apps, schema_editor):
    """Set MySQL AUTO_INCREMENT to MAX(id) + 1 using an explicit integer value."""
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
            quoted = schema_editor.connection.ops.quote_name(table)
            cursor.execute(f'SELECT MAX(`id`) FROM {quoted}')
            row = cursor.fetchone()
            max_id = row[0] if row and row[0] is not None else 0
            next_id = max_id + 1
            # Use the concrete value directly; MySQL DDL does not accept placeholders.
            cursor.execute(f'ALTER TABLE {quoted} AUTO_INCREMENT = {next_id}')


def reverse_fix(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0009_fix_mysql_autoincrement_explicit'),
    ]

    operations = [
        migrations.RunPython(fix_autoincrement, reverse_fix),
    ]
