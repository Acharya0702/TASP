from django.contrib import admin
from .models import WorkPhoto, WorkDocument

@admin.register(WorkPhoto)
class WorkPhotoAdmin(admin.ModelAdmin):
    list_display = ('work', 'caption', 'taken_by', 'timestamp')
    list_filter = ('timestamp',)
    search_fields = ('work__work_id', 'work__title', 'caption')
    readonly_fields = ('timestamp',)

@admin.register(WorkDocument)
class WorkDocumentAdmin(admin.ModelAdmin):
    list_display = ('work', 'name', 'document_type', 'uploaded_by', 'uploaded_at')
    list_filter = ('document_type', 'uploaded_at')
    search_fields = ('work__work_id', 'work__title', 'name')
    readonly_fields = ('uploaded_at',)