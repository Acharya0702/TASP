from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from django.db.models import Q
import base64
from django.core.files.base import ContentFile
import uuid
from .models import WorkPhoto, WorkDocument
from .serializers import WorkPhotoSerializer, WorkDocumentSerializer, DocumentApprovalSerializer
from utils.permissions import IsFieldOfficer, IsTalukaOfficer, IsDistrictAdmin
from django.utils import timezone

class WorkPhotoViewSet(viewsets.ModelViewSet):
    serializer_class = WorkPhotoSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['work', 'progress_update']

    def create(self, request, *args, **kwargs):
        print("=" * 50)
        print("🖼️ PHOTO UPLOAD REQUEST RECEIVED")
        print("=" * 50)
        
        # Log request details
        print(f"👤 User: {request.user} (ID: {request.user.id})")
        print(f"🔑 Authenticated: {request.user.is_authenticated}")
        
        # Log all POST data
        print("📦 POST Data:")
        for key, value in request.data.items():
            print(f"   {key}: {value} (type: {type(value)})")
        
        # Log all FILES
        print("📁 FILES:")
        for key, file in request.FILES.items():
            print(f"   {key}: {file.name} ({file.size} bytes, type: {file.content_type})")
        
        # Log request headers
        print("📋 Headers:")
        for key, value in request.META.items():
            if key.startswith('HTTP_'):
                print(f"   {key}: {value}")
        
        try:
            # Manually validate the serializer to see detailed errors
            print("🔍 Validating serializer...")
            serializer = self.get_serializer(data=request.data)
            if not serializer.is_valid():
                print("❌ SERIALIZER VALIDATION ERRORS:")
                for field, errors in serializer.errors.items():
                    print(f"   {field}: {errors}")
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            
            print("✅ Serializer validation passed")
            
            # Continue with normal create
            response = super().create(request, *args, **kwargs)
            print("✅ Photo uploaded successfully")
            return response
            
        except Exception as e:
            print(f"❌ Unexpected error: {str(e)}")
            print(f"❌ Error type: {type(e)}")
            import traceback
            traceback.print_exc()
            raise

    def get_serializer_context(self):
        """Add request to serializer context"""
        context = super().get_serializer_context()
        context['request'] = self.request
        return context
    serializer_class = WorkPhotoSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['work', 'progress_update']

    def get_queryset(self):
        user = self.request.user
        queryset = WorkPhoto.objects.select_related('work', 'taken_by')
        
        # Role-based filtering
        if user.role == 'field_officer':
            queryset = queryset.filter(taken_by=user)
        elif user.role == 'taluka_officer' and user.taluka:
            queryset = queryset.filter(work__taluka=user.taluka)
        elif user.role == 'village_officer' and user.village:
            queryset = queryset.filter(work__village=user.village)
        elif user.role == 'contractor':
            # Contractors can only see photos of works assigned to them
            queryset = queryset.filter(work__assigned_officer=user)
        
        return queryset

    def perform_create(self, serializer):
        serializer.save(taken_by=self.request.user)

    @action(detail=False, methods=['post'], url_path='upload-with-gps')
    def upload_with_gps(self, request):
        """
        Special endpoint for mobile app to upload photos with GPS data
        Expected data: { work_id, image (base64), latitude, longitude, accuracy, caption }
        """
        try:
            work_id = request.data.get('work_id')
            image_data = request.data.get('image')
            latitude = request.data.get('latitude')
            longitude = request.data.get('longitude')
            accuracy = request.data.get('accuracy')
            caption = request.data.get('caption', '')
            
            # Validate required fields
            if not work_id or not image_data:
                return Response(
                    {'error': 'work_id and image are required'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Validate GPS coordinates (SRD requires < 20 meters accuracy)
            if not latitude or not longitude:
                return Response(
                    {'error': 'GPS coordinates are required for geo-tagged photos'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            if accuracy and float(accuracy) > 20:
                return Response(
                    {'error': f'GPS accuracy {accuracy}m exceeds required 20m limit'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            # Get work instance
            from works.models import Work
            try:
                work = Work.objects.get(id=work_id)
            except Work.DoesNotExist:
                return Response(
                    {'error': 'Work not found'},
                    status=status.HTTP_404_NOT_FOUND
                )
            
            # Convert base64 image to file
            format, imgstr = image_data.split(';base64,')
            ext = format.split('/')[-1]
            image_file = ContentFile(
                base64.b64decode(imgstr),
                name=f'{work.work_id}_{uuid.uuid4()}.{ext}'
            )
            
            # Create photo instance
            photo_data = {
                'work': work.id,
                'image': image_file,
                'caption': caption,
                'latitude': latitude,
                'longitude': longitude,
                'accuracy': accuracy,
            }
            
            serializer = self.get_serializer(data=photo_data)
            serializer.is_valid(raise_exception=True)
            photo = serializer.save(taken_by=request.user)
            
            return Response(
                {
                    'message': 'Photo uploaded successfully',
                    'photo': WorkPhotoSerializer(photo).data
                },
                status=status.HTTP_201_CREATED
            )
            
        except Exception as e:
            return Response(
                {'error': f'Upload failed: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @action(detail=False, methods=['get'], url_path='by-work/(?P<work_id>[^/.]+)')
    def by_work(self, request, work_id=None):
        """Get all photos for a specific work"""
        photos = self.get_queryset().filter(work_id=work_id)
        serializer = self.get_serializer(photos, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'], url_path='map-locations')
    def map_locations(self, request):
        """Get photo locations for map display (SRD requirement)"""
        photos = self.get_queryset().filter(
            latitude__isnull=False, 
            longitude__isnull=False
        )[:100]  # Limit for performance
        
        locations = []
        for photo in photos:
            locations.append({
                'id': photo.id,
                'work_id': photo.work.work_id,
                'work_title': photo.work.title,
                'latitude': float(photo.latitude),
                'longitude': float(photo.longitude),
                'caption': photo.caption,
                'timestamp': photo.timestamp,
                'image_url': photo.image.url if photo.image else None,
                'thumbnail_url': photo.thumbnail.url if photo.thumbnail else None,
            })
        
        return Response({'locations': locations})

class WorkDocumentViewSet(viewsets.ModelViewSet):
    serializer_class = WorkDocumentSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['work', 'document_type', 'is_approved']

    def get_queryset(self):
        user = self.request.user
        queryset = WorkDocument.objects.select_related('work', 'uploaded_by', 'approved_by')
        
        # Role-based filtering
        if user.role == 'field_officer':
            queryset = queryset.filter(uploaded_by=user)
        elif user.role == 'taluka_officer' and user.taluka:
            queryset = queryset.filter(work__taluka=user.taluka)
        elif user.role == 'village_officer' and user.village:
            queryset = queryset.filter(work__village=user.village)
        elif user.role == 'contractor':
            # Contractors can only see documents of works assigned to them
            queryset = queryset.filter(work__assigned_officer=user)
        
        return queryset

    def perform_create(self, serializer):
        serializer.save(uploaded_by=self.request.user)

    @action(detail=False, methods=['get'], url_path='by-work/(?P<work_id>[^/.]+)')
    def by_work(self, request, work_id=None):
        """Get all documents for a specific work"""
        documents = self.get_queryset().filter(work_id=work_id)
        serializer = self.get_serializer(documents, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'], url_path='types')
    def document_types(self, request):
        """Get available document types"""
        return Response({
            'document_types': dict(WorkDocument.DOCUMENT_TYPES)
        })

    @action(detail=True, methods=['get'], url_path='download')
    def download_document(self, request, pk=None):
        """Download document file"""
        try:
            document = self.get_object()

            print(f"📥 Download request for document: {document.name}")
            print(f"📁 File path: {document.file.path}")
            print(f"🌐 File URL: {document.file.url}")

            # Check if file exists physically
            if not document.file:
                return Response(
                    {'error': 'File not found'},
                    status=status.HTTP_404_NOT_FOUND
                )

            # Log download activity
            from users.models import UserActivityLog
            UserActivityLog.objects.create(
                user=request.user,
                action=f'Downloaded document: {document.name}',
                ip_address=self.get_client_ip(request),
                user_agent=request.META.get('HTTP_USER_AGENT', '')
            )

            # Return file information for frontend to handle download
            return Response({
                'download_url': document.file.url,
                'file_url': document.file.url,  # Add this for direct access
                'filename': document.name,
                'file_path': document.file.name,
                'content_type': self.get_content_type(document.get_file_extension())
            })

        except Exception as e:
            print(f"❌ Download error: {str(e)}")
            return Response(
                {'error': f'Download failed: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    @action(detail=True, methods=['post'], url_path='approve')
    def approve_document(self, request, pk=None):
        """Approve/unapprove a document"""
        try:
            print(f"🔍 Starting document approval for document ID: {pk}")
            print(f"👤 User: {request.user.username} (Role: {request.user.role})")
            print(f"📦 Request data: {request.data}")

            # Get the document
            document = self.get_object()
            print(f"📄 Document found: {document.name} (Current approved: {document.is_approved})")

            # Check if user has permission to approve documents
            allowed_roles = ['super_admin', 'district_admin', 'taluka_officer']
            if request.user.role not in allowed_roles:
                error_msg = f'User {request.user.username} with role {request.user.role} cannot approve documents'
                print(f"❌ Permission denied: {error_msg}")
                return Response(
                    {'error': 'You do not have permission to approve documents. Only Super Admins, District Admins, and Taluka Officers can approve documents.'},
                    status=status.HTTP_403_FORBIDDEN
                )

            # Get approval status from request (default to toggle if not provided)
            is_approved = request.data.get('is_approved')
            if is_approved is None:
                # Toggle current status if no specific value provided
                is_approved = not document.is_approved
            else:
                # Convert to boolean if provided as string
                if isinstance(is_approved, str):
                    is_approved = is_approved.lower() == 'true'

            print(f"🔄 Setting approval status to: {is_approved}")

            # Update document
            document.is_approved = is_approved

            if document.is_approved:
                document.approved_by = request.user
                document.approved_at = timezone.now()
                message = 'Document approved successfully'
                print(f"✅ Document approved by {request.user.username}")
            else:
                document.approved_by = None
                document.approved_at = None
                message = 'Document approval revoked'
                print(f"🔄 Document approval revoked by {request.user.username}")

            # Save the document
            document.save()
            print(f"💾 Document saved successfully")

            # Return success response
            response_data = {
                'message': message,
                'document_id': document.id,
                'is_approved': document.is_approved,
                'approved_by': document.approved_by.username if document.approved_by else None,
                'approved_at': document.approved_at,
            }

            print(f"📤 Sending response: {response_data}")
            return Response(response_data)

        except WorkDocument.DoesNotExist:
            print(f"❌ Document with ID {pk} does not exist")
            return Response(
                {'error': 'Document not found'},
                status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:
            error_msg = f'Document approval failed: {str(e)}'
            print(f"❌ {error_msg}")
            import traceback
            traceback.print_exc()

            return Response(
                {'error': error_msg},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    @action(detail=False, methods=['get'], url_path='stats')
    def document_stats(self, request):
        """Get document statistics"""
        user = request.user
        queryset = self.get_queryset()
        
        stats = {
            'total': queryset.count(),
            'by_type': {},
            'approved': queryset.filter(is_approved=True).count(),
            'pending_approval': queryset.filter(is_approved=False).count(),
        }
        
        # Count by document type
        for doc_type in WorkDocument.DOCUMENT_TYPES:
            count = queryset.filter(document_type=doc_type[0]).count()
            stats['by_type'][doc_type[1]] = count
            
        return Response(stats)

    def get_content_type(self, extension):
        """Get content type for file extension"""
        content_types = {
            '.pdf': 'application/pdf',
            '.doc': 'application/msword',
            '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            '.xls': 'application/vnd.ms-excel',
            '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.png': 'image/png',
            '.txt': 'text/plain',
        }
        return content_types.get(extension, 'application/octet-stream')

    def get_client_ip(self, request):
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR')
        return ip