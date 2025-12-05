# apps/accounts/models.py
from django.contrib.auth.models import AbstractUser
from django.db import models


class BaseModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_deleted = models.BooleanField(default=False)

    class Meta:
        abstract = True


class Company(BaseModel):
    """Company model"""

    name = models.CharField(max_length=255)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name_plural = "Companies"


# apps/accounts/models.py
class User(AbstractUser, BaseModel):
    """User model"""

    ROLE_CHOICES = [
        ("admin", "Admin"),
        ("manager", "Manager"),
        ("employee", "Employee"),
    ]

    company = models.ForeignKey(
        Company, on_delete=models.CASCADE, null=True, blank=True
    )
    role = models.CharField(max_length=50, choices=ROLE_CHOICES, default="employee")

    def __str__(self):
        return f"{self.get_full_name()} ({self.company.name if self.company else 'No Company'})"
