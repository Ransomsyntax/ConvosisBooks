from unittest.mock import MagicMock, Mock, patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.core.management.commands.migrate import Command as MigrateCommand
from django.test import SimpleTestCase


class LockedMigrationCommandTests(SimpleTestCase):
    @patch('books.management.commands.migrate_locked.connections')
    @patch.object(MigrateCommand, 'handle', return_value='migrations complete')
    def test_holds_and_releases_postgres_lock_around_migrate(self, migrate, connections):
        connection = Mock(vendor='postgresql')
        cursor = Mock()
        cursor_context = MagicMock()
        cursor_context.__enter__.return_value = cursor
        connection.cursor.return_value = cursor_context
        cursor.fetchone.return_value = (True,)
        connections.__getitem__.return_value = connection

        result = call_command('migrate_locked', no_input=True, verbosity=0)

        self.assertEqual(result, 'migrations complete')
        self.assertEqual(cursor.execute.call_count, 2)
        self.assertEqual(cursor.execute.call_args_list[0].args[0], 'SELECT pg_advisory_lock(%s)')
        self.assertEqual(cursor.execute.call_args_list[1].args[0], 'SELECT pg_advisory_unlock(%s)')
        migrate.assert_called_once()

    @patch('books.management.commands.migrate_locked.connections')
    def test_rejects_non_postgresql_database(self, connections):
        connections.__getitem__.return_value.vendor = 'sqlite'

        with self.assertRaisesMessage(CommandError, 'requires a PostgreSQL database'):
            call_command('migrate_locked', no_input=True, verbosity=0)
