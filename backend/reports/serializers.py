from rest_framework import serializers
from .models import ReportTemplate, GeneratedReport
from works.models import District, Taluka, Village

class ReportTemplateSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source='created_by.get_full_name', read_only=True)
    district_name = serializers.CharField(source='district.name', read_only=True)
    taluka_name = serializers.CharField(source='taluka.name', read_only=True)
    village_name = serializers.CharField(source='village.name', read_only=True)
    
    class Meta:
        model = ReportTemplate
        fields = [
            'id', 'name', 'report_type', 'format', 'description',
            'district', 'district_name', 'taluka', 'taluka_name',
            'village', 'village_name', 'department', 'scheme', 'status',
            'date_from', 'date_to', 'include_photos', 'include_documents',
            'include_financials', 'created_by', 'created_by_name', 'created_at',
            'is_active'
        ]
        read_only_fields = ['created_by', 'created_at']

class GeneratedReportSerializer(serializers.ModelSerializer):
    template_name = serializers.CharField(source='template.name', read_only=True)
    report_type = serializers.CharField(source='template.report_type', read_only=True)
    generated_by_name = serializers.CharField(source='generated_by.get_full_name', read_only=True)
    file_url = serializers.SerializerMethodField()
    file_size_display = serializers.SerializerMethodField()
    
    class Meta:
        model = GeneratedReport
        fields = [
            'id', 'template', 'template_name', 'report_type', 'file', 'file_url',
            'file_name', 'file_size', 'file_size_display', 'status', 'generated_by',
            'generated_by_name', 'generated_at', 'completed_at', 'parameters'
        ]
        read_only_fields = [
            'generated_by', 'generated_at', 'completed_at', 'file_size'
        ]
    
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

class ReportGenerationSerializer(serializers.Serializer):
    """Serializer for generating reports on-the-fly"""
    report_type = serializers.ChoiceField(choices=ReportTemplate.REPORT_TYPES)
    format = serializers.ChoiceField(choices=ReportTemplate.FORMAT_CHOICES, default='pdf')
    
    # Filter parameters
    district = serializers.PrimaryKeyRelatedField(queryset=District.objects.all(), required=False)
    taluka = serializers.PrimaryKeyRelatedField(queryset=Taluka.objects.all(), required=False)
    village = serializers.PrimaryKeyRelatedField(queryset=Village.objects.all(), required=False)
    department = serializers.CharField(required=False)
    scheme = serializers.CharField(required=False)
    status = serializers.CharField(required=False)
    
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)
    
    # Options
    include_photos = serializers.BooleanField(default=False)
    include_documents = serializers.BooleanField(default=False)
    include_financials = serializers.BooleanField(default=True)
    
    def validate(self, data):
        date_from = data.get('date_from')
        date_to = data.get('date_to')
        
        if date_from and date_to and date_from > date_to:
            raise serializers.ValidationError("End date cannot be before start date")
        
        return data