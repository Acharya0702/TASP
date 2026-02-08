from django.contrib.auth.models import AbstractUser
from django.db import models

class User(AbstractUser):
    ROLE_CHOICES = (
        ('super_admin', 'Super Admin'),
        ('district_admin', 'District Admin'),
        ('taluka_officer', 'Taluka Officer'),
        ('village_officer', 'Village Officer'),
        ('field_officer', 'Field Officer'),
        ('contractor', 'Contractor'),
        ('auditor', 'Auditor'),
    )
    
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='field_officer')
    phone = models.CharField(max_length=15, blank=True)
    department = models.CharField(max_length=100, blank=True)
    
    # Now use proper ForeignKeys since works models exist
    taluka = models.ForeignKey('works.Taluka', on_delete=models.SET_NULL, null=True, blank=True)
    village = models.ForeignKey('works.Village', on_delete=models.SET_NULL, null=True, blank=True)
    
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    # Fix the related_name clashes
    groups = models.ManyToManyField(
        'auth.Group',
        verbose_name='groups',
        blank=True,
        help_text='The groups this user belongs to.',
        related_name='custom_user_groups',
        related_query_name='user',
    )
    user_permissions = models.ManyToManyField(
        'auth.Permission',
        verbose_name='user permissions',
        blank=True,
        help_text='Specific permissions for this user.',
        related_name='custom_user_permissions',
        related_query_name='user',
    )

    class Meta:
        app_label = 'users'
    
    def __str__(self):
        return f"{self.username} ({self.role})"

class UserActivityLog(models.Model):
    user = models.ForeignKey('User', on_delete=models.CASCADE)
    action = models.CharField(max_length=255)
    timestamp = models.DateTimeField(auto_now_add=True)
    ip_address = models.GenericIPAddressField()
    user_agent = models.TextField()
    
    class Meta:
        app_label = 'users'
        db_table = 'user_activity_logs'