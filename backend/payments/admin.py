from django.contrib import admin
from .models import Payment, UCDocument

@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = [
        'voucher_number', 'work', 'payment_type', 'amount', 
        'payment_date', 'status', 'created_by', 'created_at'
    ]
    list_filter = [
        'payment_type', 'status', 'is_uc_required', 
        'uc_submitted', 'uc_verified', 'payment_date'
    ]
    search_fields = [
        'voucher_number', 'work__work_id', 'work__title',
        'created_by__username', 'created_by__first_name'
    ]
    readonly_fields = ['created_at', 'updated_at', 'voucher_number']
    date_hierarchy = 'payment_date'
    ordering = ['-payment_date', '-created_at']
    
    fieldsets = (
        ('Basic Information', {
            'fields': (
                'work', 'voucher_number', 'payment_type', 'amount', 'payment_date'
            )
        }),
        ('Status & Approval', {
            'fields': (
                'status', 'approved_by', 'approved_at', 'created_by'
            )
        }),
        ('Utilization Certificate', {
            'fields': (
                'is_uc_required', 'uc_submitted', 'uc_submission_date',
                'uc_verified', 'uc_verification_date'
            )
        }),
        ('Audit Information', {
            'fields': (
                'created_at', 'updated_at'
            ),
            'classes': ('collapse',)
        }),
    )

@admin.register(UCDocument)
class UCDocumentAdmin(admin.ModelAdmin):
    list_display = ['name', 'payment', 'uploaded_by', 'uploaded_at']
    list_filter = ['uploaded_at']
    search_fields = ['name', 'payment__voucher_number']
    readonly_fields = ['uploaded_at']