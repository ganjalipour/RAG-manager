from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from ...factories import CompanyFactory, UserFactory

User = get_user_model()


class Command(BaseCommand):
    help = "Creates test users for development"

    def create_users_for_company(self, company, prefix=""):
        roles = ["admin", "manager", "employee"]
        for role in roles:
            username = f"{prefix}{role}" if prefix else role
            user = UserFactory(
                username=username,
                email=f"{username}@example.com",
                role=role,
                company=company,
            )
            self.stdout.write(
                self.style.SUCCESS(
                    f"Created {role} user for {company.name}: {user.username}"
                )
            )

    def handle(self, *args, **kwargs):
        # Create companies
        dizayn_vip = CompanyFactory(name="DizaynVIP")
        thy = CompanyFactory(name="THY")

        self.stdout.write(self.style.SUCCESS("Created companies: DizaynVIP and THY"))

        # Create superuser (belongs to DizaynVIP)
        if not User.objects.filter(username="superuser").exists():
            User.objects.create_superuser(
                username="superuser",
                email="superuser@example.com",
                password="password",
                role="admin",
                company=dizayn_vip,
            )
            self.stdout.write(
                self.style.SUCCESS("Superuser created successfully for DizaynVIP")
            )

        # Create users for DizaynVIP (without prefix)
        self.create_users_for_company(dizayn_vip)

        # Create users for THY (with 'thy_' prefix)
        self.create_users_for_company(thy, prefix="thy_")
