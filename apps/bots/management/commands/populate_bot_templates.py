"""
Management command to populate default bot templates
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.bots.config import BotTemplateFactory
from apps.bots.models import BotTemplate


class Command(BaseCommand):
    help = "Populate database with default bot templates"

    def add_arguments(self, parser):
        parser.add_argument(
            "--force-update",
            action="store_true",
            help="Force update existing templates with new content",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show what would be created/updated without making changes",
        )
        parser.add_argument(
            "--category",
            type=str,
            help="Only populate templates for specific category",
            choices=[
                "CUSTOMER_SUPPORT",
                "SALES",
                "HEALTHCARE",
                "EDUCATION",
                "ECOMMERCE",
                "GENERAL",
            ],
        )

    def handle(self, *args, **options):
        force_update = options["force_update"]
        dry_run = options["dry_run"]
        category_filter = options["category"]

        if dry_run:
            self.stdout.write(
                self.style.WARNING("DRY RUN MODE - No changes will be made")
            )

        try:
            with transaction.atomic():
                if dry_run:
                    # Use a savepoint that we'll rollback for dry run
                    savepoint = transaction.savepoint()

                created_count = 0
                updated_count = 0
                skipped_count = 0

                templates_to_process = BotTemplateFactory.DEFAULT_TEMPLATES

                # Filter by category if specified
                if category_filter:
                    templates_to_process = {
                        key: template
                        for key, template in templates_to_process.items()
                        if template.get("category") == category_filter
                    }
                    self.stdout.write(
                        f"Filtering templates for category: {category_filter}"
                    )

                self.stdout.write(
                    f"Processing {len(templates_to_process)} templates...\n"
                )

                for template_key, template_data in templates_to_process.items():
                    self.stdout.write(f'Processing: {template_data["name"]}')

                    try:
                        template, created = BotTemplate.objects.get_or_create(
                            name=template_data["name"],
                            defaults={
                                "description": template_data["description"],
                                "category": template_data["category"],
                                "response_style": template_data["response_style"],
                                "default_language": template_data["default_language"],
                                "system_prompt": template_data["system_prompt"],
                                "first_message": template_data["first_message"],
                                "is_active": True,
                            },
                        )

                        if created:
                            created_count += 1
                            self.stdout.write(
                                self.style.SUCCESS(
                                    f'  ✓ Created: {template_data["name"]}'
                                )
                            )
                        else:
                            # Check if update is needed
                            needs_update = False
                            changes = []

                            if template.description != template_data["description"]:
                                changes.append("description")
                                needs_update = True
                            if template.system_prompt != template_data["system_prompt"]:
                                changes.append("system_prompt")
                                needs_update = True
                            if template.first_message != template_data["first_message"]:
                                changes.append("first_message")
                                needs_update = True
                            if template.category != template_data["category"]:
                                changes.append("category")
                                needs_update = True
                            if (
                                template.response_style
                                != template_data["response_style"]
                            ):
                                changes.append("response_style")
                                needs_update = True

                            if needs_update and force_update:
                                template.description = template_data["description"]
                                template.system_prompt = template_data["system_prompt"]
                                template.first_message = template_data["first_message"]
                                template.category = template_data["category"]
                                template.response_style = template_data[
                                    "response_style"
                                ]
                                template.save()
                                updated_count += 1
                                self.stdout.write(
                                    self.style.WARNING(
                                        f'  ↻ Updated: {template_data["name"]} ({", ".join(changes)})'
                                    )
                                )
                            elif needs_update:
                                skipped_count += 1
                                self.stdout.write(
                                    self.style.NOTICE(
                                        f'  → Skipped: {template_data["name"]} '
                                        f'(has changes: {", ".join(changes)}) - use --force-update to update'
                                    )
                                )
                            else:
                                skipped_count += 1
                                self.stdout.write(
                                    f'  → Skipped: {template_data["name"]} (no changes needed)'
                                )

                    except Exception as e:
                        self.stdout.write(
                            self.style.ERROR(
                                f'  ✗ Error processing {template_data["name"]}: {str(e)}'
                            )
                        )
                        continue

                if dry_run:
                    # Rollback the transaction for dry run
                    transaction.savepoint_rollback(savepoint)
                    self.stdout.write(
                        self.style.WARNING("\nDRY RUN COMPLETE - No changes were made")
                    )

                # Summary
                self.stdout.write("\n" + "=" * 50)
                self.stdout.write("SUMMARY:")
                self.stdout.write(f"  Created: {created_count}")
                self.stdout.write(f"  Updated: {updated_count}")
                self.stdout.write(f"  Skipped: {skipped_count}")
                self.stdout.write(f"  Total processed: {len(templates_to_process)}")

                if not dry_run:
                    if created_count > 0 or updated_count > 0:
                        self.stdout.write(
                            self.style.SUCCESS(
                                f"\nSuccessfully populated {created_count + updated_count} templates!"
                            )
                        )
                    else:
                        self.stdout.write(
                            self.style.NOTICE("\nNo templates were created or updated.")
                        )

        except Exception as e:
            raise CommandError(f"Failed to populate templates: {str(e)}")

    def list_available_templates(self):
        """Helper method to list all available templates"""
        self.stdout.write("Available templates:")
        for key, template in BotTemplateFactory.DEFAULT_TEMPLATES.items():
            self.stdout.write(f'  - {template["name"]} ({template["category"]})')
