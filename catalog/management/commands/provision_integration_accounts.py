"""Create isolated browser-test accounts without storing credentials in Git."""

import json
import os
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Profile
from stores.models import Branch, Chain, Membership


ACCOUNT_EMAILS = {
    'customer': 'integration.customer@example.test',
    'manager': 'integration.manager@example.test',
    'editor': 'integration.editor@example.test',
    'staff': 'integration.staff@example.test',
}


def validate_target():
    db = settings.DATABASES['default']
    if (settings.SETTINGS_MODULE != 'config.settings_greenfield'
            or os.environ.get('FOOD_RESCUE_DB_TARGET') != 'integration_dev'
            or db['ENGINE'] != 'django.db.backends.postgresql'
            or db['NAME'] != 'food_rescue_integration_dev'
            or db['HOST'] not in {'127.0.0.1', 'localhost'}
            or db['PORT'] != '5432'):
        raise CommandError('Provisioning requires the exact local integration database.')


def load_passwords():
    location = os.environ.get('FOOD_RESCUE_INTEGRATION_CREDENTIALS_FILE')
    if not location:
        raise CommandError('Set FOOD_RESCUE_INTEGRATION_CREDENTIALS_FILE outside Git.')
    try:
        data = json.loads(Path(location).read_text(encoding='utf-8'))
    except (OSError, UnicodeError, ValueError) as exc:
        raise CommandError('Integration credentials file could not be read.') from exc
    if not isinstance(data, dict) or set(data) != set(ACCOUNT_EMAILS):
        raise CommandError('Integration credentials must contain customer, manager, editor and staff.')
    for role, password in data.items():
        if not isinstance(password, str):
            raise CommandError('Every integration password must be a string.')
        try:
            validate_password(password)
        except ValidationError as exc:
            raise CommandError(f'{role} password does not satisfy Django validation.') from exc
    return data


class Command(BaseCommand):
    help = 'Create the four local integration accounts once; never reset existing passwords.'

    def handle(self, *args, **options):
        validate_target()
        passwords = load_passwords()
        user_model = get_user_model()
        chain = Chain.objects.filter(name='青空マート（架空）').first()
        branch = Branch.objects.filter(chain=chain, store_code='DEMO-SHIBUYA').first() if chain else None
        if branch is None:
            raise CommandError('Run seed_phase2 on the empty integration database first.')
        if user_model.objects.filter(username__in=ACCOUNT_EMAILS.values()).exists():
            raise CommandError('An integration account already exists; no password or role was changed.')

        with transaction.atomic():
            users = {}
            for role, email in ACCOUNT_EMAILS.items():
                users[role] = user_model.objects.create_user(
                    username=email, email=email, password=passwords[role],
                )
                Profile.objects.create(
                    user=users[role], role='customer' if role == 'customer' else 'shop',
                )
            Membership.objects.create(
                user=users['manager'], chain=chain, permission_role='manager', active=True,
            )
            Membership.objects.create(
                user=users['editor'], chain=chain, branch=branch,
                permission_role='editor', active=True,
            )
            Membership.objects.create(
                user=users['staff'], chain=chain, branch=branch,
                permission_role='staff', active=True,
            )
        self.stdout.write(self.style.SUCCESS(
            'Created integration customer, manager, editor and staff accounts without printing passwords.'
        ))
