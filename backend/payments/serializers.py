from rest_framework import serializers
from .models import Payment, UCDocument
from django.utils import timezone
from django.db import models
from decimal import Decimal
from works.models import Work
from users.models import User

class UCDocumentSerializer(serializers.ModelSerializer):
    document_url = serializers.SerializerMethodField()
    uploaded_by_name = serializers.CharField(source='uploaded_by.get_full_name', read_only=True)
    
    class Meta:
        model = UCDocument
        fields = [
            'id', 'payment', 'document', 'document_url', 'name', 'description',
            'uploaded_by', 'uploaded_by_name', 'uploaded_at'
        ]
        read_only_fields = ['uploaded_by', 'uploaded_at']
    
    def get_document_url(self, obj):
        if obj.document:
            return obj.document.url
        return None

class PaymentSerializer(serializers.ModelSerializer):
    work_title = serializers.CharField(source='work.title', read_only=True)
    work_id_display = serializers.CharField(source='work.work_id', read_only=True)
    created_by_name = serializers.CharField(source='created_by.get_full_name', read_only=True)
    approved_by_name = serializers.CharField(source='approved_by.get_full_name', read_only=True)
    total_payments = serializers.SerializerMethodField()
    remaining_amount = serializers.SerializerMethodField()
    can_edit = serializers.BooleanField(read_only=True)
    can_approve = serializers.BooleanField(read_only=True)
    can_reject = serializers.BooleanField(read_only=True)
    uc_documents = UCDocumentSerializer(many=True, read_only=True)
    
    class Meta:
        model = Payment
        fields = [
            'id', 'work', 'work_title', 'work_id_display', 'voucher_number',
            'payment_type', 'amount', 'payment_date', 'description',
            'is_uc_required', 'uc_submitted', 'uc_submission_date',
            'uc_verified', 'uc_verification_date', 'status',
            'created_by', 'created_by_name', 'created_at',
            'approved_by', 'approved_by_name', 'approved_at',
            'updated_at', 'total_payments', 'remaining_amount',
            'can_edit', 'can_approve', 'can_reject', 'uc_documents'
        ]
        read_only_fields = [
            'voucher_number', 'created_by', 'created_at', 'updated_at',
            'approved_by', 'approved_at', 'uc_submission_date', 'uc_verification_date'
        ]
    
    def get_total_payments(self, obj):
        return obj.total_payments_for_work
    
    def get_remaining_amount(self, obj):
        return obj.remaining_sanctioned_amount
    
    def validate(self, data):
        work = data.get('work') or (self.instance.work if self.instance else None)
        amount = data.get('amount')
        
        if work and amount:
            # Calculate remaining amount excluding current payment if updating
            current_payment_id = self.instance.id if self.instance else None
            total_approved = Payment.objects.filter(
                work=work,
                status__in=['approved', 'paid']
            ).exclude(id=current_payment_id).aggregate(
                total=models.Sum('amount')
            )['total'] or Decimal('0.00')
            
            remaining = work.sanctioned_amount - total_approved
            
            if amount > remaining:
                raise serializers.ValidationError(
                    f"Payment amount ({amount}) exceeds remaining sanctioned amount ({remaining})"
                )
        
        return data
    
    def create(self, validated_data):
        validated_data['created_by'] = self.context['request'].user
        return super().create(validated_data)

class PaymentCreateSerializer(PaymentSerializer):
    """Serializer for payment creation with additional validation"""
    class Meta(PaymentSerializer.Meta):
        fields = PaymentSerializer.Meta.fields

class PaymentApprovalSerializer(serializers.ModelSerializer):
    """Serializer for payment approval actions"""
    class Meta:
        model = Payment
        fields = ['status', 'approved_by', 'approved_at']
        read_only_fields = ['approved_by', 'approved_at']
    
    def update(self, instance, validated_data):
        user = self.context['request'].user
        new_status = validated_data.get('status')
        
        # Only certain roles can approve payments
        if user.role not in ['super_admin', 'district_admin', 'taluka_officer']:
            raise serializers.ValidationError("You don't have permission to approve payments")
        
        if new_status in ['approved', 'paid']:
            instance.approved_by = user
            instance.approved_at = timezone.now()
        
        instance.status = new_status
        instance.save()
        
        return instance
class PaymentUpdateSerializer(serializers.ModelSerializer):
    """Serializer for updating payments"""
    
    class Meta:
        model = Payment
        fields = [
            'voucher_number', 'payment_type', 'amount', 'payment_date',
            'description', 'is_uc_required'
        ]
        read_only_fields = ['work']
        extra_kwargs = {
            'voucher_number': {'required': True},
            'payment_type': {'required': True},
            'amount': {'required': True},
            'payment_date': {'required': True},
        }

    def to_internal_value(self, data):
        """Log the incoming data"""
        print("🔄 PaymentUpdateSerializer.to_internal_value()")
        print("📦 Raw input data:", data)
        result = super().to_internal_value(data)
        print("✅ Processed internal data:", result)
        return result

    def validate(self, data):
        """Additional validation for updates"""
        print("🔍 PaymentUpdateSerializer.validate()")
        print("📦 Validation data:", data)
        
        payment = self.instance
        if not payment:
            raise serializers.ValidationError("Payment instance not found")
        
        print(f"📄 Payment instance: {payment.voucher_number}, Status: {payment.status}")

        # Prevent editing if payment is not pending
        if payment.status != 'pending':
            error_msg = f"Only pending payments can be edited. Current status: {payment.status}"
            print(f"❌ {error_msg}")
            raise serializers.ValidationError(error_msg)
        
        print("✅ Payment validation passed")
        return data
    
    def validate_voucher_number(self, value):
        """Validate voucher number"""
        print(f"🔍 Validating voucher_number: {value}")
        if not value or value.strip() == '':
            raise serializers.ValidationError("Voucher number is required")
        return value

    def validate_amount(self, value):
        """Validate amount"""
        print(f"🔍 Validating amount: {value}")
        if value <= 0:
            raise serializers.ValidationError("Amount must be greater than 0")

        # Check if amount is a valid decimal
        try:
            float(value)
        except (TypeError, ValueError):
            raise serializers.ValidationError("Amount must be a valid number")

        return value

    def validate_payment_date(self, value):
        """Validate payment date"""
        print(f"🔍 Validating payment_date: {value}")
        if not value:
            raise serializers.ValidationError("Payment date is required")

        # Check if it's a valid date
        from django.utils import timezone
        if value > timezone.now().date():
            raise serializers.ValidationError("Payment date cannot be in the future")

        return value
    def update(self, instance, validated_data):
        """Custom update method with detailed logging"""
        print("🔄 PaymentUpdateSerializer.update()")
        print(f"📝 Updating payment ID: {instance.id}")
        print(f"📄 Payment details - Voucher: {instance.voucher_number}, Amount: {instance.amount}, Type: {instance.payment_type}")
        print(f"🆕 New data: {validated_data}")
        
        try:
            # Update the instance fields
            for attr, value in validated_data.items():
                old_value = getattr(instance, attr)
                print(f"📝 Updating {attr}: {old_value} -> {value}")
                setattr(instance, attr, value)
            
            print("💾 Saving payment instance...")
            instance.save()
            print("✅ Payment updated successfully!")
            
            return instance
            
        except Exception as e:
            print(f"❌ Error saving payment: {str(e)}")
            raise

class UCSubmissionSerializer(serializers.ModelSerializer):
    """Serializer for UC submission"""
    class Meta:
        model = Payment
        fields = ['uc_submitted', 'uc_submission_date']
        read_only_fields = ['uc_submission_date']
    
    def update(self, instance, validated_data):
        uc_submitted = validated_data.get('uc_submitted', False)
        
        if uc_submitted and not instance.uc_submitted:
            instance.uc_submission_date = timezone.now()
        
        instance.uc_submitted = uc_submitted
        instance.save()
        
        return instance