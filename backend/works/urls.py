from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views
from .views import works_stats

# Create a router and register our viewsets with it
router = DefaultRouter()
router.register(r'districts', views.DistrictViewSet, basename='district')
router.register(r'talukas', views.TalukaViewSet, basename='taluka')
router.register(r'villages', views.VillageViewSet, basename='village')
router.register(r'works', views.WorkViewSet, basename='work')

urlpatterns = [
    # Include the router URLs
    path('', include(router.urls)),
    
    # Works Statistics
    path('stats/', works_stats, name='works-stats'),
    
    # Nested progress updates for specific work
    path('works/<int:work_pk>/progress/', views.WorkProgressViewSet.as_view({
        'get': 'list',
        'post': 'create'
    }), name='work-progress'),
    
    # Individual progress update operations
    path('works/<int:work_pk>/progress/<int:pk>/', views.WorkProgressViewSet.as_view({
        'get': 'retrieve',
        'put': 'update',
        'patch': 'partial_update', 
        'delete': 'destroy'
    }), name='work-progress-detail'),
]