from rest_framework import serializers
from django.contrib.auth.password_validation import validate_password
from .models import User

class UserSerializer(serializers.ModelSerializer):
    taluka_name = serializers.CharField(source='taluka.name', read_only=True)
    village_name = serializers.CharField(source='village.name', read_only=True)
    district_name = serializers.CharField(source='taluka.district.name', read_only=True, allow_null=True)
    
    class Meta:
        model = User
        fields = ('id', 'username', 'email', 'first_name', 'last_name',
                 'role', 'phone', 'department', 'taluka', 'village',
                 'taluka_name', 'village_name', 'district_name',
                 'is_active', 'date_joined', 'last_login')
        read_only_fields = ('date_joined', 'last_login')

class UserCreateSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, validators=[validate_password])
    
    class Meta:
        model = User
        fields = ('username', 'email', 'first_name', 'last_name', 'password',
                 'role', 'phone', 'department', 'taluka', 'village')

    def create(self, validated_data):
        password = validated_data.pop('password')
        user = User.objects.create_user(**validated_data)
        user.set_password(password)
        user.save()
        return user

class UserUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('email', 'first_name', 'last_name', 'role', 
                 'phone', 'department', 'taluka', 'village', 'is_active')