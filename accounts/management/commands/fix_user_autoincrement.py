from django.core.management.base import BaseCommand
from django.db import connection, models
from django.contrib.auth import get_user_model


class Command(BaseCommand):
    help = 'Reset the MySQL AUTO_INCREMENT counter for the User table to max(id)+1.'

    def handle(self, *args, **options):
        User = get_user_model()
        table = User._meta.db_table
        max_id = User.objects.aggregate(m=models.Max('id'))['m'] or 0
        next_id = max_id + 1

        if connection.vendor != 'mysql':
            self.stdout.write(self.style.WARNING(
                f'This command is for MySQL; current backend is {connection.vendor}. No changes made.'
            ))
            return

        with connection.cursor() as cursor:
            cursor.execute(f'ALTER TABLE {table} AUTO_INCREMENT = %s', [next_id])

        self.stdout.write(self.style.SUCCESS(
            f'Reset {table} AUTO_INCREMENT to {next_id}'
        ))
