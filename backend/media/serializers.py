from rest_framework import serializers
from django.utils import timezone
from .models import WorkPhoto, WorkDocument

class WorkPhotoSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()
    thumbnail_url = serializers.SerializerMethodField()
    taken_by_name = serializers.CharField(source='taken_by.get_full_name', read_only=True)
    work_title = serializers.CharField(source='work.title', read_only=True)
    
    class Meta:
        model = WorkPhoto
        fields = [
            'id', 'work', 'progress_update', 'image', 'image_url', 'thumbnail', 'thumbnail_url',
            'caption', 'latitude', 'longitude', 'accuracy', 'timestamp', 'taken_by', 
            'taken_by_name', 'work_title', 'exif_data'
        ]
        read_only_fields = ['timestamp', 'taken_by', 'exif_data', 'thumbnail']
    
    def get_image_url(self, obj):
        if obj.image:
            return obj.image.url
        return None
    
    def get_thumbnail_url(self, obj):
        if obj.thumbnail:
            return obj.thumbnail.url
        return None
    def validate(self, attrs):
        print("🔍 WorkPhotoSerializer.validate() called")
        print("📦 Attributes received:", attrs)
        return attrs

    def validate_work(self, value):
        print(f"🔍 Validating work: {value} (ID: {value.id if value else 'None'})")
        return value

    def validate_image(self, value):
        print(f"🔍 Validating image: {value.name} ({value.size} bytes)")
        return value

class WorkDocumentSerializer(serializers.ModelSerializer):
    file_url = serializers.SerializerMethodField()
    file_size_display = serializers.SerializerMethodField()
    file_extension = serializers.SerializerMethodField()
    file_type_display = serializers.SerializerMethodField()
    uploaded_by_name = serializers.CharField(source='uploaded_by.get_full_name', read_only=True)
    approved_by_name = serializers.CharField(source='approved_by.get_full_name', read_only=True)
    work_title = serializers.CharField(source='work.title', read_only=True)
    work_id = serializers.CharField(source='work.work_id', read_only=True)
    
    class Meta:
        model = WorkDocument
        fields = [
            'id', 'work', 'work_id', 'work_title', 'document_type', 'file', 'file_url', 
            'name', 'description', 'uploaded_by', 'uploaded_by_name', 'uploaded_at', 
            'file_size', 'file_size_display', 'file_extension', 'file_type_display',
            'is_approved', 'approved_by', 'approved_by_name', 'approved_at'
        ]
        read_only_fields = ['uploaded_by', 'uploaded_at', 'file_size']
    
    def get_file_url(self, obj):
        if obj.file:
            return obj.file.url
        return None
    
    def get_file_size_display(self, obj):
        if obj.file_size:
            if obj.file_size < 1024:
                return f"{obj.file_size} B"
            elif obj.file_size < 1024 * 1024:
                return f"{obj.file_size / 1024:.1f} KB"
            else:
                return f"{obj.file_size / (1024 * 1024):.1f} MB"
        return "0 B"
    
    def get_file_extension(self, obj):
        return obj.get_file_extension()
    
    def get_file_type_display(self, obj):
        return obj.get_file_type_display()
    
    def validate(self, data):
        """Additional validation for documents"""
        # Check if user has permission to upload this document type
        user = self.context['request'].user
        document_type = data.get('document_type')
        
        # Contractors can only upload certain document types
        if user.role == 'contractor' and document_type not in ['voucher', 'uc', 'completion']:
            raise serializers.ValidationError(
                "Contractors can only upload payment vouchers, utilization certificates, and completion certificates"
            )
        
        return data

class DocumentApprovalSerializer(serializers.ModelSerializer):
    """Serializer for document approval"""
    class Meta:
        model = WorkDocument
        fields = ['is_approved', 'approved_by', 'approved_at']
        read_only_fields = ['approved_by', 'approved_at']
    
    def update(self, instance, validated_data):
        user = self.context['request'].user
        
        # Only certain roles can approve documents
        if user.role not in ['super_admin', 'district_admin', 'taluka_officer']:
            raise serializers.ValidationError("You don't have permission to approve documents")
        
        if validated_data.get('is_approved'):
            instance.approved_by = user
            instance.approved_at = timezone.now()
        else:
            instance.approved_by = None
            instance.approved_at = None
            
        instance.is_approved = validated_data.get('is_approved', instance.is_approved)
        instance.save()
        
        return instance