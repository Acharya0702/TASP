from django.core.exceptions import ValidationError
import os
from PIL import Image
import exifread

def validate_file_size(value):
    filesize = value.size
    if filesize > 10 * 1024 * 1024:  # 10MB limit
        raise ValidationError("The maximum file size that can be uploaded is 10MB")
    return value

def validate_image_extension(value):
    ext = os.path.splitext(value.name)[1]
    valid_extensions = ['.jpg', '.jpeg', '.png', '.gif', '.bmp']
    if not ext.lower() in valid_extensions:
        raise ValidationError('Unsupported file extension. Supported: jpg, jpeg, png, gif, bmp')

def validate_document_extension(value):
    ext = os.path.splitext(value.name)[1]
    valid_extensions = ['.pdf', '.doc', '.docx', '.xls', '.xlsx', '.txt']
    if not ext.lower() in valid_extensions:
        raise ValidationError('Unsupported document extension. Supported: pdf, doc, docx, xls, xlsx, txt')

def extract_exif_data(image_path):
    """Extract EXIF data including GPS coordinates from image"""
    try:
        with open(image_path, 'rb') as f:
            tags = exifread.process_file(f)
            
        exif_data = {}
        
        # Extract GPS coordinates if available
        if 'GPS GPSLatitude' in tags and 'GPS GPSLongitude' in tags:
            lat = tags['GPS GPSLatitude']
            lon = tags['GPS GPSLongitude']
            lat_ref = tags.get('GPS GPSLatitudeRef', 'N')
            lon_ref = tags.get('GPS GPSLongitudeRef', 'E')
            
            # Convert to decimal degrees
            lat_decimal = convert_to_degrees(lat)
            if lat_ref.values[0] != 'N':
                lat_decimal = -lat_decimal
                
            lon_decimal = convert_to_degrees(lon)
            if lon_ref.values[0] != 'E':
                lon_decimal = -lon_decimal
                
            exif_data['latitude'] = lat_decimal
            exif_data['longitude'] = lon_decimal
        
        # Extract timestamp
        if 'EXIF DateTimeOriginal' in tags:
            exif_data['timestamp'] = tags['EXIF DateTimeOriginal']
            
        return exif_data
    except Exception:
        return {}

def convert_to_degrees(value):
    """Convert GPS coordinates to decimal degrees"""
    d = float(value.values[0].num) / float(value.values[0].den)
    m = float(value.values[1].num) / float(value.values[1].den)
    s = float(value.values[2].num) / float(value.values[2].den)
    return d + (m / 60.0) + (s / 3600.0)