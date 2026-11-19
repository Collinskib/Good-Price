# Generated migration for making commission_rate nullable

from django.db import migrations, models
import django.core.validators


class Migration(migrations.Migration):

    dependencies = [
        ('stores', '0001_initial'),
    ]

    operations = [
        migrations.AlterField(
            model_name='store',
            name='commission_rate',
            field=models.DecimalField(
                decimal_places=2,
                max_digits=5,
                null=True,
                blank=True,
                default=None,
                validators=[django.core.validators.MinValueValidator(0), django.core.validators.MaxValueValidator(100)],
                help_text='Commission rate as a percentage (0-100). None means use global default.'
            ),
        ),
    ]
