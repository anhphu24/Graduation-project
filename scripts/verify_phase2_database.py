"""Read-only preflight for the named local PostgreSQL development databases."""

import ipaddress
import argparse

import psycopg


EXPECTED_DATABASE = 'food_rescue_phase2_dev'
TEST_DATABASE = 'test_food_rescue_phase2_dev'
INTEGRATION_DATABASE = 'food_rescue_integration_dev'
EXPECTED_USER = 'food_rescue_dev'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--test', action='store_true', help='Verify the precreated test database instead')
    parser.add_argument('--integration', action='store_true', help='Verify the empty Phase 3.2 integration database')
    args = parser.parse_args()
    if args.test and args.integration:
        parser.error('--test and --integration cannot be combined')
    expected_database = INTEGRATION_DATABASE if args.integration else TEST_DATABASE if args.test else EXPECTED_DATABASE
    # Passwords come from libpq's user-local passfile, not source or arguments.
    with psycopg.connect(
        host='localhost', port=5432, dbname=expected_database, user=EXPECTED_USER,
        connect_timeout=5, options='-c default_transaction_read_only=on',
    ) as connection:
        database, user, address, port, standby = connection.execute(
            'SELECT current_database(), current_user, inet_server_addr()::text, '
            'inet_server_port(), pg_is_in_recovery()'
        ).fetchone()
        owner = connection.execute(
            'SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = current_database()'
        ).fetchone()[0]
        tables = connection.execute(
            "SELECT schemaname, tablename FROM pg_tables "
            "WHERE schemaname NOT IN ('pg_catalog', 'information_schema') "
            'ORDER BY schemaname, tablename'
        ).fetchall()
        can_create_test_db = connection.execute(
            'SELECT rolcreatedb FROM pg_roles WHERE rolname = current_user'
        ).fetchone()[0]
        can_create_tables = connection.execute(
            "SELECT has_schema_privilege(current_user, 'public', 'CREATE')"
        ).fetchone()[0]

    print(f'Target: {database} / {user} / {address}:{port}')
    print(f'Owner: {owner}; user tables: {len(tables)}')
    print(f'Public schema CREATE: {can_create_tables}; test database CREATEDB: {can_create_test_db}')
    if tables:
        print('Existing tables:', ', '.join(f'{schema}.{table}' for schema, table in tables))
    if (database != expected_database or user != EXPECTED_USER or port != 5432
            or address is None or not ipaddress.ip_interface(address).ip.is_loopback
            or standby or owner != EXPECTED_USER or tables or not can_create_tables):
        raise SystemExit('Unsafe or nonempty PostgreSQL target; migration stopped.')
    print('PASS: isolated empty database verified.')


if __name__ == '__main__':
    main()
