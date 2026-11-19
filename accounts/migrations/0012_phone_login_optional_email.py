from django.db import migrations, models


def blanks_to_null(apps, schema_editor):
    User = apps.get_model('accounts', 'User')
    User.objects.filter(phone_number='').update(phone_number=None)
    User.objects.filter(email='').update(email=None)


def nulls_to_blank(apps, schema_editor):
    User = apps.get_model('accounts', 'User')
    User.objects.filter(phone_number__isnull=True).update(phone_number='')
    User.objects.filter(email__isnull=True).update(email='')


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0011_remove_user_wholesale_approved'),
    ]

    operations = [
        migrations.AlterField(
            model_name='user',
            name='email',
            field=models.EmailField(blank=True, max_length=254, null=True, unique=True),
        ),
        migrations.AlterField(
            model_name='user',
            name='phone_number',
            field=models.CharField(blank=True, default=None, max_length=50, null=True),
        ),
        migrations.RunPython(blanks_to_null, nulls_to_blank),
        migrations.AlterField(
            model_name='user',
            name='phone_number',
            field=models.CharField(blank=True, default=None, max_length=50, null=True, unique=True),
        ),
    ]
