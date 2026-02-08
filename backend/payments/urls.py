from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import PaymentViewSet, UCDocumentViewSet

router = DefaultRouter()
router.register(r'payments', PaymentViewSet, basename='payment')
router.register(r'uc-documents', UCDocumentViewSet, basename='ucdocument')

urlpatterns = [
    path('', include(router.urls)),
]