"""
Fix MySQL AUTO_INCREMENT counters that have fallen behind the actual MAX(id) values.

This usually happens after rows are inserted with explicit primary-key values
(e.g. fixtures, loaddata, manual SQL, or a seed script) without MySQL's
AUTO_INCREMENT counter being advanced to match.

Usage:
    python manage.py fix_auto_increment          # report only
    python manage.py fix_auto_increment --fix    # report and apply fixes
"""
from django.core.management.base import BaseCommand
from django.db import connection
from django.db.utils import DatabaseError


class Command(BaseCommand):
    help = 'Detect and fix MySQL AUTO_INCREMENT counters that are out of sync with MAX(id).'

    def add_arguments(self, parser):
        parser.add_argument(
            '--fix',
            action='store_true',
            help='Apply the corrective ALTER TABLE statements automatically.',
        )

    def handle(self, *args, **options):
        do_fix = options['fix']

        if connection.vendor != 'mysql':
            self.stdout.write(
                self.style.WARNING(
                    f'Backend is {connection.vendor}, not MySQL. This command is a no-op.'
                )
            )
            return

        # Tables that are known to get out of sync after data loads / imports.
        # These all have a single-column integer primary key named `id`.
        tables = (
            'auth_user',
            'socialaccount_socialaccount',
            'socialaccount_socialtoken',
            'socialaccount_socialapp',
            'account_emailaddress',
            'django_admin_log',
        )

        self.stdout.write(self.style.NOTICE(f'Checking {len(tables)} tables...'))
        out_of_sync = []

        with connection.cursor() as cursor:
            for table in tables:
                try:
                    cursor.execute(
                        """
                        SELECT AUTO_INCREMENT
                        FROM information_schema.TABLES
                        WHERE TABLE_SCHEMA = DATABASE()
                          AND TABLE_NAME = %s
                        """,
                        [table],
                    )
                    row = cursor.fetchone()
                    auto_inc = row[0] if row and row[0] is not None else 0

                    cursor.execute(f'SELECT MAX(`id`) FROM `{table}`')
                    row = cursor.fetchone()
                    max_id = row[0] if row and row[0] is not None else 0

                    expected = (max_id or 0) + 1
                    if auto_inc < expected:
                        out_of_sync.append(table)
                        status = 'OUT OF SYNC'
                        self.stdout.write(
                            self.style.WARNING(
                                f'{table}: MAX(id)={max_id}, AUTO_INCREMENT={auto_inc} '
                                f'(expected >= {expected}) [{status}]'
                            )
                        )
                        sql = f'ALTER TABLE `{table}` AUTO_INCREMENT = 1;'
                        self.stdout.write(self.style.NOTICE(f'    {sql}'))
                        if do_fix:
                            cursor.execute(f'ALTER TABLE `{table}` AUTO_INCREMENT = 1')
                            # Verify
                            cursor.execute(
                                """
                                SELECT AUTO_INCREMENT
                                FROM information_schema.TABLES
                                WHERE TABLE_SCHEMA = DATABASE()
                                  AND TABLE_NAME = %s
                                """,
                                [table],
                            )
                            new_auto = cursor.fetchone()[0]
                            self.stdout.write(
                                self.style.SUCCESS(
                                    f'    Fixed {table}; AUTO_INCREMENT is now {new_auto}'
                                )
                            )
                    else:
                        self.stdout.write(
                            f'{table}: MAX(id)={max_id}, AUTO_INCREMENT={auto_inc} [OK]'
                        )

                except DatabaseError as e:
                    self.stdout.write(self.style.ERROR(f'{table}: {e}'))

        if not out_of_sync:
            self.stdout.write(self.style.SUCCESS('All tables are in sync.'))
            return

        if not do_fix:
            self.stdout.write(
                self.style.WARNING(
                    f'{len(out_of_sync)} table(s) out of sync. '
                    'Run with --fix to apply corrections.'
                )
            )
