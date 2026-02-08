from rest_framework import permissions

class IsSuperAdmin(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == 'super_admin'

class IsDistrictAdmin(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role in ['super_admin', 'district_admin']

class IsTalukaOfficer(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role in ['super_admin', 'district_admin', 'taluka_officer']

class IsFieldOfficer(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role in ['super_admin', 'district_admin', 'taluka_officer', 'village_officer', 'field_officer']

class CanEditWork(permissions.BasePermission):
    def has_object_permission(self, request, view, obj):
        user = request.user
        if user.role == 'super_admin':
            return True
        elif user.role == 'district_admin':
            return True  # District admin can edit all works in their district
        elif user.role == 'taluka_officer':
            return obj.taluka == user.taluka
        elif user.role == 'field_officer':
            return obj.assigned_officer == user or obj.created_by == user
        return False