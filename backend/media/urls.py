from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import WorkPhotoViewSet, WorkDocumentViewSet

router = DefaultRouter()
router.register(r'photos', WorkPhotoViewSet, basename='workphoto')
router.register(r'documents', WorkDocumentViewSet, basename='workdocument')

urlpatterns = [
    path('', include(router.urls)),
]