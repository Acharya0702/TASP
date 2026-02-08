from django.contrib import admin
from .models import District, Taluka, Village, Work, WorkProgress

@admin.register(District)
class DistrictAdmin(admin.ModelAdmin):
    list_display = ('name', 'code')
    search_fields = ('name', 'code')
    ordering = ('name',)

@admin.register(Taluka)
class TalukaAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'district')
    list_filter = ('district',)
    search_fields = ('name', 'code', 'district__name')
    ordering = ('district', 'name')

@admin.register(Village)
class VillageAdmin(admin.ModelAdmin):
    list_display = ('name', 'taluka', 'population')
    list_filter = ('taluka__district', 'taluka')
    search_fields = ('name', 'taluka__name')
    ordering = ('taluka', 'name')

@admin.register(Work)
class WorkAdmin(admin.ModelAdmin):
    list_display = ('work_id', 'title', 'department', 'scheme', 'village', 'status', 'current_progress', 'created_at')
    list_filter = ('status', 'department', 'scheme', 'district', 'taluka', 'created_at')
    search_fields = ('work_id', 'title', 'description')
    readonly_fields = ('work_id', 'created_at', 'updated_at')
    date_hierarchy = 'created_at'
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('work_id', 'title', 'description', 'department', 'scheme')
        }),
        ('Location', {
            'fields': ('district', 'taluka', 'village', 'location', 'latitude', 'longitude')
        }),
        ('Financial & Technical', {
            'fields': ('sanctioned_amount', 'technical_details')
        }),
        ('Timeline', {
            'fields': ('start_date', 'expected_completion_date', 'actual_completion_date')
        }),
        ('Status & Progress', {
            'fields': ('status', 'current_progress')
        }),
        ('Assignment', {
            'fields': ('assigned_officer', 'created_by')
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

@admin.register(WorkProgress)
class WorkProgressAdmin(admin.ModelAdmin):
    list_display = ('work', 'reported_by', 'progress_percentage', 'created_at')
    list_filter = ('created_at', 'work__status')
    search_fields = ('work__work_id', 'work__title', 'description')
    readonly_fields = ('created_at',)
    date_hierarchy = 'created_at'