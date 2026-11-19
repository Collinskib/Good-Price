from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0010_fix_mysql_autoincrement_final'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='user',
            name='wholesale_approved',
        ),
    ]
