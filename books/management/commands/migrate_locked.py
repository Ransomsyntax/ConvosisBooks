from django.core.management.base import CommandError
from django.core.management.commands.migrate import Command as MigrateCommand
from django.db import connections


MIGRATION_LOCK_KEY = 0x434F4E564F534953


class Command(MigrateCommand):
    help = 'Run database migrations while holding a PostgreSQL advisory lock.'

    def handle(self, *args, **options):
        connection = connections[options['database']]
        if connection.vendor != 'postgresql':
            raise CommandError('migrate_locked requires a PostgreSQL database.')

        with connection.cursor() as cursor:
            cursor.execute('SELECT pg_advisory_lock(%s)', [MIGRATION_LOCK_KEY])

        try:
            return super().handle(*args, **options)
        finally:
            with connection.cursor() as cursor:
                cursor.execute('SELECT pg_advisory_unlock(%s)', [MIGRATION_LOCK_KEY])
                if not cursor.fetchone()[0]:
                    raise CommandError('Could not release the PostgreSQL migration lock.')
