from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import ReportTemplateViewSet, GeneratedReportViewSet, ReportViewSet


router = DefaultRouter()
router.register(r'templates', ReportTemplateViewSet, basename='reporttemplate')
router.register(r'generated', GeneratedReportViewSet, basename='generatedreport')

# Note: We don't register ReportViewSet with router since it uses custom actions

urlpatterns = [
    path('', include(router.urls)),
    
    # Add explicit paths for ReportViewSet custom actions
    path('generate/', ReportViewSet.as_view({'post': 'generate_report'}), name='report-generate'),
    path('types/', ReportViewSet.as_view({'get': 'report_types'}), name='report-types'),
    path('stats/', ReportViewSet.as_view({'get': 'report_stats'}), name='report-stats'),
]