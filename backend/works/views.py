from rest_framework import viewsets, permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from django.db.models import Count, Q
from .models import District, Taluka, Village, Work, WorkProgress
from .serializers import (
    DistrictSerializer, TalukaSerializer, VillageSerializer,
    WorkListSerializer, WorkDetailSerializer, WorkCreateSerializer, WorkProgressSerializer, WorkUpdateSerializer
)

class DistrictViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = District.objects.all()
    serializer_class = DistrictSerializer
    permission_classes = [permissions.IsAuthenticated]

class TalukaViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = TalukaSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['district']

    def get_queryset(self):
        user = self.request.user
        if user.role == 'taluka_officer' and user.taluka:
            return Taluka.objects.filter(id=user.taluka.id)
        return Taluka.objects.all()

class VillageViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = VillageSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['taluka']

    def get_queryset(self):
        user = self.request.user
        if user.role == 'village_officer' and user.village:
            return Village.objects.filter(id=user.village.id)
        return Village.objects.all()

class WorkViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['district', 'taluka', 'village', 'department', 'scheme', 'status']

    def get_queryset(self):
        user = self.request.user
        queryset = Work.objects.all()
        
        if user.role == 'field_officer':
            queryset = queryset.filter(assigned_officer=user)
        elif user.role == 'taluka_officer' and user.taluka:
            queryset = queryset.filter(taluka=user.taluka)
        elif user.role == 'village_officer' and user.village:
            queryset = queryset.filter(village=user.village)
        
        return queryset.select_related(
            'district', 'taluka', 'village', 'assigned_officer'
        )

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return WorkDetailSerializer
        elif self.action == 'create':
            return WorkCreateSerializer
        elif self.action in ['update', 'partial_update']:
            return WorkUpdateSerializer  # Use update serializer for updates
        return WorkListSerializer

    def perform_create(self, serializer):
        # This will be handled by the serializer's create method
        serializer.save()
    
    def perform_update(self, serializer):
        # For updates, we don't need to set created_by
        serializer.save()
class WorkProgressViewSet(viewsets.ModelViewSet):
    serializer_class = WorkProgressSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        work_pk = self.kwargs.get('work_pk')
        return WorkProgress.objects.filter(work_id=work_pk)

    def get_serializer_class(self):
        print(f"🔧 Using serializer: WorkProgressSerializer")
        return WorkProgressSerializer

    def create(self, request, *args, **kwargs):
        print(f"📨 Received progress update request for work: {kwargs.get('work_pk')}")
        print(f"📦 Request data: {request.data}")
        print(f"👤 User: {request.user.id} - {request.user.username}")
        
        try:
            response = super().create(request, *args, **kwargs)
            print(f"✅ Progress update created successfully: {response.data}")
            return response
        except Exception as e:
            print(f"❌ Error in progress create: {e}")
            print(f"❌ Error type: {type(e)}")
            raise

    def perform_create(self, serializer):
        work_pk = self.kwargs.get('work_pk')
        print(f"🔄 perform_create called for work: {work_pk}")
        
        try:
            work = Work.objects.get(pk=work_pk)
            print(f"📋 Found work: {work.work_id} - {work.title}")
            
            # Save the progress update
            print(f"💾 Saving progress update...")
            progress_instance = serializer.save(
                work=work, 
                reported_by=self.request.user
            )
            print(f"✅ Progress update saved: {progress_instance.id}")
            
            # Update work's current progress
            new_progress = serializer.validated_data['progress_percentage']
            print(f"📊 Updating work progress from {work.current_progress}% to {new_progress}%")
            
            work.current_progress = new_progress
            
            # Update work status based on progress
            if work.current_progress >= 100:
                work.status = 'completed'
                from django.utils import timezone
                work.actual_completion_date = timezone.now().date()
                print(f"🎯 Work marked as completed")
            elif work.current_progress > 0 and work.status == 'sanctioned':
                work.status = 'in_progress'
                print(f"🔄 Work status changed to in_progress")
            
            work.save()
            print(f"✅ Work {work.work_id} updated successfully")
            
        except Work.DoesNotExist:
            print(f"❌ Work with pk {work_pk} does not exist")
            raise
        except Exception as e:
            print(f"❌ Error in perform_create: {e}")
            raise

@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def works_stats(request):
    """
    Get statistics for dashboard
    URL: /api/works/stats/
    """
    try:
        print("📊 Works stats endpoint called")  # Debug log
        
        # Get all works (you can add role-based filtering later)
        works = Work.objects.all()
        print(f"📊 Found {works.count()} total works")  # Debug log
        
        # Calculate statistics
        stats = {
            'total': works.count(),
            'in_progress': works.filter(status='in_progress').count(),
            'completed': works.filter(status='completed').count(),
            'delayed': works.filter(status='delayed').count(),
            'sanctioned': works.filter(status='sanctioned').count(),
        }
        
        print(f"📊 Stats calculated: {stats}")  # Debug log
        return Response(stats)
        
    except Exception as e:
        print(f"❌ Error in works_stats: {str(e)}")  # Debug log
        return Response(
            {'error': f'Failed to fetch statistics: {str(e)}'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )