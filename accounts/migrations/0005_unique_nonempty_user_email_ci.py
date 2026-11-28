"""Protect non-empty account emails without changing legacy blank addresses."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ('accounts', '0004_profile_prioritize_nearby_profile_shopping_city_and_more'),
    ]

    operations = [
        migrations.RunSQL(
            sql=(
                'CREATE UNIQUE INDEX accounts_user_email_ci_nonblank_uniq '
                'ON auth_user (LOWER(BTRIM(email))) '
                "WHERE BTRIM(email) <> '';"
            ),
            reverse_sql='DROP INDEX accounts_user_email_ci_nonblank_uniq;',
        ),
    ]
