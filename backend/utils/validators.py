import re
from rest_framework.exceptions import ValidationError

def validate_phone_number(value):
    """Validate Indian phone numbers"""
    pattern = r'^[6-9]\d{9}$'
    if not re.match(pattern, value):
        raise ValidationError('Enter a valid 10-digit Indian phone number')

def validate_file_size(file, max_size_mb=10):
    """Validate file size"""
    max_size = max_size_mb * 1024 * 1024
    if file.size > max_size:
        raise ValidationError(f'File size should not exceed {max_size_mb} MB.')

def sanitize_input(value):
    """Basic input sanitization"""
    if not value:
        return value
    # Remove potentially dangerous characters
    return re.sub(r'[<>{}]', '', str(value)).strip()