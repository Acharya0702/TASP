from django.apps import apps
from rest_framework import serializers
from django.db.models import Sum
from .models import District, Taluka, Village, Work, WorkProgress

class DistrictSerializer(serializers.ModelSerializer):
    class Meta:
        model = District
        fields = '__all__'

class TalukaSerializer(serializers.ModelSerializer):
    district_name = serializers.CharField(source='district.name', read_only=True)
    
    class Meta:
        model = Taluka
        fields = '__all__'

class VillageSerializer(serializers.ModelSerializer):
    taluka_name = serializers.CharField(source='taluka.name', read_only=True)
    district_name = serializers.CharField(source='taluka.district.name', read_only=True)
    
    class Meta:
        model = Village
        fields = '__all__'

class WorkListSerializer(serializers.ModelSerializer):
    district_name = serializers.CharField(source='district.name', read_only=True)
    taluka_name = serializers.CharField(source='taluka.name', read_only=True)
    village_name = serializers.CharField(source='village.name', read_only=True)
    assigned_officer_name = serializers.CharField(source='assigned_officer.get_full_name', read_only=True)
    assigned_officer_role = serializers.CharField(source='assigned_officer.role', read_only=True)
    assigned_officer_contact = serializers.CharField(source='assigned_officer.phone', read_only=True)
    assigned_officer_email = serializers.CharField(source='assigned_officer.email', read_only=True)
    created_by_name = serializers.CharField(source='created_by.get_full_name', read_only=True)
    
    # Add these methods for the SerializerMethodField
    total_payments = serializers.SerializerMethodField()
    payment_utilization = serializers.SerializerMethodField()
    
    class Meta:
        model = Work
        fields = [
            'id', 'work_id', 'title', 'department', 'scheme', 'description',
            'district', 'district_name', 'taluka', 'taluka_name', 'village', 'village_name',
            'sanctioned_amount', 'current_progress', 'status', 'start_date',
            'expected_completion_date', 'actual_completion_date',
            'assigned_officer', 'assigned_officer_name', 'assigned_officer_role', 'assigned_officer_contact',
              'assigned_officer_email', 'created_by', 'created_by_name',
            'created_at', 'updated_at', 'total_payments', 'payment_utilization'
        ]
    
    def get_total_payments(self, obj):
        """Get total payments for this work"""
        try:
            return obj.total_payments
        except:
            return 0
    
    def get_payment_utilization(self, obj):
        """Get payment utilization percentage"""
        try:
            return round(obj.payment_utilization_percentage, 2)
        except:
            return 0

class WorkDetailSerializer(serializers.ModelSerializer):
    district_name = serializers.CharField(source='district.name', read_only=True)
    taluka_name = serializers.CharField(source='taluka.name', read_only=True)
    village_name = serializers.CharField(source='village.name', read_only=True)
    assigned_officer_name = serializers.CharField(source='assigned_officer.get_full_name', read_only=True)
    assigned_officer_role = serializers.CharField(source='assigned_officer.role', read_only=True)
    assigned_officer_contact = serializers.CharField(source='assigned_officer.phone', read_only=True)
    assigned_officer_email = serializers.CharField(source='assigned_officer.email', read_only=True)
    created_by_name = serializers.CharField(source='created_by.get_full_name', read_only=True)
    created_by_department = serializers.CharField(source='created_by.department', read_only=True)
    
    total_payments = serializers.SerializerMethodField()
    total_pending_payments = serializers.SerializerMethodField()
    total_all_payments = serializers.SerializerMethodField()
    payment_utilization = serializers.SerializerMethodField()
    potential_utilization = serializers.SerializerMethodField()
    balance_amount = serializers.SerializerMethodField()  # Add this as SerializerMethodField
    potential_balance = serializers.SerializerMethodField()  # Add this as SerializerMethodField
    payment_history = serializers.SerializerMethodField()
    
    class Meta:
        model = Work
        fields = [
            'id', 'work_id', 'title', 'department', 'scheme', 'description',
            'district', 'district_name', 'taluka', 'taluka_name', 'village', 'village_name',
            'location', 'latitude', 'longitude', 'sanctioned_amount', 'technical_details',
            'current_progress', 'status', 'start_date', 'expected_completion_date',
            'actual_completion_date', 'assigned_officer', 'assigned_officer_name', 
            'assigned_officer_role', 'assigned_officer_contact', 'assigned_officer_email',
            'created_by', 'created_by_name', 'created_by_department', 'created_at', 'updated_at',
            'total_payments', 'total_pending_payments', 'total_all_payments', 
            'payment_utilization', 'potential_utilization', 'balance_amount',
            'potential_balance', 'payment_history'
        ]
    
    def get_total_payments(self, obj):
        """Get total approved+paid payments"""
        try:
            return obj.total_payments
        except:
            return 0
    
    def get_total_pending_payments(self, obj):
        """Get total pending payments"""
        try:
            return obj.total_pending_payments
        except:
            return 0
    
    def get_total_all_payments(self, obj):
        """Get total of all payments"""
        try:
            return obj.total_all_payments
        except:
            return 0
    
    def get_payment_utilization(self, obj):
        """Get payment utilization percentage"""
        try:
            return round(obj.payment_utilization_percentage, 2)
        except:
            return 0
    
    def get_potential_utilization(self, obj):
        """Get potential utilization including pending payments"""
        try:
            return round(obj.potential_utilization_percentage, 2)
        except:
            return 0
    
    def get_balance_amount(self, obj):
        """Get current balance (approved payments only)"""
        try:
            return obj.balance_amount
        except:
            return 0
    
    def get_potential_balance(self, obj):
        """Get potential balance (all payments)"""
        try:
            return obj.potential_balance
        except:
            return 0
    
    def get_payment_history(self, obj):
        """Get recent payment history"""
        try:
            Payment = apps.get_model('payments', 'Payment')
            payments = Payment.objects.filter(work=obj).order_by('-payment_date')[:5]
            
            from payments.serializers import PaymentSerializer
            return PaymentSerializer(payments, many=True).data
        except:
            return []      
# Add a serializer specifically for creating works
class WorkCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Work
        fields = [
            'title', 'description', 'department', 'scheme',
            'district', 'taluka', 'village', 'location',
            'latitude', 'longitude', 'sanctioned_amount',
            'technical_details', 'start_date', 'expected_completion_date',
            'status', 'assigned_officer', 'created_by'
        ]
        read_only_fields = ['created_by', 'work_id']
    
    def create(self, validated_data):
        # Set created_by from the request user
        validated_data['created_by'] = self.context['request'].user
        return super().create(validated_data)
class WorkUpdateSerializer(serializers.ModelSerializer):
    """Serializer for updating works - include related data in response"""
    district_name = serializers.CharField(source='district.name', read_only=True)
    taluka_name = serializers.CharField(source='taluka.name', read_only=True)
    village_name = serializers.CharField(source='village.name', read_only=True)
    assigned_officer_name = serializers.CharField(source='assigned_officer.get_full_name', read_only=True)
    created_by_name = serializers.CharField(source='created_by.get_full_name', read_only=True)
    total_payments = serializers.SerializerMethodField()
    payment_utilization = serializers.SerializerMethodField()
    
    class Meta:
        model = Work
        fields = [
            'id', 'work_id', 'title', 'description', 'department', 'scheme',
            'district', 'district_name', 'taluka', 'taluka_name', 'village', 'village_name',
            'location', 'latitude', 'longitude', 'sanctioned_amount', 'technical_details',
            'current_progress', 'status', 'start_date', 'expected_completion_date',
            'actual_completion_date', 'assigned_officer', 'assigned_officer_name',
            'created_by', 'created_by_name', 'created_at', 'updated_at',
            'total_payments', 'payment_utilization'
        ]
        read_only_fields = ['created_by', 'work_id', 'created_at', 'updated_at']
    
    def get_total_payments(self, obj):
        """Get total payments for this work"""
        try:
            return obj.total_payments
        except:
            return 0
    
    def get_payment_utilization(self, obj):
        """Get payment utilization percentage"""
        try:
            return round(obj.payment_utilization_percentage, 2)
        except:
            return 0   
class WorkProgressSerializer(serializers.ModelSerializer):
    reported_by_name = serializers.CharField(source='reported_by.get_full_name', read_only=True)
    work_title = serializers.CharField(source='work.title', read_only=True)
    photos_count = serializers.SerializerMethodField()
    
    class Meta:
        model = WorkProgress
        fields = [
            'id', 'work', 'reported_by', 'progress_percentage', 'description',
            'issues_remarks', 'latitude', 'longitude', 'created_at',
            'reported_by_name', 'work_title', 'photos_count'
        ]
        read_only_fields = ('id', 'created_at', 'reported_by', 'work')

    def get_photos_count(self, obj):
        return obj.photos.count()

    def create(self, validated_data):
        print(f"🔄 WorkProgressSerializer.create called with: {validated_data}")
        # These fields should be set in the view, not here
        return super().create(validated_data)