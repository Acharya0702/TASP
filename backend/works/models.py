from django.apps import apps
from django.db import models
from django.contrib.auth import get_user_model
from django.core.validators import MinValueValidator, MaxValueValidator

User = get_user_model()

class District(models.Model):
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=10, unique=True)
    
    def __str__(self):
        return self.name
    
    class Meta:
        app_label = 'works'
        db_table = 'districts'

class Taluka(models.Model):
    district = models.ForeignKey(District, on_delete=models.CASCADE, related_name='talukas')
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=10)
    
    class Meta:
        app_label = 'works'
        db_table = 'talukas'
        unique_together = ['district', 'code']
    
    def __str__(self):
        return f"{self.name} ({self.district.name})"

class Village(models.Model):
    taluka = models.ForeignKey(Taluka, on_delete=models.CASCADE, related_name='villages')
    name = models.CharField(max_length=100)
    population = models.IntegerField(null=True, blank=True)
    
    class Meta:
        app_label = 'works'
        db_table = 'villages'
    
    def __str__(self):
        return f"{self.name} - {self.taluka.name}"

class Work(models.Model):
    WORK_STATUS = (
        ('sanctioned', 'Sanctioned'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('utilized', 'Utilized'),
        ('delayed', 'Delayed'),
    )
    
    work_id = models.CharField(max_length=20, unique=True, blank=True)  # Change to blank=True
    title = models.CharField(max_length=255)
    description = models.TextField()
    department = models.CharField(max_length=100)
    scheme = models.CharField(max_length=100)
    
    district = models.ForeignKey(District, on_delete=models.PROTECT)
    taluka = models.ForeignKey(Taluka, on_delete=models.PROTECT)
    village = models.ForeignKey(Village, on_delete=models.PROTECT)
    
    location = models.CharField(max_length=255, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    sanctioned_amount = models.DecimalField(max_digits=12, decimal_places=2)
    technical_details = models.TextField(blank=True)
    
    start_date = models.DateField()
    expected_completion_date = models.DateField()
    actual_completion_date = models.DateField(null=True, blank=True)
    
    status = models.CharField(max_length=20, choices=WORK_STATUS, default='sanctioned')
    current_progress = models.IntegerField(
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)]
    )
    
    assigned_officer = models.ForeignKey(User, on_delete=models.PROTECT, related_name='assigned_works')
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='created_works')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


    @property
    def payments(self):
        """Get payments for this work from the payments app"""
        Payment = apps.get_model('payments', 'Payment')
        return Payment.objects.filter(work=self)
    
    @property
    def total_payments(self):
        """Get total payments amount (approved + paid only)"""
        try:
            Payment = apps.get_model('payments', 'Payment')
            total = Payment.objects.filter(
                work=self, 
                status__in=['approved', 'paid']
            ).aggregate(total=models.Sum('amount'))['total']
            return float(total) if total else 0.0
        except Exception as e:
            print(f"Error calculating total payments: {e}")
            return 0.0

    @property
    def total_pending_payments(self):
        """Get total pending payments amount"""
        try:
            Payment = apps.get_model('payments', 'Payment')
            total = Payment.objects.filter(
                work=self, 
                status='pending'
            ).aggregate(total=models.Sum('amount'))['total']
            return float(total) if total else 0.0
        except Exception as e:
            print(f"Error calculating pending payments: {e}")
            return 0.0

    @property
    def total_all_payments(self):
        """Get total of all payments regardless of status"""
        try:
            Payment = apps.get_model('payments', 'Payment')
            total = Payment.objects.filter(work=self).aggregate(total=models.Sum('amount'))['total']
            return float(total) if total else 0.0
        except Exception as e:
            print(f"Error calculating all payments: {e}")
            return 0.0
    
    @property
    def payment_utilization_percentage(self):
        """Calculate payment utilization percentage (approved+paid only)"""
        try:
            if self.sanctioned_amount and self.sanctioned_amount > 0:
                return (self.total_payments / float(self.sanctioned_amount)) * 100
            return 0.0
        except Exception as e:
            print(f"Error calculating utilization percentage: {e}")
            return 0.0
    
    @property
    def potential_utilization_percentage(self):
        """Calculate potential utilization including pending payments"""
        try:
            if self.sanctioned_amount and self.sanctioned_amount > 0:
                return (self.total_all_payments / float(self.sanctioned_amount)) * 100
            return 0.0
        except Exception as e:
            print(f"Error calculating potential utilization: {e}")
            return 0.0
    
    @property
    def potential_balance(self):
        """Calculate potential balance including pending payments"""
        try:
            return float(self.sanctioned_amount) - self.total_all_payments
        except:
            return 0.0
            
    class Meta:
        app_label = 'works'
        db_table = 'works'
    
    def __str__(self):
        return f"{self.work_id} - {self.title}"
    
    def save(self, *args, **kwargs):
        if not self.work_id:
            from django.utils import timezone
            import random
            year = timezone.now().year
            
            # Generate a more robust work ID
            base_id = f"TASP/{year}"
            
            # Try to find the last work for this year
            last_work = Work.objects.filter(work_id__startswith=base_id).order_by('-id').first()
            
            if last_work and last_work.work_id:
                try:
                    # Extract the number part and increment
                    last_num = int(last_work.work_id.split('/')[-1])
                    new_num = last_num + 1
                except (ValueError, IndexError):
                    # If extraction fails, start from 1
                    new_num = 1
            else:
                new_num = 1
                
            self.work_id = f"{base_id}/{new_num:04d}"
            
        super().save(*args, **kwargs)

class WorkProgress(models.Model):
    work = models.ForeignKey(Work, on_delete=models.CASCADE, related_name='progress_updates')
    reported_by = models.ForeignKey(User, on_delete=models.PROTECT)
    progress_percentage = models.IntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(100)]
    )
    description = models.TextField()
    issues_remarks = models.TextField(blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        app_label = 'works'
        db_table = 'work_progress'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Progress update for {self.work.work_id}"