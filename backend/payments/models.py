from django.db import models
from django.contrib.auth import get_user_model
from django.core.validators import MinValueValidator
from decimal import Decimal

User = get_user_model()

class Payment(models.Model):
    PAYMENT_STATUS = (
        ('pending', 'Pending Approval'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
        ('paid', 'Paid'),
    )
    
    PAYMENT_TYPES = (
        ('advance', 'Advance Payment'),
        ('installment', 'Installment Payment'),
        ('final', 'Final Payment'),
        ('uc', 'Utilization Certificate'),
        ('other', 'Other'),
    )
    
    work = models.ForeignKey('works.Work', on_delete=models.CASCADE, related_name='payments')
    voucher_number = models.CharField(max_length=50, unique=True)
    payment_type = models.CharField(max_length=20, choices=PAYMENT_TYPES, default='installment')
    amount = models.DecimalField(
        max_digits=12, 
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))]
    )
    payment_date = models.DateField()
    description = models.TextField(blank=True)
    
    # Financial tracking
    is_uc_required = models.BooleanField(default=False)
    uc_submitted = models.BooleanField(default=False)
    uc_submission_date = models.DateField(null=True, blank=True)
    uc_verified = models.BooleanField(default=False)
    uc_verification_date = models.DateField(null=True, blank=True)
    
    # Status and approvals - MAKE SURE status has default
    status = models.CharField(max_length=20, choices=PAYMENT_STATUS, default='pending')  # Add default
    approved_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_payments')
    approved_at = models.DateTimeField(null=True, blank=True)
    
    # Audit fields
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='created_payments')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'payments'
        ordering = ['-payment_date', '-created_at']
        indexes = [
            models.Index(fields=['work', 'status']),
            models.Index(fields=['voucher_number']),
            models.Index(fields=['payment_date']),
        ]
    
    def __str__(self):
        return f"Payment {self.voucher_number} - {self.amount}"
    
    def save(self, *args, **kwargs):
        if not self.voucher_number:
            self.voucher_number = self.generate_voucher_number()
        super().save(*args, **kwargs)
    
    def generate_voucher_number(self):
        from django.utils import timezone
        import random
        
        year = timezone.now().year
        base_prefix = "VCH"
        
        # Try to find the last voucher for this year
        last_voucher = Payment.objects.filter(
            voucher_number__startswith=f"{base_prefix}/{year}"
        ).order_by('-id').first()
        
        if last_voucher and last_voucher.voucher_number:
            try:
                # Extract the number part and increment
                last_num = int(last_voucher.voucher_number.split('/')[-1])
                new_num = last_num + 1
            except (ValueError, IndexError):
                new_num = 1
        else:
            new_num = 1
            
        return f"{base_prefix}/{year}/{new_num:05d}"
    
    @property
    def can_edit(self):
        """Check if payment can be edited (only in pending state)"""
        return self.status == 'pending'
    
    @property
    def can_approve(self):
        """Check if payment can be approved"""
        return self.status in ['pending', 'rejected']
    
    @property
    def can_reject(self):
        """Check if payment can be rejected"""
        return self.status in ['pending', 'approved']
    
    @property
    def total_payments_for_work(self):
        """Get total approved payments for this work"""
        return Payment.objects.filter(
            work=self.work, 
            status__in=['approved', 'paid']
        ).aggregate(total=models.Sum('amount'))['total'] or Decimal('0.00')
    
    @property
    def remaining_sanctioned_amount(self):
        """Calculate remaining sanctioned amount"""
        total_paid = self.total_payments_for_work
        return self.work.sanctioned_amount - total_paid

class UCDocument(models.Model):
    """Utilization Certificate Documents"""
    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, related_name='uc_documents')
    document = models.FileField(upload_to='uc_documents/%Y/%m/%d/')
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    uploaded_by = models.ForeignKey(User, on_delete=models.PROTECT)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'uc_documents'
    
    def __str__(self):
        return f"UC Doc: {self.name} for {self.payment.voucher_number}"