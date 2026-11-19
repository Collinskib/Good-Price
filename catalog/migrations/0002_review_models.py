# Generated migration for Review and ReviewResponse models

from django.db import migrations, models
import django.db.models.deletion
from django.conf import settings


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('catalog', '0001_initial'),
        ('orders', '0002_orderflag'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Review',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('rating', models.PositiveSmallIntegerField(choices=[(1, '1 - Poor'), (2, '2 - Fair'), (3, '3 - Average'), (4, '4 - Good'), (5, '5 - Excellent')], help_text='Rating from 1 to 5')),
                ('title', models.CharField(blank=True, help_text='Review title', max_length=255)),
                ('comment', models.TextField(help_text='Review text')),
                ('is_approved', models.BooleanField(default=True, help_text='Whether the review is approved and visible')),
                ('helpful_count', models.PositiveIntegerField(default=0, help_text='Number of users who found this review helpful')),
                ('created_at', models.DateTimeField(auto_now_add=True, help_text='When the review was created')),
                ('updated_at', models.DateTimeField(auto_now=True, help_text='When the review was last updated')),
                ('buyer', models.ForeignKey(help_text='User who wrote the review', on_delete=django.db.models.deletion.CASCADE, related_name='reviews', to=settings.AUTH_USER_MODEL)),
                ('product', models.ForeignKey(help_text='Product being reviewed', on_delete=django.db.models.deletion.CASCADE, related_name='reviews', to='catalog.product')),
                ('order_item', models.ForeignKey(blank=True, help_text='Order item that proves verified purchase', null=True, on_delete=django.db.models.deletion.CASCADE, related_name='reviews', to='orders.orderitem')),
            ],
            options={
                'verbose_name': 'Review',
                'verbose_name_plural': 'Reviews',
                'db_table': 'catalog_reviews',
                'ordering': ['-created_at'],
                'unique_together': {('product', 'order_item')},
            },
        ),
        migrations.CreateModel(
            name='ReviewResponse',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('response', models.TextField(help_text="Store owner's response to the review")),
                ('created_at', models.DateTimeField(auto_now_add=True, help_text='When the response was created')),
                ('updated_at', models.DateTimeField(auto_now=True, help_text='When the response was last updated')),
                ('review', models.OneToOneField(help_text='The review being responded to', on_delete=django.db.models.deletion.CASCADE, related_name='response', to='catalog.review')),
                ('responder', models.ForeignKey(help_text='Store owner who wrote the response', on_delete=django.db.models.deletion.CASCADE, related_name='review_responses', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name': 'Review Response',
                'verbose_name_plural': 'Review Responses',
                'db_table': 'catalog_review_responses',
                'ordering': ['-created_at'],
            },
        ),
    ]
