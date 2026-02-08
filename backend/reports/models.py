from django.db import models
from django.contrib.auth import get_user_model

User = get_user_model()

class ReportTemplate(models.Model):
    REPORT_TYPES = (
        ('work_summary', 'Work Summary Report'),
        ('financial_utilization', 'Financial Utilization Report'),
        ('progress_status', 'Progress Status Report'),
        ('village_wise', 'Village-wise Work Report'),
        ('taluka_performance', 'Taluka Performance Report'),
        ('photo_log', 'Photo Log Report'),
        ('yearly_comparison', 'Yearly Comparison Report'),
    )
    
    FORMAT_CHOICES = (
        ('pdf', 'PDF'),
        ('xlsx', 'Excel'),
        ('csv', 'CSV'),
    )
    
    name = models.CharField(max_length=255)
    report_type = models.CharField(max_length=50, choices=REPORT_TYPES)
    format = models.CharField(max_length=10, choices=FORMAT_CHOICES, default='pdf')
    description = models.TextField(blank=True)
    
    # Filter criteria
    district = models.ForeignKey('works.District', on_delete=models.CASCADE, null=True, blank=True)
    taluka = models.ForeignKey('works.Taluka', on_delete=models.CASCADE, null=True, blank=True)
    village = models.ForeignKey('works.Village', on_delete=models.CASCADE, null=True, blank=True)
    department = models.CharField(max_length=100, blank=True)
    scheme = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=20, blank=True)
    
    date_from = models.DateField(null=True, blank=True)
    date_to = models.DateField(null=True, blank=True)
    
    # Configuration
    include_photos = models.BooleanField(default=False)
    include_documents = models.BooleanField(default=False)
    include_financials = models.BooleanField(default=True)
    
    created_by = models.ForeignKey(User, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)
    
    class Meta:
        db_table = 'report_templates'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.name} ({self.get_report_type_display()})"

class GeneratedReport(models.Model):
    STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
    )
    
    # Make template optional for ad-hoc reports
    template = models.ForeignKey(ReportTemplate, on_delete=models.CASCADE, 
                               related_name='generated_reports', null=True, blank=True)
    file = models.FileField(upload_to='reports/%Y/%m/%d/', null=True, blank=True)
    file_name = models.CharField(max_length=255)
    file_size = models.BigIntegerField(default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    
    # Generation details
    generated_by = models.ForeignKey(User, on_delete=models.CASCADE)
    generated_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    
    # Parameters used for generation (store as JSON)
    parameters = models.JSONField(default=dict)
    
    class Meta:
        db_table = 'generated_reports'
        ordering = ['-generated_at']
    
    def __str__(self):
        return f"Report: {self.file_name}"