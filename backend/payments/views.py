from rest_framework import viewsets, status, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from django.db.models import Sum, Q, Count
from django.utils import timezone
from .models import Payment, UCDocument
from .serializers import (
    PaymentSerializer, PaymentCreateSerializer, PaymentApprovalSerializer,
    UCSubmissionSerializer, UCDocumentSerializer
)
from utils.permissions import IsDistrictAdmin, IsTalukaOfficer

class PaymentViewSet(viewsets.ModelViewSet):
    serializer_class = PaymentSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['work', 'payment_type', 'status', 'uc_submitted', 'uc_verified']
    
    def get_queryset(self):
        user = self.request.user
        queryset = Payment.objects.select_related(
            'work', 'created_by', 'approved_by'
        ).prefetch_related('uc_documents')
        
        # Role-based filtering
        if user.role == 'field_officer':
            queryset = queryset.filter(created_by=user)
        elif user.role == 'taluka_officer' and user.taluka:
            queryset = queryset.filter(work__taluka=user.taluka)
        elif user.role == 'village_officer' and user.village:
            queryset = queryset.filter(work__village=user.village)
        elif user.role == 'contractor':
            queryset = queryset.filter(work__assigned_officer=user)
        
        return queryset
    
    def get_serializer_class(self):
        if self.action == 'create':
            return PaymentCreateSerializer
        return super().get_serializer_class()
    
    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)
    def update(self, request, *args, **kwargs):
        """Override update to add logging"""
        print("🔄 PaymentViewSet.update() called")
        print(f"👤 User: {request.user.username}")
        print(f"📦 Request data: {request.data}")
        print(f"🔧 Partial: {kwargs.get('partial', False)}")
        
        try:
            response = super().update(request, *args, **kwargs)
            print("✅ Update successful")
            return response
        except Exception as e:
            print(f"❌ Update failed: {str(e)}")
            raise

    def get_client_ip(self, request):
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR')
        return ip
    
    @action(detail=False, methods=['get'], url_path='by-work/(?P<work_id>[^/.]+)')
    def by_work(self, request, work_id=None):
        """Get all payments for a specific work"""
        payments = self.get_queryset().filter(work_id=work_id)
        serializer = self.get_serializer(payments, many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['post'], url_path='approve')
    def approve_payment(self, request, pk=None):
        """Approve a payment - DIRECT UPDATE WITHOUT SERIALIZER"""
        try:
            print(f"🔄 Starting payment approval for payment ID: {pk}")
            payment = self.get_object()
            print(f"📄 Payment found: {payment.voucher_number}, Current status: {payment.status}")
            
            # Check if user has permission to approve
            allowed_roles = ['super_admin', 'district_admin', 'taluka_officer']
            if request.user.role not in allowed_roles:
                error_msg = f'User {request.user.username} with role {request.user.role} cannot approve payments'
                print(f"❌ Permission denied: {error_msg}")
                return Response(
                    {'error': 'You do not have permission to approve payments. Only Super Admins, District Admins, and Taluka Officers can approve payments.'},
                    status=status.HTTP_403_FORBIDDEN
                )
            
            # Check if payment can be approved
            allowed_statuses = ['pending', 'rejected']
            if payment.status not in allowed_statuses:
                error_msg = f'Payment with status "{payment.status}" cannot be approved. Only pending or rejected payments can be approved.'
                print(f"❌ Invalid status: {error_msg}")
                return Response(
                    {'error': error_msg},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            print(f"✅ Permission and status check passed. Updating payment...")
            
            # DIRECT UPDATE - No serializer for status changes
            payment.status = 'approved'
            payment.approved_by = request.user
            payment.approved_at = timezone.now()
            
            print(f"💾 Saving payment with status: {payment.status}")
            payment.save()
            print(f"✅ Payment saved successfully")
            
            # Log the activity
            from users.models import UserActivityLog
            UserActivityLog.objects.create(
                user=request.user,
                action=f'Approved payment: {payment.voucher_number}',
                ip_address=self.get_client_ip(request),
                user_agent=request.META.get('HTTP_USER_AGENT', '')
            )
            print(f"📝 Activity logged")
            
            # Return success response
            serializer = PaymentSerializer(payment)
            response_data = {
                'message': 'Payment approved successfully',
                'payment': serializer.data
            }
            print(f"📤 Sending response: {response_data}")
            
            return Response(response_data)
            
        except Exception as e:
            error_msg = f'Payment approval failed: {str(e)}'
            print(f"❌ {error_msg}")
            import traceback
            traceback.print_exc()
            
            return Response(
                {'error': error_msg},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @action(detail=True, methods=['post'], url_path='reject')
    def reject_payment(self, request, pk=None):
        """Reject an approved payment (change back to pending)"""
        try:
            print(f"🔄 Starting payment rejection for payment ID: {pk}")
            payment = self.get_object()
            print(f"📄 Payment found: {payment.voucher_number}, Current status: {payment.status}")
            
            # Check if user has permission to reject
            allowed_roles = ['super_admin', 'district_admin', 'taluka_officer']
            if request.user.role not in allowed_roles:
                error_msg = f'User {request.user.username} with role {request.user.role} cannot reject payments'
                print(f"❌ Permission denied: {error_msg}")
                return Response(
                    {'error': 'You do not have permission to reject payments. Only Super Admins, District Admins, and Taluka Officers can reject payments.'},
                    status=status.HTTP_403_FORBIDDEN
                )
            
            # Check if payment can be rejected (only approved payments)
            if payment.status != 'approved':
                error_msg = f'Payment with status "{payment.status}" cannot be rejected. Only approved payments can be rejected.'
                print(f"❌ Invalid status: {error_msg}")
                return Response(
                    {'error': error_msg},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            print(f"✅ Permission and status check passed. Rejecting payment...")
            
            # Change status back to pending and clear approval info
            payment.status = 'pending'
            payment.approved_by = None
            payment.approved_at = None
            
            print(f"💾 Saving payment with status: {payment.status}")
            payment.save()
            print(f"✅ Payment rejected successfully")
            
            # Log the activity
            from users.models import UserActivityLog
            UserActivityLog.objects.create(
                user=request.user,
                action=f'Rejected payment: {payment.voucher_number}',
                ip_address=self.get_client_ip(request),
                user_agent=request.META.get('HTTP_USER_AGENT', '')
            )
            print(f"📝 Activity logged")
            
            # Return success response
            serializer = PaymentSerializer(payment)
            response_data = {
                'message': 'Payment rejected successfully. Status changed to pending.',
                'payment': serializer.data
            }
            
            return Response(response_data)
            
        except Exception as e:
            error_msg = f'Payment rejection failed: {str(e)}'
            print(f"❌ {error_msg}")
            import traceback
            traceback.print_exc()
            
            return Response(
                {'error': error_msg},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @action(detail=True, methods=['post'], url_path='submit-uc')
    def submit_uc(self, request, pk=None):
        """Submit Utilization Certificate"""
        payment = self.get_object()
        serializer = UCSubmissionSerializer(
            payment,
            data=request.data,
            context={'request': request}
        )
        
        if serializer.is_valid():
            serializer.save()
            return Response({
                'message': 'Utilization Certificate submitted successfully',
                'payment': PaymentSerializer(payment).data
            })
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=True, methods=['post'], url_path='verify-uc')
    def verify_uc(self, request, pk=None):
        """Verify Utilization Certificate"""
        payment = self.get_object()
        user = request.user
        
        if user.role not in ['super_admin', 'district_admin', 'taluka_officer']:
            return Response(
                {'error': 'You do not have permission to verify UC'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        payment.uc_verified = True
        payment.uc_verification_date = timezone.now()
        payment.save()
        
        return Response({
            'message': 'Utilization Certificate verified successfully',
            'payment': PaymentSerializer(payment).data
        })
    
    @action(detail=False, methods=['get'], url_path='stats')
    def payment_stats(self, request):
        """Get payment statistics"""
        user = request.user
        queryset = self.get_queryset()
        
        stats = {
            'total_payments': queryset.count(),
            'total_amount': queryset.aggregate(total=Sum('amount'))['total'] or 0,
            'pending_approval': queryset.filter(status='pending').count(),
            'approved_payments': queryset.filter(status='approved').count(),
            'paid_payments': queryset.filter(status='paid').count(),
            'uc_pending': queryset.filter(is_uc_required=True, uc_submitted=False).count(),
            'uc_verified': queryset.filter(uc_verified=True).count(),
        }
        
        # Amount by status
        amount_by_status = queryset.values('status').annotate(
            total_amount=Sum('amount'),
            count=Count('id')
        )
        stats['amount_by_status'] = list(amount_by_status)
        
        return Response(stats)
    
    @action(detail=False, methods=['get'], url_path='financial-summary')
    def financial_summary(self, request):
        """Get financial summary for dashboard"""
        from works.models import Work
        
        user = request.user
        works_queryset = Work.objects.all()
        
        # Apply role-based filtering to works
        if user.role == 'field_officer':
            works_queryset = works_queryset.filter(assigned_officer=user)
        elif user.role == 'taluka_officer' and user.taluka:
            works_queryset = works_queryset.filter(taluka=user.taluka)
        elif user.role == 'village_officer' and user.village:
            works_queryset = works_queryset.filter(village=user.village)
        
        total_sanctioned = works_queryset.aggregate(
            total=Sum('sanctioned_amount')
        )['total'] or 0
        
        total_paid = Payment.objects.filter(
            work__in=works_queryset,
            status__in=['approved', 'paid']
        ).aggregate(total=Sum('amount'))['total'] or 0
        
        utilization_percentage = (total_paid / total_sanctioned * 100) if total_sanctioned > 0 else 0
        
        return Response({
            'total_sanctioned_amount': total_sanctioned,
            'total_payments_made': total_paid,
            'remaining_balance': total_sanctioned - total_paid,
            'utilization_percentage': round(utilization_percentage, 2),
            'total_works': works_queryset.count(),
            'works_with_payments': works_queryset.filter(payments__isnull=False).distinct().count(),
        })

class UCDocumentViewSet(viewsets.ModelViewSet):
    serializer_class = UCDocumentSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        return UCDocument.objects.select_related('payment', 'uploaded_by')
    
    def perform_create(self, serializer):
        serializer.save(uploaded_by=self.request.user)

    def get_client_ip(self, request):
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR')
        return ip
    
    @action(detail=True, methods=['get'], url_path='download')
    def download_document(self, request, pk=None):
        """Download UC document"""
        document = self.get_object()
        
        # Log download activity
        from users.models import UserActivityLog
        UserActivityLog.objects.create(
            user=request.user,
            action=f'Downloaded UC document: {document.name}',
            ip_address=self.get_client_ip(request),
            user_agent=request.META.get('HTTP_USER_AGENT', '')
        )
        
        return Response({
            'download_url': document.document.url,
            'filename': document.name
        })
    
    def get_client_ip(self, request):
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR')
        return ip