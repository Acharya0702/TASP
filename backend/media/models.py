from django.db import models
from django.core.exceptions import ValidationError
from django.utils import timezone  # Add this
from django.contrib.auth import get_user_model
from .validators import validate_file_size, validate_image_extension, validate_document_extension, extract_exif_data
import os
from django.core.files.storage import default_storage

User = get_user_model()

class WorkPhoto(models.Model):
    progress_update = models.ForeignKey('works.WorkProgress', on_delete=models.CASCADE, related_name='photos', null=True, blank=True)
    work = models.ForeignKey('works.Work', on_delete=models.CASCADE, related_name='photos')
    image = models.ImageField(
        upload_to='work_photos/%Y/%m/%d/',
        validators=[validate_file_size, validate_image_extension]
    )
    thumbnail = models.ImageField(upload_to='work_photos/thumbnails/%Y/%m/%d/', null=True, blank=True)
    caption = models.CharField(max_length=255, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    accuracy = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)  # GPS accuracy in meters
    timestamp = models.DateTimeField(auto_now_add=True)
    taken_by = models.ForeignKey(User, on_delete=models.PROTECT)
    exif_data = models.JSONField(null=True, blank=True)  # Store full EXIF data
    
    class Meta:
        app_label = 'media'
        db_table = 'work_photos'
    
    def __str__(self):
        return f"Photo for {self.work.work_id}"
    
    def save(self, *args, **kwargs):
        # Extract EXIF data before saving
        if self.image and not self.exif_data:
            try:
                exif_data = extract_exif_data(self.image.path)
                self.exif_data = exif_data
                
                # Use EXIF GPS data if no coordinates provided
                if not self.latitude and 'latitude' in exif_data:
                    self.latitude = exif_data['latitude']
                if not self.longitude and 'longitude' in exif_data:
                    self.longitude = exif_data['longitude']
                    
            except Exception as e:
                print(f"Error extracting EXIF data: {e}")
        
        super().save(*args, **kwargs)
        
        # Generate thumbnail after saving
        if self.image and not self.thumbnail:
            self.generate_thumbnail()
    
    def generate_thumbnail(self):
        """Generate thumbnail for the photo"""
        try:
            from PIL import Image
            import os
            
            image_path = self.image.path
            thumb_size = (200, 200)
            
            image = Image.open(image_path)
            image.thumbnail(thumb_size, Image.Resampling.LANCZOS)
            
            # Create thumbnail path
            thumb_name = f"thumb_{os.path.basename(self.image.name)}"
            thumb_path = os.path.join('work_photos/thumbnails/', os.path.dirname(self.image.name), thumb_name)
            
            # Save thumbnail
            temp_thumb = os.path.join('/tmp', thumb_name)
            image.save(temp_thumb, format='JPEG' if image_path.lower().endswith('.jpg') else 'PNG')
            
            # Save to thumbnail field
            with open(temp_thumb, 'rb') as thumb_file:
                self.thumbnail.save(thumb_path, thumb_file, save=False)
            
            # Cleanup
            if os.path.exists(temp_thumb):
                os.remove(temp_thumb)
                
            super().save(update_fields=['thumbnail'])
            
        except Exception as e:
            print(f"Error generating thumbnail: {e}")

def validate_file_size(value):
    """Validate file size - maximum 25MB for documents"""
    filesize = value.size
    if filesize > 25 * 1024 * 1024:  # 25MB limit
        raise ValidationError("The maximum file size that can be uploaded is 25MB")
    return value

def validate_document_extension(value):
    """Validate document file extensions"""
    ext = os.path.splitext(value.name)[1].lower()
    valid_extensions = ['.pdf', '.doc', '.docx', '.xls', '.xlsx', '.txt', '.jpg', '.jpeg', '.png']
    if not ext in valid_extensions:
        raise ValidationError('Unsupported file extension. Supported: PDF, Word, Excel, Images, Text')

class WorkDocument(models.Model):
    DOCUMENT_TYPES = (
        ('sanction', 'Sanction Letter'),
        ('estimate', 'Estimate & Costing'),
        ('drawing', 'Drawing & Design'),
        ('tender', 'Tender Document'),
        ('work_order', 'Work Order'),
        ('voucher', 'Payment Voucher'),
        ('uc', 'Utilization Certificate'),
        ('completion', 'Completion Certificate'),
        ('inspection', 'Inspection Report'),
        ('other', 'Other Document'),
    )
    
    work = models.ForeignKey('works.Work', on_delete=models.CASCADE, related_name='documents')
    document_type = models.CharField(max_length=20, choices=DOCUMENT_TYPES)
    file = models.FileField(
        upload_to='work_documents/%Y/%m/%d/',
        validators=[validate_file_size, validate_document_extension]
    )
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    uploaded_by = models.ForeignKey(User, on_delete=models.PROTECT)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    file_size = models.BigIntegerField(default=0)  # Store file size in bytes
    is_approved = models.BooleanField(default=False)
    approved_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_documents')
    approved_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        app_label = 'media'
        db_table = 'work_documents'
        ordering = ['-uploaded_at']
    
    def __str__(self):
        return f"{self.document_type} - {self.name}"
    
    def save(self, *args, **kwargs):
        # Calculate file size before saving
        if self.file:
            self.file_size = self.file.size
        super().save(*args, **kwargs)
    
    def get_file_extension(self):
        """Get file extension"""
        return os.path.splitext(self.file.name)[1].lower()
    
    def get_file_type_display(self):
        """Get human readable file type"""
        ext = self.get_file_extension()
        file_types = {
            '.pdf': 'PDF Document',
            '.doc': 'Word Document',
            '.docx': 'Word Document',
            '.xls': 'Excel Spreadsheet',
            '.xlsx': 'Excel Spreadsheet',
            '.jpg': 'Image',
            '.jpeg': 'Image',
            '.png': 'Image',
            '.txt': 'Text File',
        }
        return file_types.get(ext, 'Document')
