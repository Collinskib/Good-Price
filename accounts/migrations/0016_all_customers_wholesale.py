from django.db import migrations, models


def set_all_wholesale(apps, schema_editor):
    User = apps.get_model('accounts', 'User')
    User.objects.all().update(customer_type='wholesale')


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0015_alter_phoneotp_purpose'),
    ]

    operations = [
        migrations.AlterField(
            model_name='user',
            name='customer_type',
            field=models.CharField(
                choices=[('retail', 'Retail Customer'), ('wholesale', 'Wholesale Customer')],
                db_index=True,
                default='wholesale',
                help_text='All customers are wholesale customers',
                max_length=20,
            ),
        ),
        migrations.RunPython(set_all_wholesale, migrations.RunPython.noop),
    ]
