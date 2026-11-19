from django.db import migrations


def fix_autoincrement(apps, schema_editor):
    """Reset MySQL AUTO_INCREMENT counters to max(id)+1 for key auth tables."""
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
            # AUTO_INCREMENT = 1 causes InnoDB to recompute the counter as max(id)+1
            cursor.execute(f'ALTER TABLE {table} AUTO_INCREMENT = 1')


def reverse_fix(apps, schema_editor):
    # No-op: resetting auto-increment is harmless and not reversible.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0007_wholesalebuyer'),
        ('socialaccount', '0006_alter_socialaccount_extra_data'),
        ('account', '0009_emailaddress_unique_primary_email'),
    ]

    operations = [
        migrations.RunPython(fix_autoincrement, reverse_fix),
    ]
