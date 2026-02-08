import os
import json
from datetime import datetime, timedelta
from django.db.models import Count, Sum, Avg, Q
from decimal import Decimal
from django.http import HttpResponse
from django.template.loader import render_to_string
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.units import inch
import openpyxl
from io import BytesIO
from openpyxl.styles import Font, Alignment, Border, Side
import csv
import io

from works.models import Work, District, Taluka, Village
from payments.models import Payment
from media.models import WorkPhoto

class BaseReportGenerator:
    def __init__(self, filters=None):
        self.filters = filters or {}
        self.works = self.get_filtered_works()
    
    def get_filtered_works(self):
        """Apply filters to get relevant works"""
        queryset = Work.objects.select_related(
            'district', 'taluka', 'village', 'assigned_officer', 'created_by'
        ).prefetch_related('progress_updates', 'photos', 'documents', 'payments')
        
        # Apply filters
        if self.filters.get('district'):
            queryset = queryset.filter(district=self.filters['district'])
        
        if self.filters.get('taluka'):
            queryset = queryset.filter(taluka=self.filters['taluka'])
        
        if self.filters.get('village'):
            queryset = queryset.filter(village=self.filters['village'])
        
        if self.filters.get('department'):
            queryset = queryset.filter(department__icontains=self.filters['department'])
        
        if self.filters.get('scheme'):
            queryset = queryset.filter(scheme__icontains=self.filters['scheme'])
        
        if self.filters.get('status'):
            queryset = queryset.filter(status=self.filters['status'])
        
        if self.filters.get('date_from'):
            queryset = queryset.filter(created_at__date__gte=self.filters['date_from'])
        
        if self.filters.get('date_to'):
            queryset = queryset.filter(created_at__date__lte=self.filters['date_to'])
        
        return queryset
    
    def get_works_as_dicts(self):
        """Convert works to list of dictionaries with ALL possible fields"""
        works_data = []
        for work in self.works:
            try:
                work_dict = {
                    # Basic info
                    'id': work.id,
                    'work_id': work.work_id,
                    'title': work.title,
                    'department': work.department,
                    'scheme': work.scheme,
                    'description': work.description or '',

                    # Location - include both IDs and names
                    'district': work.district.id,
                    'district_id': work.district.id,
                    'district_name': work.district.name,
                    'taluka': work.taluka.id, 
                    'taluka_id': work.taluka.id,
                    'taluka_name': work.taluka.name,
                    'village': work.village.id,
                    'village_id': work.village.id,
                    'village_name': work.village.name,
                    'location': work.location or '',
                    'latitude': float(work.latitude) if work.latitude else None,
                    'longitude': float(work.longitude) if work.longitude else None,

                    # Financial
                    'sanctioned_amount': float(work.sanctioned_amount),
                    'technical_details': work.technical_details or '',

                    # Progress - include BOTH 'current_progress' and 'progress'
                    'current_progress': work.current_progress,
                    'progress': work.current_progress,  # ADD THIS - alias for 'current_progress'
                    'progress_percentage': work.current_progress,  # ADD THIS - another common name
                    'status': work.status,
                    'start_date': work.start_date,
                    'expected_completion_date': work.expected_completion_date,
                    'actual_completion_date': work.actual_completion_date,

                    # People - include both IDs and names
                    'assigned_officer': work.assigned_officer.id,
                    'assigned_officer_id': work.assigned_officer.id,
                    'assigned_officer_name': work.assigned_officer.get_full_name(),
                    'created_by': work.created_by.id,
                    'created_by_id': work.created_by.id,
                    'created_by_name': work.created_by.get_full_name(),

                    # Timestamps
                    'created_at': work.created_at,
                    'updated_at': work.updated_at,

                    # Calculated fields with safe defaults
                    'total_payments': float(getattr(work, 'total_payments', 0)),
                    'payment_utilization': getattr(work, 'payment_utilization_percentage', 0),
                    'payment_utilization_percentage': getattr(work, 'payment_utilization_percentage', 0),
                    'balance_amount': getattr(work, 'balance_amount', 0),
                    'remaining_amount': getattr(work, 'balance_amount', 0),
                }
                works_data.append(work_dict)
            except Exception as e:
                print(f"❌ Error converting work {work.id} to dict: {e}")
                continue
        return works_data
    
    def get_report_data(self):
        """Override in subclasses to provide specific report data"""
        raise NotImplementedError    
class WorkSummaryReportGenerator(BaseReportGenerator):
    def get_report_data(self):
        works_data = []
        
        for work in self.works:
            # Convert Decimal to float for calculations
            sanctioned_amount = float(work.sanctioned_amount)
            total_payments = float(getattr(work, 'total_payments', 0))
            
            work_data = {
                'work_id': work.work_id,
                'title': work.title,
                'department': work.department,
                'scheme': work.scheme,
                'district': work.district.name,
                'taluka': work.taluka.name,
                'village': work.village.name,
                'status': work.get_status_display(),
                'progress': f"{work.current_progress}%",
                'sanctioned_amount': sanctioned_amount,
                'total_payments': total_payments,
                'remaining_amount': sanctioned_amount - total_payments,  # Now both are floats
                'start_date': work.start_date,
                'expected_completion': work.expected_completion_date,
                'assigned_officer': work.assigned_officer.get_full_name(),
            }
            works_data.append(work_data)
        
        # Summary statistics - convert all to float
        total_works = self.works.count()
        total_sanctioned = float(self.works.aggregate(total=Sum('sanctioned_amount'))['total'] or 0)
        total_utilized = sum(float(getattr(work, 'total_payments', 0)) for work in self.works)
        
        status_counts = self.works.values('status').annotate(count=Count('id'))
        
        return {
            'works': self.get_works_as_dicts(),
            'summary': {
                'total_works': total_works,
                'total_sanctioned': total_sanctioned,
                'total_utilized': total_utilized,
                'utilization_percentage': (total_utilized / total_sanctioned * 100) if total_sanctioned > 0 else 0,
                'status_counts': list(status_counts),
            },
            'filters': self.filters
        }
class FinancialUtilizationReportGenerator(BaseReportGenerator):
    def get_report_data(self):
        financial_data = []
        total_sanctioned_all = 0
        total_utilized_all = 0
        
        for work in self.works:
            total_paid = float(getattr(work, 'total_payments', 0))
            sanctioned_amount = float(work.sanctioned_amount)
            
            total_sanctioned_all += sanctioned_amount
            total_utilized_all += total_paid
            
            financial_data.append({
                'work_id': work.work_id,
                'title': work.title,
                'department': work.department,
                'sanctioned_amount': sanctioned_amount,
                'total_paid': total_paid,
                'balance': sanctioned_amount - total_paid,
                'utilization_percentage': (total_paid / sanctioned_amount * 100) if sanctioned_amount > 0 else 0,
                'status': work.get_status_display(),
            })
        
        # Department-wise summary
        dept_summary = []
        departments = self.works.values('department').distinct()
        for dept in departments:
            dept_works = self.works.filter(department=dept['department'])
            dept_sanctioned = float(dept_works.aggregate(total=Sum('sanctioned_amount'))['total'] or 0)
            dept_utilized = sum(float(getattr(work, 'total_payments', 0)) for work in dept_works)
            
            dept_summary.append({
                'department': dept['department'],
                'total_sanctioned': dept_sanctioned,
                'total_utilized': dept_utilized,
                'count': dept_works.count(),
                'utilization_percentage': (dept_utilized / dept_sanctioned * 100) if dept_sanctioned > 0 else 0
            })
        
        return {
            'works': self.get_works_as_dicts(),
            'financial_data': financial_data,
            'department_summary': dept_summary,
            'summary': {
                'total_works': self.works.count(),
                'total_sanctioned': total_sanctioned_all,
                'total_utilized': total_utilized_all,
                'utilization_percentage': (total_utilized_all / total_sanctioned_all * 100) if total_sanctioned_all > 0 else 0,
            },
            'filters': self.filters
        }
class ProgressStatusReportGenerator(BaseReportGenerator):
    def get_report_data(self):
        progress_data = []
        total_sanctioned = 0
        total_utilized = 0  # ADD THIS
        
        for work in self.works:
            total_sanctioned += float(work.sanctioned_amount)
            total_utilized += float(getattr(work, 'total_payments', 0))  # ADD THIS
            
            # Get latest progress update
            latest_progress = work.progress_updates.order_by('-created_at').first()
            
            days_elapsed = (datetime.now().date() - work.start_date).days if work.start_date else 0
            
            progress_data.append({
                'work_id': work.work_id,
                'title': work.title,
                'current_progress': work.current_progress,
                'status': work.get_status_display(),
                'start_date': work.start_date,
                'expected_completion': work.expected_completion_date,
                'actual_completion': work.actual_completion_date,
                'days_elapsed': days_elapsed,
                'latest_update': latest_progress.description if latest_progress else 'No updates yet',
                'last_updated': latest_progress.created_at if latest_progress else work.created_at,
                'assigned_officer': work.assigned_officer.get_full_name(),
                'sanctioned_amount': float(work.sanctioned_amount),
            })
        
        # Progress statistics
        avg_progress = self.works.aggregate(avg=Avg('current_progress'))['avg'] or 0
        completed_works = self.works.filter(status='completed').count()
        delayed_works = self.works.filter(status='delayed').count()
        
        # Progress by status
        progress_by_status = self.works.values('status').annotate(
            count=Count('id'),
            avg_progress=Avg('current_progress')
        )
        
        return {
            'works': self.get_works_as_dicts(),
            'progress_data': progress_data,
            'summary': {
                'total_works': self.works.count(),
                'total_sanctioned': total_sanctioned,
                'total_utilized': total_utilized,  # ADD THIS
                'utilization_percentage': (total_utilized / total_sanctioned * 100) if total_sanctioned > 0 else 0,  # ADD THIS
                'avg_progress': round(avg_progress, 1),
                'completed_works': completed_works,
                'delayed_works': delayed_works,
                'progress_by_status': list(progress_by_status),
            },
            'filters': self.filters
        }
class VillageWiseReportGenerator(BaseReportGenerator):
    def get_report_data(self):
        village_data = []
        total_sanctioned_all = 0  # ADD THIS
        total_utilized_all = 0    # ADD THIS
        
        # Get all villages that have works in our filtered set
        village_ids = self.works.values_list('village_id', flat=True).distinct()
        villages = Village.objects.filter(id__in=village_ids)
        
        for village in villages:
            village_works = self.works.filter(village=village)
            
            # Calculate statistics for this village
            work_count = village_works.count()
            total_sanctioned = float(village_works.aggregate(total=Sum('sanctioned_amount'))['total'] or 0)
            total_payments = sum(float(getattr(work, 'total_payments', 0)) for work in village_works)
            avg_progress = village_works.aggregate(avg=Avg('current_progress'))['avg'] or 0
            
            total_sanctioned_all += total_sanctioned  # ADD THIS
            total_utilized_all += total_payments      # ADD THIS
            
            village_data.append({
                'village_name': village.name,
                'taluka_name': village.taluka.name,
                'district_name': village.taluka.district.name,
                'population': village.population or 'N/A',
                'work_count': work_count,
                'total_sanctioned': total_sanctioned,
                'total_utilized': total_payments,
                'avg_progress': round(avg_progress, 1),
                'utilization_percentage': (total_payments / total_sanctioned * 100) if total_sanctioned > 0 else 0,
            })
        
        # Summary statistics
        total_villages = len(village_data)
        total_population = sum(v['population'] for v in village_data if isinstance(v['population'], int))
        total_works_all = self.works.count()
        
        return {
            'works': self.get_works_as_dicts(),
            'village_data': village_data,
            'summary': {
                'total_villages': total_villages,
                'total_population': total_population,
                'total_works': total_works_all,
                'total_sanctioned': total_sanctioned_all,
                'total_utilized': total_utilized_all,
                'utilization_percentage': (total_utilized_all / total_sanctioned_all * 100) if total_sanctioned_all > 0 else 0,  # ADD THIS
                'overall_utilization': (total_utilized_all / total_sanctioned_all * 100) if total_sanctioned_all > 0 else 0,
            },
            'filters': self.filters
        }
class TalukaPerformanceReportGenerator(BaseReportGenerator):
    def get_report_data(self):
        taluka_data = []
        total_sanctioned_all = 0  # ADD THIS
        total_utilized_all = 0    # ADD THIS
        
        # Get all talukas that have works in our filtered set
        taluka_ids = self.works.values_list('taluka_id', flat=True).distinct()
        talukas = Taluka.objects.filter(id__in=taluka_ids)
        
        for taluka in talukas:
            taluka_works = self.works.filter(taluka=taluka)
            
            # Calculate performance metrics
            work_count = taluka_works.count()
            completed_works = taluka_works.filter(status='completed').count()
            total_sanctioned = float(taluka_works.aggregate(total=Sum('sanctioned_amount'))['total'] or 0)
            total_payments = sum(float(getattr(work, 'total_payments', 0)) for work in taluka_works)
            avg_progress = taluka_works.aggregate(avg=Avg('current_progress'))['avg'] or 0
            completion_rate = (completed_works / work_count * 100) if work_count > 0 else 0
            
            total_sanctioned_all += total_sanctioned  # ADD THIS
            total_utilized_all += total_payments      # ADD THIS
            
            taluka_data.append({
                'taluka_name': taluka.name,
                'district_name': taluka.district.name,
                'work_count': work_count,
                'completed_works': completed_works,
                'completion_rate': round(completion_rate, 1),
                'total_sanctioned': total_sanctioned,
                'total_utilized': total_payments,
                'avg_progress': round(avg_progress, 1),
                'utilization_percentage': (total_payments / total_sanctioned * 100) if total_sanctioned > 0 else 0,  # ADD THIS
                'efficiency_score': self.calculate_efficiency_score(taluka_works),
            })
        
        # Sort by efficiency score (descending)
        taluka_data.sort(key=lambda x: x['efficiency_score'], reverse=True)
        
        return {
            'works': self.get_works_as_dicts(),
            'taluka_data': taluka_data,
            'summary': {
                'total_talukas': len(taluka_data),
                'total_works': self.works.count(),
                'total_sanctioned': total_sanctioned_all,  # ADD THIS
                'total_utilized': total_utilized_all,      # ADD THIS
                'utilization_percentage': (total_utilized_all / total_sanctioned_all * 100) if total_sanctioned_all > 0 else 0,  # ADD THIS
                'avg_completion_rate': round(sum(t['completion_rate'] for t in taluka_data) / len(taluka_data), 1) if taluka_data else 0,
                'top_performer': taluka_data[0]['taluka_name'] if taluka_data else 'N/A',
            },
            'filters': self.filters
        }
    
    def calculate_efficiency_score(self, taluka_works):
        """Calculate efficiency score based on multiple factors"""
        if not taluka_works:
            return 0
        
        # Factors: completion rate, progress, utilization
        completion_rate = taluka_works.filter(status='completed').count() / taluka_works.count()
        avg_progress = taluka_works.aggregate(avg=Avg('current_progress'))['avg'] or 0
        
        # Calculate utilization efficiency
        total_sanctioned = float(taluka_works.aggregate(total=Sum('sanctioned_amount'))['total'] or 0)
        total_utilized = sum(float(getattr(work, 'total_payments', 0)) for work in taluka_works)
        utilization_rate = (total_utilized / total_sanctioned) if total_sanctioned > 0 else 0
        
        # Weighted score (0-100)
        efficiency_score = (
            (completion_rate * 40) + 
            (avg_progress / 100 * 30) + 
            (utilization_rate * 30)
        ) * 100
        
        return round(efficiency_score, 1)
class PhotoLogReportGenerator(BaseReportGenerator):
    def get_report_data(self):
        photo_data = []
        total_sanctioned_all = 0  # ADD THIS
        
        # Get all photos for the filtered works
        work_ids = self.works.values_list('id', flat=True)
        photos = WorkPhoto.objects.filter(work_id__in=work_ids).select_related('work', 'taken_by')
        
        # Calculate total sanctioned amount for all works
        for work in self.works:
            total_sanctioned_all += float(work.sanctioned_amount)
        
        for photo in photos:
            photo_data.append({
                'work_id': photo.work.work_id,
                'work_title': photo.work.title,
                'photo_id': photo.id,
                'caption': photo.caption or 'No caption',
                'timestamp': photo.timestamp,
                'latitude': float(photo.latitude) if photo.latitude else None,
                'longitude': float(photo.longitude) if photo.longitude else None,
                'taken_by': photo.taken_by.get_full_name(),
                'image_url': photo.image.url if photo.image else None,
                'accuracy': float(photo.accuracy) if photo.accuracy else None,
            })
        
        # Photo statistics
        total_photos = len(photo_data)
        works_with_photos = len(set(photo['work_id'] for photo in photo_data))
        geo_tagged_photos = len([p for p in photo_data if p['latitude'] and p['longitude']])
        total_works = self.works.count()
        
        # Photos by month
        photos_by_month = {}
        for photo in photo_data:
            month_key = photo['timestamp'].strftime('%Y-%m')
            photos_by_month[month_key] = photos_by_month.get(month_key, 0) + 1
        
        return {
            'works': self.get_works_as_dicts(),
            'photo_data': photo_data,
            'summary': {
                'total_works': total_works,
                'total_sanctioned': total_sanctioned_all,  # ADD THIS
                'total_utilized': 0,  # ADD THIS - photos don't have payments
                'utilization_percentage': 0,  # ADD THIS
                'total_photos': total_photos,
                'works_with_photos': works_with_photos,
                'geo_tagged_photos': geo_tagged_photos,
                'photo_coverage': (works_with_photos / total_works * 100) if total_works > 0 else 0,
                'photos_by_month': photos_by_month,
            },
            'filters': self.filters
        }
class YearlyComparisonReportGenerator(BaseReportGenerator):
    def get_report_data(self):
        # Get current year and previous year
        current_year = datetime.now().year
        previous_year = current_year - 1
        
        # Works created in current year
        current_year_works = self.works.filter(created_at__year=current_year)
        previous_year_works = self.works.filter(created_at__year=previous_year)
        
        # Current year statistics
        current_year_stats = {
            'total_works': current_year_works.count(),
            'total_sanctioned': float(current_year_works.aggregate(total=Sum('sanctioned_amount'))['total'] or 0),
            'completed_works': current_year_works.filter(status='completed').count(),
            'avg_progress': current_year_works.aggregate(avg=Avg('current_progress'))['avg'] or 0,
            'total_utilized': sum(float(getattr(work, 'total_payments', 0)) for work in current_year_works),
        }
        
        # Previous year statistics
        previous_year_stats = {
            'total_works': previous_year_works.count(),
            'total_sanctioned': float(previous_year_works.aggregate(total=Sum('sanctioned_amount'))['total'] or 0),
            'completed_works': previous_year_works.filter(status='completed').count(),
            'avg_progress': previous_year_works.aggregate(avg=Avg('current_progress'))['avg'] or 0,
            'total_utilized': sum(float(getattr(work, 'total_payments', 0)) for work in previous_year_works),
        }
        
        # Calculate growth percentages
        growth_stats = {}
        for key in current_year_stats:
            current_val = current_year_stats[key] or 0
            previous_val = previous_year_stats[key] or 0
            
            if previous_val > 0:
                growth_percentage = ((current_val - previous_val) / previous_val) * 100
            else:
                growth_percentage = 100 if current_val > 0 else 0
            
            growth_stats[f'{key}_growth'] = round(growth_percentage, 1)
        
        # Monthly trends
        monthly_trends = self.get_monthly_trends(current_year, previous_year)
        
        # Calculate overall totals for summary
        total_works_all = self.works.count()
        total_sanctioned_all = float(self.works.aggregate(total=Sum('sanctioned_amount'))['total'] or 0)
        total_utilized_all = sum(float(getattr(work, 'total_payments', 0)) for work in self.works)
        
        return {
            'works': self.get_works_as_dicts(),
            'current_year': current_year_stats,
            'previous_year': previous_year_stats,
            'growth_stats': growth_stats,
            'monthly_trends': monthly_trends,
            'summary': {
                'total_works': total_works_all,  # ADD THIS
                'total_sanctioned': total_sanctioned_all,  # ADD THIS
                'total_utilized': total_utilized_all,  # ADD THIS
                'utilization_percentage': (total_utilized_all / total_sanctioned_all * 100) if total_sanctioned_all > 0 else 0,  # ADD THIS
                'current_year_total': current_year_stats['total_works'],
                'previous_year_total': previous_year_stats['total_works'],
                'overall_growth': growth_stats.get('total_works_growth', 0),
            },
            'years': {
                'current': current_year,
                'previous': previous_year
            },
            'filters': self.filters
        }
    
    def get_monthly_trends(self, current_year, previous_year):
        """Get monthly trends for both years"""
        trends = {}
        
        for year in [current_year, previous_year]:
            monthly_data = {}
            for month in range(1, 13):
                month_works = self.works.filter(created_at__year=year, created_at__month=month)
                monthly_data[month] = {
                    'works_count': month_works.count(),
                    'sanctioned_amount': float(month_works.aggregate(total=Sum('sanctioned_amount'))['total'] or 0)
                }
            trends[year] = monthly_data
        
        return trends
# Format Generators (PDF, Excel, CSV)
class PDFReportGenerator:
    def generate_work_summary(self, data, response):
        doc = SimpleDocTemplate(response, pagesize=A4)
        elements = []
        
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=16,
            spaceAfter=30,
            alignment=1,
        )
        
        # Title
        elements.append(Paragraph("TASP Monitoring System - Work Summary Report", title_style))
        elements.append(Spacer(1, 20))
        
        # Summary Table
        summary_data = [
            ['Total Works', str(data['summary']['total_works'])],
            ['Total Sanctioned Amount', f"₹{data['summary']['total_sanctioned']:,.2f}"],
            ['Total Utilized Amount', f"₹{data['summary']['total_utilized']:,.2f}"],
            ['Utilization Percentage', f"{data['summary']['utilization_percentage']:.1f}%"],
        ]
        
        summary_table = Table(summary_data, colWidths=[3*inch, 2*inch])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        elements.append(summary_table)
        elements.append(Spacer(1, 20))
        
        # Works Table
        works_data = [['Work ID', 'Title', 'Department', 'Status', 'Progress', 'Sanctioned Amount']]
        
        for work in data['works']:
            works_data.append([
                work['work_id'],
                work['title'][:30] + '...' if len(work['title']) > 30 else work['title'],
                work['department'],
                work['status'],
                work['progress'],
                f"₹{work['sanctioned_amount']:,.2f}"
            ])
        
        works_table = Table(works_data, colWidths=[1*inch, 2*inch, 1.5*inch, 1*inch, 0.8*inch, 1.2*inch])
        works_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        elements.append(works_table)
        
        doc.build(elements)
        return response

    def generate_financial_utilization(self, data, response):
        doc = SimpleDocTemplate(response, pagesize=A4)
        elements = []
        
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=16,
            spaceAfter=30,
            alignment=1,
        )
        
        # Title
        elements.append(Paragraph("TASP Monitoring System - Financial Utilization Report", title_style))
        elements.append(Spacer(1, 20))
        
        # Financial Summary
        summary_data = [
            ['Total Works', str(data['summary']['total_works'])],
            ['Total Sanctioned Amount', f"₹{data['summary']['total_sanctioned']:,.2f}"],
            ['Total Utilized Amount', f"₹{data['summary']['total_utilized']:,.2f}"],
            ['Utilization Percentage', f"{data['summary']['utilization_percentage']:.1f}%"],
            ['Remaining Balance', f"₹{data['summary']['total_sanctioned'] - data['summary']['total_utilized']:,.2f}"],
        ]
        
        summary_table = Table(summary_data, colWidths=[3*inch, 2*inch])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        elements.append(summary_table)
        elements.append(Spacer(1, 20))
        
        # Financial Details Table
        financial_data = [['Work ID', 'Title', 'Sanctioned', 'Utilized', 'Balance', 'Utilization %']]
        
        for work in data['financial_data']:
            financial_data.append([
                work['work_id'],
                work['title'][:25] + '...' if len(work['title']) > 25 else work['title'],
                f"₹{work['sanctioned_amount']:,.2f}",
                f"₹{work['total_paid']:,.2f}",
                f"₹{work['balance']:,.2f}",
                f"{work['utilization_percentage']:.1f}%"
            ])
        
        financial_table = Table(financial_data, colWidths=[1*inch, 2*inch, 1*inch, 1*inch, 1*inch, 1*inch])
        financial_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 7),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        elements.append(financial_table)
        
        # Department Summary
        if data.get('department_summary'):
            elements.append(Spacer(1, 20))
            elements.append(Paragraph("Department-wise Summary", styles['Heading2']))
            
            dept_data = [['Department', 'Works', 'Sanctioned', 'Utilized', 'Utilization %']]
            for dept in data['department_summary']:
                dept_data.append([
                    dept['department'],
                    str(dept['count']),
                    f"₹{dept['total_sanctioned']:,.2f}",
                    f"₹{dept['total_utilized']:,.2f}",
                    f"{dept['utilization_percentage']:.1f}%"
                ])
            
            dept_table = Table(dept_data, colWidths=[2*inch, 0.8*inch, 1.2*inch, 1.2*inch, 1*inch])
            dept_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.lightblue),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.black),
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 8),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))
            elements.append(dept_table)
        
        doc.build(elements)
        return response

    def generate_progress_status(self, data, response):
        doc = SimpleDocTemplate(response, pagesize=A4)
        elements = []
        
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=16,
            spaceAfter=30,
            alignment=1,
        )
        
        # Title
        elements.append(Paragraph("TASP Monitoring System - Progress Status Report", title_style))
        elements.append(Spacer(1, 20))
        
        # Progress Summary
        summary_data = [
            ['Total Works', str(data['summary']['total_works'])],
            ['Average Progress', f"{data['summary']['avg_progress']:.1f}%"],
            ['Completed Works', str(data['summary']['completed_works'])],
            ['Delayed Works', str(data['summary']['delayed_works'])],
            ['In Progress Works', str(data['summary']['total_works'] - data['summary']['completed_works'] - data['summary']['delayed_works'])],
        ]
        
        summary_table = Table(summary_data, colWidths=[2.5*inch, 2*inch])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        elements.append(summary_table)
        elements.append(Spacer(1, 20))
        
        # Progress Details Table
        progress_data = [['Work ID', 'Title', 'Progress %', 'Status', 'Days Elapsed', 'Last Update']]
        
        for work in data['progress_data']:
            progress_data.append([
                work['work_id'],
                work['title'][:25] + '...' if len(work['title']) > 25 else work['title'],
                f"{work['current_progress']}%",
                work['status'],
                str(work['days_elapsed']),
                work['last_updated'].strftime('%d-%m-%Y') if work['last_updated'] else 'N/A'
            ])
        
        progress_table = Table(progress_data, colWidths=[1*inch, 2*inch, 0.8*inch, 1*inch, 1*inch, 1.2*inch])
        progress_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 7),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        elements.append(progress_table)
        
        # Status Distribution
        if data['summary'].get('progress_by_status'):
            elements.append(Spacer(1, 20))
            elements.append(Paragraph("Progress by Status", styles['Heading2']))
            
            status_data = [['Status', 'Count', 'Average Progress']]
            for status in data['summary']['progress_by_status']:
                status_data.append([
                    status['status'].replace('_', ' ').title(),
                    str(status['count']),
                    f"{status['avg_progress']:.1f}%"
                ])
            
            status_table = Table(status_data, colWidths=[2*inch, 1*inch, 1.5*inch])
            status_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.lightblue),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.black),
                ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 9),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))
            elements.append(status_table)
        
        doc.build(elements)
        return response

    def generate_village_wise(self, data, response):
        doc = SimpleDocTemplate(response, pagesize=A4)
        elements = []
        
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=16,
            spaceAfter=30,
            alignment=1,
        )
        
        # Title
        elements.append(Paragraph("TASP Monitoring System - Village-wise Work Report", title_style))
        elements.append(Spacer(1, 20))
        
        # Village Summary
        summary_data = [
            ['Total Villages', str(data['summary']['total_villages'])],
            ['Total Works', str(data['summary']['total_works'])],
            ['Total Population', f"{data['summary']['total_population']:,}" if data['summary']['total_population'] else 'N/A'],
            ['Total Sanctioned', f"₹{data['summary']['total_sanctioned']:,.2f}"],
            ['Overall Utilization', f"{data['summary']['utilization_percentage']:.1f}%"],
        ]
        
        summary_table = Table(summary_data, colWidths=[2.5*inch, 2*inch])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        elements.append(summary_table)
        elements.append(Spacer(1, 20))
        
        # Village Data Table
        village_data = [['Village', 'Taluka', 'Works', 'Population', 'Sanctioned', 'Utilized', 'Avg Progress', 'Utilization %']]
        
        for village in data['village_data']:
            village_data.append([
                village['village_name'],
                village['taluka_name'],
                str(village['work_count']),
                str(village['population']) if village['population'] else 'N/A',
                f"₹{village['total_sanctioned']:,.2f}",
                f"₹{village['total_utilized']:,.2f}",
                f"{village['avg_progress']:.1f}%",
                f"{village['utilization_percentage']:.1f}%"
            ])
        
        village_table = Table(village_data, colWidths=[1.2*inch, 1.2*inch, 0.6*inch, 0.8*inch, 1*inch, 1*inch, 0.8*inch, 0.8*inch])
        village_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        elements.append(village_table)
        
        doc.build(elements)
        return response

    def generate_taluka_performance(self, data, response):
        doc = SimpleDocTemplate(response, pagesize=A4)
        elements = []
        
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=16,
            spaceAfter=30,
            alignment=1,
        )
        
        # Title
        elements.append(Paragraph("TASP Monitoring System - Taluka Performance Report", title_style))
        elements.append(Spacer(1, 20))
        
        # Performance Summary
        summary_data = [
            ['Total Talukas', str(data['summary']['total_talukas'])],
            ['Total Works', str(data['summary']['total_works'])],
            ['Average Completion Rate', f"{data['summary']['avg_completion_rate']:.1f}%"],
            ['Top Performer', data['summary']['top_performer']],
        ]
        
        summary_table = Table(summary_data, colWidths=[2.5*inch, 2*inch])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        elements.append(summary_table)
        elements.append(Spacer(1, 20))
        
        # Taluka Performance Table
        taluka_data = [['Taluka', 'District', 'Works', 'Completed', 'Completion %', 'Avg Progress', 'Efficiency Score']]
        
        for taluka in data['taluka_data']:
            taluka_data.append([
                taluka['taluka_name'],
                taluka['district_name'],
                str(taluka['work_count']),
                str(taluka['completed_works']),
                f"{taluka['completion_rate']:.1f}%",
                f"{taluka['avg_progress']:.1f}%",
                f"{taluka['efficiency_score']:.1f}"
            ])
        
        taluka_table = Table(taluka_data, colWidths=[1.2*inch, 1.2*inch, 0.6*inch, 0.8*inch, 1*inch, 1*inch, 1*inch])
        taluka_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 7),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        elements.append(taluka_table)
        
        doc.build(elements)
        return response

    def generate_photo_log(self, data, response):
        doc = SimpleDocTemplate(response, pagesize=A4)
        elements = []
        
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=16,
            spaceAfter=30,
            alignment=1,
        )
        
        # Title
        elements.append(Paragraph("TASP Monitoring System - Photo Log Report", title_style))
        elements.append(Spacer(1, 20))
        
        # Photo Summary
        summary_data = [
            ['Total Photos', str(data['summary']['total_photos'])],
            ['Total Works', str(data['summary']['total_works'])],
            ['Works with Photos', str(data['summary']['works_with_photos'])],
            ['Geo-tagged Photos', str(data['summary']['geo_tagged_photos'])],
            ['Photo Coverage', f"{data['summary']['photo_coverage']:.1f}%"],
        ]
        
        summary_table = Table(summary_data, colWidths=[2.5*inch, 2*inch])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        elements.append(summary_table)
        elements.append(Spacer(1, 20))
        
        # Photo Log Table
        photo_data = [['Work ID', 'Work Title', 'Caption', 'Date', 'Location', 'Taken By']]
        
        for photo in data['photo_data'][:50]:  # Limit to first 50 photos
            location = f"{photo['latitude']:.4f}, {photo['longitude']:.4f}" if photo['latitude'] and photo['longitude'] else 'No GPS'
            photo_data.append([
                photo['work_id'],
                photo['work_title'][:20] + '...' if len(photo['work_title']) > 20 else photo['work_title'],
                photo['caption'][:30] + '...' if len(photo['caption']) > 30 else photo['caption'],
                photo['timestamp'].strftime('%d-%m-%Y'),
                location,
                photo['taken_by'][:15] + '...' if len(photo['taken_by']) > 15 else photo['taken_by']
            ])
        
        photo_table = Table(photo_data, colWidths=[1*inch, 1.5*inch, 1.5*inch, 0.8*inch, 1.2*inch, 1*inch])
        photo_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        elements.append(photo_table)
        
        if len(data['photo_data']) > 50:
            elements.append(Spacer(1, 10))
            elements.append(Paragraph(f"... and {len(data['photo_data']) - 50} more photos", styles['Normal']))
        
        doc.build(elements)
        return response

    def generate_yearly_comparison(self, data, response):
        doc = SimpleDocTemplate(response, pagesize=A4)
        elements = []
        
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=16,
            spaceAfter=30,
            alignment=1,
        )
        
        # Title
        current_year = data['years']['current']
        previous_year = data['years']['previous']
        elements.append(Paragraph(f"TASP Monitoring System - Yearly Comparison Report ({previous_year} vs {current_year})", title_style))
        elements.append(Spacer(1, 20))
        
        # Yearly Comparison Table
        comparison_data = [
            ['Metric', f'{previous_year}', f'{current_year}', 'Growth %'],
            ['Total Works', 
             str(data['previous_year']['total_works']), 
             str(data['current_year']['total_works']),
             f"{data['growth_stats']['total_works_growth']:+.1f}%"],
            ['Sanctioned Amount', 
             f"₹{data['previous_year']['total_sanctioned']:,.2f}", 
             f"₹{data['current_year']['total_sanctioned']:,.2f}",
             f"{data['growth_stats']['total_sanctioned_growth']:+.1f}%"],
            ['Completed Works', 
             str(data['previous_year']['completed_works']), 
             str(data['current_year']['completed_works']),
             f"{data['growth_stats']['completed_works_growth']:+.1f}%"],
            ['Average Progress', 
             f"{data['previous_year']['avg_progress']:.1f}%", 
             f"{data['current_year']['avg_progress']:.1f}%",
             f"{data['growth_stats']['avg_progress_growth']:+.1f}%"],
        ]
        
        comparison_table = Table(comparison_data, colWidths=[2*inch, 1.5*inch, 1.5*inch, 1*inch])
        comparison_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('TEXTCOLOR', (-1, 1), (-1, -1), 
             colors.green if data['growth_stats']['total_works_growth'] > 0 else colors.red),
        ]))
        elements.append(comparison_table)
        
        doc.build(elements)
        return response
class ExcelReportGenerator:
    def generate_work_summary(self, data, output):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Work Summary"
        
        # Title
        ws.merge_cells('A1:J1')
        ws['A1'] = "TASP Monitoring System - Work Summary Report"
        ws['A1'].font = Font(size=16, bold=True)
        ws['A1'].alignment = Alignment(horizontal='center')
        
        # Summary section
        ws['A3'] = "Summary"
        ws['A3'].font = Font(bold=True, size=12)
        
        summary_data = [
            ['Total Works', data['summary']['total_works']],
            ['Total Sanctioned Amount', data['summary']['total_sanctioned']],
            ['Total Utilized Amount', data['summary']['total_utilized']],
            ['Utilization Percentage', f"{data['summary']['utilization_percentage']:.1f}%"],
        ]
        
        for i, (label, value) in enumerate(summary_data, start=4):
            ws[f'A{i}'] = label
            ws[f'B{i}'] = value
            ws[f'A{i}'].font = Font(bold=True)
        
        # Empty row before table
        ws['A8'] = "Works List"
        ws['A8'].font = Font(bold=True, size=12)
        
        # Works Table Header - Row 9
        headers = ['Work ID', 'Title', 'Department', 'Scheme', 'District', 'Taluka', 'Village', 'Status', 'Progress', 'Sanctioned Amount']
        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=9, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = openpyxl.styles.PatternFill(start_color="DDDDDD", end_color="DDDDDD", fill_type="solid")
            cell.border = Border(
                left=Side(style='thin'),
                right=Side(style='thin'),
                top=Side(style='thin'),
                bottom=Side(style='thin')
            )
        
        # Works Data - Start from Row 10
        for row, work in enumerate(data['works'], start=10):
            ws.cell(row=row, column=1, value=work['work_id'])
            ws.cell(row=row, column=2, value=work['title'])
            ws.cell(row=row, column=3, value=work['department'])
            ws.cell(row=row, column=4, value=work['scheme'])
            ws.cell(row=row, column=5, value=work['district_name'])
            ws.cell(row=row, column=6, value=work['taluka_name'])
            ws.cell(row=row, column=7, value=work['village_name'])
            ws.cell(row=row, column=8, value=work['status'])
            ws.cell(row=row, column=9, value=work['progress'])
            ws.cell(row=row, column=10, value=work['sanctioned_amount'])
            
            # Add borders to data cells
            for col in range(1, 11):
                ws.cell(row=row, column=col).border = Border(
                    left=Side(style='thin'),
                    right=Side(style='thin'),
                    top=Side(style='thin'),
                    bottom=Side(style='thin')
                )
        
        # Auto-adjust column widths
        for col in range(1, 11):
            max_length = 0
            column_letter = openpyxl.utils.get_column_letter(col)
            
            for row in range(9, 10 + len(data['works'])):
                cell_value = ws.cell(row=row, column=col).value
                if cell_value and not isinstance(cell_value, openpyxl.cell.cell.MergedCell):
                    try:
                        cell_length = len(str(cell_value))
                        if cell_length > max_length:
                            max_length = cell_length
                    except:
                        pass
            
            adjusted_width = min(max_length + 2, 50)
            ws.column_dimensions[column_letter].width = adjusted_width
        
        # Format numbers as currency
        for row in range(10, 10 + len(data['works'])):
            amount_cell = ws.cell(row=row, column=10)
            if amount_cell.value:
                amount_cell.number_format = '#,##0.00'
        
        wb.save(output)
        return output

    def generate_financial_utilization(self, data, output):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Financial Utilization"
        
        # Title
        ws.merge_cells('A1:F1')
        ws['A1'] = "TASP Monitoring System - Financial Utilization Report"
        ws['A1'].font = Font(size=16, bold=True)
        ws['A1'].alignment = Alignment(horizontal='center')
        
        # Summary
        ws['A3'] = "Summary"
        ws['A3'].font = Font(bold=True, size=12)
        
        summary_data = [
            ['Total Works', data['summary']['total_works']],
            ['Total Sanctioned', data['summary']['total_sanctioned']],
            ['Total Utilized', data['summary']['total_utilized']],
            ['Utilization %', f"{data['summary']['utilization_percentage']:.1f}%"],
            ['Remaining Balance', data['summary']['total_sanctioned'] - data['summary']['total_utilized']],
        ]
        
        for i, (label, value) in enumerate(summary_data, start=4):
            ws[f'A{i}'] = label
            ws[f'B{i}'] = value
            ws[f'A{i}'].font = Font(bold=True)
        
        # Financial Data Header
        ws['A8'] = "Financial Details"
        ws['A8'].font = Font(bold=True, size=12)
        
        headers = ['Work ID', 'Title', 'Sanctioned Amount', 'Utilized Amount', 'Balance', 'Utilization %']
        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=9, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = openpyxl.styles.PatternFill(start_color="DDDDDD", end_color="DDDDDD", fill_type="solid")
            cell.border = Border(
                left=Side(style='thin'),
                right=Side(style='thin'),
                top=Side(style='thin'),
                bottom=Side(style='thin')
            )
        
        # Financial Data
        for row, work in enumerate(data['financial_data'], start=10):
            ws.cell(row=row, column=1, value=work['work_id'])
            ws.cell(row=row, column=2, value=work['title'])
            ws.cell(row=row, column=3, value=work['sanctioned_amount'])
            ws.cell(row=row, column=4, value=work['total_paid'])
            ws.cell(row=row, column=5, value=work['balance'])
            ws.cell(row=row, column=6, value=work['utilization_percentage'])
            
            # Add borders to data cells
            for col in range(1, 7):
                ws.cell(row=row, column=col).border = Border(
                    left=Side(style='thin'),
                    right=Side(style='thin'),
                    top=Side(style='thin'),
                    bottom=Side(style='thin')
                )
        
        # Auto-adjust column widths
        for col in range(1, 7):
            max_length = 0
            column_letter = openpyxl.utils.get_column_letter(col)
            
            for row in range(9, 10 + len(data['financial_data'])):
                cell_value = ws.cell(row=row, column=col).value
                if cell_value and not isinstance(cell_value, openpyxl.cell.cell.MergedCell):
                    try:
                        cell_length = len(str(cell_value))
                        if cell_length > max_length:
                            max_length = cell_length
                    except:
                        pass
            
            adjusted_width = min(max_length + 2, 50)
            ws.column_dimensions[column_letter].width = adjusted_width
        
        # Format currency columns
        for row in range(10, 10 + len(data['financial_data'])):
            for col in [3, 4, 5]:  # Amount columns
                cell = ws.cell(row=row, column=col)
                if cell.value:
                    cell.number_format = '#,##0.00'
        
        # Department Summary Sheet
        if 'department_summary' in data and data['department_summary']:
            ws2 = wb.create_sheet("Department Summary")
            
            ws2.merge_cells('A1:E1')
            ws2['A1'] = "Department-wise Summary"
            ws2['A1'].font = Font(size=16, bold=True)
            ws2['A1'].alignment = Alignment(horizontal='center')
            
            dept_headers = ['Department', 'Work Count', 'Total Sanctioned', 'Total Utilized', 'Utilization %']
            for col, header in enumerate(dept_headers, start=1):
                cell = ws2.cell(row=3, column=col, value=header)
                cell.font = Font(bold=True)
                cell.fill = openpyxl.styles.PatternFill(start_color="DDDDDD", end_color="DDDDDD", fill_type="solid")
                cell.border = Border(
                    left=Side(style='thin'),
                    right=Side(style='thin'),
                    top=Side(style='thin'),
                    bottom=Side(style='thin')
                )
            
            for row, dept in enumerate(data['department_summary'], start=4):
                ws2.cell(row=row, column=1, value=dept['department'])
                ws2.cell(row=row, column=2, value=dept['count'])
                ws2.cell(row=row, column=3, value=dept['total_sanctioned'])
                ws2.cell(row=row, column=4, value=dept['total_utilized'])
                ws2.cell(row=row, column=5, value=dept.get('utilization_percentage', 0))
                
                # Add borders
                for col in range(1, 6):
                    ws2.cell(row=row, column=col).border = Border(
                        left=Side(style='thin'),
                        right=Side(style='thin'),
                        top=Side(style='thin'),
                        bottom=Side(style='thin')
                    )
            
            # Auto-adjust department sheet columns
            for col in range(1, 6):
                max_length = 0
                column_letter = openpyxl.utils.get_column_letter(col)
                
                for row in range(3, 4 + len(data['department_summary'])):
                    cell_value = ws2.cell(row=row, column=col).value
                    if cell_value and not isinstance(cell_value, openpyxl.cell.cell.MergedCell):
                        try:
                            cell_length = len(str(cell_value))
                            if cell_length > max_length:
                                max_length = cell_length
                        except:
                            pass
                
                adjusted_width = min(max_length + 2, 50)
                ws2.column_dimensions[column_letter].width = adjusted_width
            
            # Format currency columns
            for row in range(4, 4 + len(data['department_summary'])):
                for col in [3, 4]:  # Amount columns
                    cell = ws2.cell(row=row, column=col)
                    if cell.value:
                        cell.number_format = '#,##0.00'
        
        wb.save(output)
        return output

    def generate_progress_status(self, data, output):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Progress Status"
        
        # Title
        ws.merge_cells('A1:H1')
        ws['A1'] = "TASP Monitoring System - Progress Status Report"
        ws['A1'].font = Font(size=16, bold=True)
        ws['A1'].alignment = Alignment(horizontal='center')
        
        # Summary
        ws['A3'] = "Summary"
        ws['A3'].font = Font(bold=True, size=12)
        
        summary_data = [
            ['Total Works', data['summary']['total_works']],
            ['Average Progress', f"{data['summary']['avg_progress']:.1f}%"],
            ['Completed Works', data['summary']['completed_works']],
            ['Delayed Works', data['summary']['delayed_works']],
            ['In Progress Works', data['summary']['total_works'] - data['summary']['completed_works'] - data['summary']['delayed_works']],
        ]
        
        for i, (label, value) in enumerate(summary_data, start=4):
            ws[f'A{i}'] = label
            ws[f'B{i}'] = value
            ws[f'A{i}'].font = Font(bold=True)
        
        # Progress Data Header
        ws['A8'] = "Progress Details"
        ws['A8'].font = Font(bold=True, size=12)
        
        headers = ['Work ID', 'Title', 'Progress %', 'Status', 'Start Date', 'Expected Completion', 'Days Elapsed', 'Assigned Officer']
        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=9, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = openpyxl.styles.PatternFill(start_color="DDDDDD", end_color="DDDDDD", fill_type="solid")
            cell.border = Border(
                left=Side(style='thin'),
                right=Side(style='thin'),
                top=Side(style='thin'),
                bottom=Side(style='thin')
            )
        
        # Progress Data
        for row, work in enumerate(data['progress_data'], start=10):
            ws.cell(row=row, column=1, value=work['work_id'])
            ws.cell(row=row, column=2, value=work['title'])
            ws.cell(row=row, column=3, value=work['current_progress'])
            ws.cell(row=row, column=4, value=work['status'])
            ws.cell(row=row, column=5, value=work['start_date'])
            ws.cell(row=row, column=6, value=work['expected_completion'])
            ws.cell(row=row, column=7, value=work['days_elapsed'])
            ws.cell(row=row, column=8, value=work['assigned_officer'])
            
            # Add borders
            for col in range(1, 9):
                ws.cell(row=row, column=col).border = Border(
                    left=Side(style='thin'),
                    right=Side(style='thin'),
                    top=Side(style='thin'),
                    bottom=Side(style='thin')
                )
        
        # Auto-adjust column widths
        for col in range(1, 9):
            max_length = 0
            column_letter = openpyxl.utils.get_column_letter(col)
            
            for row in range(9, 10 + len(data['progress_data'])):
                cell_value = ws.cell(row=row, column=col).value
                if cell_value and not isinstance(cell_value, openpyxl.cell.cell.MergedCell):
                    try:
                        cell_length = len(str(cell_value))
                        if cell_length > max_length:
                            max_length = cell_length
                    except:
                        pass
            
            adjusted_width = min(max_length + 2, 50)
            ws.column_dimensions[column_letter].width = adjusted_width
        
        # Status Distribution Sheet
        if data['summary'].get('progress_by_status'):
            ws2 = wb.create_sheet("Status Distribution")
            
            ws2.merge_cells('A1:C1')
            ws2['A1'] = "Progress by Status"
            ws2['A1'].font = Font(size=16, bold=True)
            ws2['A1'].alignment = Alignment(horizontal='center')
            
            status_headers = ['Status', 'Count', 'Average Progress %']
            for col, header in enumerate(status_headers, start=1):
                cell = ws2.cell(row=3, column=col, value=header)
                cell.font = Font(bold=True)
                cell.fill = openpyxl.styles.PatternFill(start_color="DDDDDD", end_color="DDDDDD", fill_type="solid")
                cell.border = Border(
                    left=Side(style='thin'),
                    right=Side(style='thin'),
                    top=Side(style='thin'),
                    bottom=Side(style='thin')
                )
            
            for row, status in enumerate(data['summary']['progress_by_status'], start=4):
                ws2.cell(row=row, column=1, value=status['status'].replace('_', ' ').title())
                ws2.cell(row=row, column=2, value=status['count'])
                ws2.cell(row=row, column=3, value=status['avg_progress'])
                
                # Add borders
                for col in range(1, 4):
                    ws2.cell(row=row, column=col).border = Border(
                        left=Side(style='thin'),
                        right=Side(style='thin'),
                        top=Side(style='thin'),
                        bottom=Side(style='thin')
                    )
            
            # Auto-adjust status sheet columns
            for col in range(1, 4):
                max_length = 0
                column_letter = openpyxl.utils.get_column_letter(col)
                
                for row in range(3, 4 + len(data['summary']['progress_by_status'])):
                    cell_value = ws2.cell(row=row, column=col).value
                    if cell_value and not isinstance(cell_value, openpyxl.cell.cell.MergedCell):
                        try:
                            cell_length = len(str(cell_value))
                            if cell_length > max_length:
                                max_length = cell_length
                        except:
                            pass
                
                adjusted_width = min(max_length + 2, 50)
                ws2.column_dimensions[column_letter].width = adjusted_width
        
        wb.save(output)
        return output

    def generate_village_wise(self, data, output):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Village-wise Report"
        
        # Title
        ws.merge_cells('A1:H1')
        ws['A1'] = "TASP Monitoring System - Village-wise Work Report"
        ws['A1'].font = Font(size=16, bold=True)
        ws['A1'].alignment = Alignment(horizontal='center')
        
        # Summary
        ws['A3'] = "Summary"
        ws['A3'].font = Font(bold=True, size=12)
        
        summary_data = [
            ['Total Villages', data['summary']['total_villages']],
            ['Total Works', data['summary']['total_works']],
            ['Total Population', data['summary']['total_population'] if data['summary']['total_population'] else 'N/A'],
            ['Total Sanctioned', data['summary']['total_sanctioned']],
            ['Overall Utilization', f"{data['summary']['utilization_percentage']:.1f}%"],
        ]
        
        for i, (label, value) in enumerate(summary_data, start=4):
            ws[f'A{i}'] = label
            ws[f'B{i}'] = value
            ws[f'A{i}'].font = Font(bold=True)
        
        # Village Data Header
        ws['A8'] = "Village-wise Data"
        ws['A8'].font = Font(bold=True, size=12)
        
        headers = ['Village', 'Taluka', 'District', 'Population', 'Works Count', 'Total Sanctioned', 'Total Utilized', 'Avg Progress', 'Utilization %']
        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=9, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = openpyxl.styles.PatternFill(start_color="DDDDDD", end_color="DDDDDD", fill_type="solid")
            cell.border = Border(
                left=Side(style='thin'),
                right=Side(style='thin'),
                top=Side(style='thin'),
                bottom=Side(style='thin')
            )
        
        # Village Data
        for row, village in enumerate(data['village_data'], start=10):
            ws.cell(row=row, column=1, value=village['village_name'])
            ws.cell(row=row, column=2, value=village['taluka_name'])
            ws.cell(row=row, column=3, value=village['district_name'])
            ws.cell(row=row, column=4, value=village['population'] if village['population'] else 'N/A')
            ws.cell(row=row, column=5, value=village['work_count'])
            ws.cell(row=row, column=6, value=village['total_sanctioned'])
            ws.cell(row=row, column=7, value=village['total_utilized'])
            ws.cell(row=row, column=8, value=village['avg_progress'])
            ws.cell(row=row, column=9, value=village['utilization_percentage'])
            
            # Add borders
            for col in range(1, 10):
                ws.cell(row=row, column=col).border = Border(
                    left=Side(style='thin'),
                    right=Side(style='thin'),
                    top=Side(style='thin'),
                    bottom=Side(style='thin')
                )
        
        # Auto-adjust column widths
        for col in range(1, 10):
            max_length = 0
            column_letter = openpyxl.utils.get_column_letter(col)
            
            for row in range(9, 10 + len(data['village_data'])):
                cell_value = ws.cell(row=row, column=col).value
                if cell_value and not isinstance(cell_value, openpyxl.cell.cell.MergedCell):
                    try:
                        cell_length = len(str(cell_value))
                        if cell_length > max_length:
                            max_length = cell_length
                    except:
                        pass
            
            adjusted_width = min(max_length + 2, 50)
            ws.column_dimensions[column_letter].width = adjusted_width
        
        # Format currency columns
        for row in range(10, 10 + len(data['village_data'])):
            for col in [6, 7]:  # Amount columns
                cell = ws.cell(row=row, column=col)
                if cell.value:
                    cell.number_format = '#,##0.00'
        
        wb.save(output)
        return output

    def generate_taluka_performance(self, data, output):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Taluka Performance"
        
        # Title
        ws.merge_cells('A1:G1')
        ws['A1'] = "TASP Monitoring System - Taluka Performance Report"
        ws['A1'].font = Font(size=16, bold=True)
        ws['A1'].alignment = Alignment(horizontal='center')
        
        # Summary
        ws['A3'] = "Summary"
        ws['A3'].font = Font(bold=True, size=12)
        
        summary_data = [
            ['Total Talukas', data['summary']['total_talukas']],
            ['Total Works', data['summary']['total_works']],
            ['Average Completion Rate', f"{data['summary']['avg_completion_rate']:.1f}%"],
            ['Top Performer', data['summary']['top_performer']],
        ]
        
        for i, (label, value) in enumerate(summary_data, start=4):
            ws[f'A{i}'] = label
            ws[f'B{i}'] = value
            ws[f'A{i}'].font = Font(bold=True)
        
        # Taluka Performance Header
        ws['A8'] = "Taluka Performance Data"
        ws['A8'].font = Font(bold=True, size=12)
        
        headers = ['Taluka', 'District', 'Works', 'Completed', 'Completion %', 'Avg Progress', 'Efficiency Score']
        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=9, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = openpyxl.styles.PatternFill(start_color="DDDDDD", end_color="DDDDDD", fill_type="solid")
            cell.border = Border(
                left=Side(style='thin'),
                right=Side(style='thin'),
                top=Side(style='thin'),
                bottom=Side(style='thin')
            )
        
        # Taluka Performance Data
        for row, taluka in enumerate(data['taluka_data'], start=10):
            ws.cell(row=row, column=1, value=taluka['taluka_name'])
            ws.cell(row=row, column=2, value=taluka['district_name'])
            ws.cell(row=row, column=3, value=taluka['work_count'])
            ws.cell(row=row, column=4, value=taluka['completed_works'])
            ws.cell(row=row, column=5, value=taluka['completion_rate'])
            ws.cell(row=row, column=6, value=taluka['avg_progress'])
            ws.cell(row=row, column=7, value=taluka['efficiency_score'])
            
            # Add borders
            for col in range(1, 8):
                ws.cell(row=row, column=col).border = Border(
                    left=Side(style='thin'),
                    right=Side(style='thin'),
                    top=Side(style='thin'),
                    bottom=Side(style='thin')
                )
        
        # Auto-adjust column widths
        for col in range(1, 8):
            max_length = 0
            column_letter = openpyxl.utils.get_column_letter(col)
            
            for row in range(9, 10 + len(data['taluka_data'])):
                cell_value = ws.cell(row=row, column=col).value
                if cell_value and not isinstance(cell_value, openpyxl.cell.cell.MergedCell):
                    try:
                        cell_length = len(str(cell_value))
                        if cell_length > max_length:
                            max_length = cell_length
                    except:
                        pass
            
            adjusted_width = min(max_length + 2, 50)
            ws.column_dimensions[column_letter].width = adjusted_width
        
        wb.save(output)
        return output

    def generate_photo_log(self, data, output):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Photo Log"
        
        # Title
        ws.merge_cells('A1:F1')
        ws['A1'] = "TASP Monitoring System - Photo Log Report"
        ws['A1'].font = Font(size=16, bold=True)
        ws['A1'].alignment = Alignment(horizontal='center')
        
        # Summary
        ws['A3'] = "Summary"
        ws['A3'].font = Font(bold=True, size=12)
        
        summary_data = [
            ['Total Photos', data['summary']['total_photos']],
            ['Total Works', data['summary']['total_works']],
            ['Works with Photos', data['summary']['works_with_photos']],
            ['Geo-tagged Photos', data['summary']['geo_tagged_photos']],
            ['Photo Coverage', f"{data['summary']['photo_coverage']:.1f}%"],
        ]
        
        for i, (label, value) in enumerate(summary_data, start=4):
            ws[f'A{i}'] = label
            ws[f'B{i}'] = value
            ws[f'A{i}'].font = Font(bold=True)
        
        # Photo Log Header
        ws['A8'] = "Photo Log Data"
        ws['A8'].font = Font(bold=True, size=12)
        
        headers = ['Work ID', 'Work Title', 'Caption', 'Date', 'Latitude', 'Longitude', 'Taken By']
        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=9, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = openpyxl.styles.PatternFill(start_color="DDDDDD", end_color="DDDDDD", fill_type="solid")
            cell.border = Border(
                left=Side(style='thin'),
                right=Side(style='thin'),
                top=Side(style='thin'),
                bottom=Side(style='thin')
            )
        
        # Photo Log Data (limit to first 1000 photos for performance)
        photo_limit = min(1000, len(data['photo_data']))
        for row, photo in enumerate(data['photo_data'][:photo_limit], start=10):
            ws.cell(row=row, column=1, value=photo['work_id'])
            ws.cell(row=row, column=2, value=photo['work_title'])
            ws.cell(row=row, column=3, value=photo['caption'])
            ws.cell(row=row, column=4, value=photo['timestamp'].strftime('%Y-%m-%d'))
            ws.cell(row=row, column=5, value=photo['latitude'])
            ws.cell(row=row, column=6, value=photo['longitude'])
            ws.cell(row=row, column=7, value=photo['taken_by'])
            
            # Add borders
            for col in range(1, 8):
                ws.cell(row=row, column=col).border = Border(
                    left=Side(style='thin'),
                    right=Side(style='thin'),
                    top=Side(style='thin'),
                    bottom=Side(style='thin')
                )
        
        # Auto-adjust column widths
        for col in range(1, 8):
            max_length = 0
            column_letter = openpyxl.utils.get_column_letter(col)
            
            for row in range(9, 10 + photo_limit):
                cell_value = ws.cell(row=row, column=col).value
                if cell_value and not isinstance(cell_value, openpyxl.cell.cell.MergedCell):
                    try:
                        cell_length = len(str(cell_value))
                        if cell_length > max_length:
                            max_length = cell_length
                    except:
                        pass
            
            adjusted_width = min(max_length + 2, 50)
            ws.column_dimensions[column_letter].width = adjusted_width
        
        if len(data['photo_data']) > photo_limit:
            ws.cell(row=10 + photo_limit, column=1, value=f"... and {len(data['photo_data']) - photo_limit} more photos")
        
        wb.save(output)
        return output

    def generate_yearly_comparison(self, data, output):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Yearly Comparison"
        
        current_year = data['years']['current']
        previous_year = data['years']['previous']
        
        # Title
        ws.merge_cells('A1:D1')
        ws['A1'] = f"TASP Monitoring System - Yearly Comparison Report ({previous_year} vs {current_year})"
        ws['A1'].font = Font(size=16, bold=True)
        ws['A1'].alignment = Alignment(horizontal='center')
        
        # Yearly Comparison Header
        ws['A3'] = "Yearly Comparison"
        ws['A3'].font = Font(bold=True, size=12)
        
        headers = ['Metric', f'{previous_year}', f'{current_year}', 'Growth %']
        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=4, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = openpyxl.styles.PatternFill(start_color="DDDDDD", end_color="DDDDDD", fill_type="solid")
            cell.border = Border(
                left=Side(style='thin'),
                right=Side(style='thin'),
                top=Side(style='thin'),
                bottom=Side(style='thin')
            )
        
        # Yearly Comparison Data
        comparison_data = [
            ['Total Works', data['previous_year']['total_works'], data['current_year']['total_works'], data['growth_stats']['total_works_growth']],
            ['Sanctioned Amount', data['previous_year']['total_sanctioned'], data['current_year']['total_sanctioned'], data['growth_stats']['total_sanctioned_growth']],
            ['Completed Works', data['previous_year']['completed_works'], data['current_year']['completed_works'], data['growth_stats']['completed_works_growth']],
            ['Average Progress', data['previous_year']['avg_progress'], data['current_year']['avg_progress'], data['growth_stats']['avg_progress_growth']],
            ['Utilized Amount', data['previous_year']['total_utilized'], data['current_year']['total_utilized'], data['growth_stats']['total_utilized_growth']],
        ]
        
        for row, (metric, prev, curr, growth) in enumerate(comparison_data, start=5):
            ws.cell(row=row, column=1, value=metric)
            ws.cell(row=row, column=2, value=prev)
            ws.cell(row=row, column=3, value=curr)
            ws.cell(row=row, column=4, value=growth)
            
            # Add borders and color coding for growth
            for col in range(1, 5):
                cell = ws.cell(row=row, column=col)
                cell.border = Border(
                    left=Side(style='thin'),
                    right=Side(style='thin'),
                    top=Side(style='thin'),
                    bottom=Side(style='thin')
                )
                
                # Color code growth column
                if col == 4 and growth > 0:
                    cell.font = Font(color="00FF00")  # Green for positive growth
                elif col == 4 and growth < 0:
                    cell.font = Font(color="FF0000")  # Red for negative growth
        
        # Auto-adjust column widths
        for col in range(1, 5):
            max_length = 0
            column_letter = openpyxl.utils.get_column_letter(col)
            
            for row in range(4, 5 + len(comparison_data)):
                cell_value = ws.cell(row=row, column=col).value
                if cell_value and not isinstance(cell_value, openpyxl.cell.cell.MergedCell):
                    try:
                        cell_length = len(str(cell_value))
                        if cell_length > max_length:
                            max_length = cell_length
                    except:
                        pass
            
            adjusted_width = min(max_length + 2, 50)
            ws.column_dimensions[column_letter].width = adjusted_width
        
        # Format currency columns
        for row in range(5, 5 + len(comparison_data)):
            for col in [2, 3]:  # Amount columns for previous and current year
                cell = ws.cell(row=row, column=col)
                if cell.value and isinstance(cell.value, (int, float)):
                    cell.number_format = '#,##0.00'
        
        wb.save(output)
        return output
class CSVReportGenerator:
    def generate_work_summary(self, data, response):
        writer = csv.writer(response)
        
        # Write title and summary
        writer.writerow(['TASP Monitoring System - Work Summary Report'])
        writer.writerow([])
        writer.writerow(['SUMMARY'])
        writer.writerow(['Total Works', data['summary']['total_works']])
        writer.writerow(['Total Sanctioned Amount', f"₹{data['summary']['total_sanctioned']:,.2f}"])
        writer.writerow(['Total Utilized Amount', f"₹{data['summary']['total_utilized']:,.2f}"])
        writer.writerow(['Utilization Percentage', f"{data['summary']['utilization_percentage']:.1f}%"])
        writer.writerow([])
        writer.writerow([])
        
        # Write works header
        headers = ['Work ID', 'Title', 'Department', 'Scheme', 'District', 'Taluka', 'Village', 'Status', 'Progress', 'Sanctioned Amount']
        writer.writerow(headers)
        
        # Write works data
        for work in data['works']:
            writer.writerow([
                work['work_id'],
                work['title'],
                work['department'],
                work['scheme'],
                work['district_name'],
                work['taluka_name'],
                work['village_name'],
                work['status'],
                work['progress'],
                work['sanctioned_amount']
            ])
        
        return response

    def generate_financial_utilization(self, data, response):
        writer = csv.writer(response)
        
        # Write title and summary
        writer.writerow(['TASP Monitoring System - Financial Utilization Report'])
        writer.writerow([])
        writer.writerow(['SUMMARY'])
        writer.writerow(['Total Works', data['summary']['total_works']])
        writer.writerow(['Total Sanctioned Amount', f"₹{data['summary']['total_sanctioned']:,.2f}"])
        writer.writerow(['Total Utilized Amount', f"₹{data['summary']['total_utilized']:,.2f}"])
        writer.writerow(['Utilization Percentage', f"{data['summary']['utilization_percentage']:.1f}%"])
        writer.writerow(['Remaining Balance', f"₹{data['summary']['total_sanctioned'] - data['summary']['total_utilized']:,.2f}"])
        writer.writerow([])
        writer.writerow([])
        
        # Write financial data header
        headers = ['Work ID', 'Title', 'Sanctioned Amount', 'Utilized Amount', 'Balance', 'Utilization %']
        writer.writerow(headers)
        
        # Write financial data
        for work in data['financial_data']:
            writer.writerow([
                work['work_id'],
                work['title'],
                work['sanctioned_amount'],
                work['total_paid'],
                work['balance'],
                f"{work['utilization_percentage']:.1f}%"
            ])
        
        # Add department summary if available
        if 'department_summary' in data and data['department_summary']:
            writer.writerow([])
            writer.writerow([])
            writer.writerow(['DEPARTMENT SUMMARY'])
            dept_headers = ['Department', 'Work Count', 'Total Sanctioned', 'Total Utilized', 'Utilization %']
            writer.writerow(dept_headers)
            
            for dept in data['department_summary']:
                writer.writerow([
                    dept['department'],
                    dept['count'],
                    dept['total_sanctioned'],
                    dept['total_utilized'],
                    f"{dept.get('utilization_percentage', 0):.1f}%"
                ])
        
        return response

    def generate_progress_status(self, data, response):
        writer = csv.writer(response)
        
        # Write title and summary
        writer.writerow(['TASP Monitoring System - Progress Status Report'])
        writer.writerow([])
        writer.writerow(['SUMMARY'])
        writer.writerow(['Total Works', data['summary']['total_works']])
        writer.writerow(['Average Progress', f"{data['summary']['avg_progress']:.1f}%"])
        writer.writerow(['Completed Works', data['summary']['completed_works']])
        writer.writerow(['Delayed Works', data['summary']['delayed_works']])
        writer.writerow(['In Progress Works', data['summary']['total_works'] - data['summary']['completed_works'] - data['summary']['delayed_works']])
        writer.writerow([])
        writer.writerow([])
        
        # Write progress data header
        headers = ['Work ID', 'Title', 'Progress %', 'Status', 'Start Date', 'Expected Completion', 'Days Elapsed', 'Assigned Officer']
        writer.writerow(headers)
        
        # Write progress data
        for work in data['progress_data']:
            writer.writerow([
                work['work_id'],
                work['title'],
                work['current_progress'],
                work['status'],
                work['start_date'],
                work['expected_completion'],
                work['days_elapsed'],
                work['assigned_officer']
            ])
        
        # Add status distribution if available
        if data['summary'].get('progress_by_status'):
            writer.writerow([])
            writer.writerow([])
            writer.writerow(['STATUS DISTRIBUTION'])
            status_headers = ['Status', 'Count', 'Average Progress %']
            writer.writerow(status_headers)
            
            for status in data['summary']['progress_by_status']:
                writer.writerow([
                    status['status'].replace('_', ' ').title(),
                    status['count'],
                    f"{status['avg_progress']:.1f}%"
                ])
        
        return response

    def generate_village_wise(self, data, response):
        writer = csv.writer(response)
        
        # Write title and summary
        writer.writerow(['TASP Monitoring System - Village-wise Work Report'])
        writer.writerow([])
        writer.writerow(['SUMMARY'])
        writer.writerow(['Total Villages', data['summary']['total_villages']])
        writer.writerow(['Total Works', data['summary']['total_works']])
        writer.writerow(['Total Population', data['summary']['total_population'] if data['summary']['total_population'] else 'N/A'])
        writer.writerow(['Total Sanctioned Amount', f"₹{data['summary']['total_sanctioned']:,.2f}"])
        writer.writerow(['Overall Utilization', f"{data['summary']['utilization_percentage']:.1f}%"])
        writer.writerow([])
        writer.writerow([])
        
        # Write village data header
        headers = ['Village', 'Taluka', 'District', 'Population', 'Works Count', 'Total Sanctioned', 'Total Utilized', 'Avg Progress', 'Utilization %']
        writer.writerow(headers)
        
        # Write village data
        for village in data['village_data']:
            writer.writerow([
                village['village_name'],
                village['taluka_name'],
                village['district_name'],
                village['population'] if village['population'] else 'N/A',
                village['work_count'],
                village['total_sanctioned'],
                village['total_utilized'],
                f"{village['avg_progress']:.1f}%",
                f"{village['utilization_percentage']:.1f}%"
            ])
        
        return response

    def generate_taluka_performance(self, data, response):
        writer = csv.writer(response)
        
        # Write title and summary
        writer.writerow(['TASP Monitoring System - Taluka Performance Report'])
        writer.writerow([])
        writer.writerow(['SUMMARY'])
        writer.writerow(['Total Talukas', data['summary']['total_talukas']])
        writer.writerow(['Total Works', data['summary']['total_works']])
        writer.writerow(['Average Completion Rate', f"{data['summary']['avg_completion_rate']:.1f}%"])
        writer.writerow(['Top Performer', data['summary']['top_performer']])
        writer.writerow([])
        writer.writerow([])
        
        # Write taluka performance header
        headers = ['Taluka', 'District', 'Works', 'Completed', 'Completion %', 'Avg Progress', 'Efficiency Score']
        writer.writerow(headers)
        
        # Write taluka performance data
        for taluka in data['taluka_data']:
            writer.writerow([
                taluka['taluka_name'],
                taluka['district_name'],
                taluka['work_count'],
                taluka['completed_works'],
                f"{taluka['completion_rate']:.1f}%",
                f"{taluka['avg_progress']:.1f}%",
                f"{taluka['efficiency_score']:.1f}"
            ])
        
        return response

    def generate_photo_log(self, data, response):
        writer = csv.writer(response)
        
        # Write title and summary
        writer.writerow(['TASP Monitoring System - Photo Log Report'])
        writer.writerow([])
        writer.writerow(['SUMMARY'])
        writer.writerow(['Total Photos', data['summary']['total_photos']])
        writer.writerow(['Total Works', data['summary']['total_works']])
        writer.writerow(['Works with Photos', data['summary']['works_with_photos']])
        writer.writerow(['Geo-tagged Photos', data['summary']['geo_tagged_photos']])
        writer.writerow(['Photo Coverage', f"{data['summary']['photo_coverage']:.1f}%"])
        writer.writerow([])
        writer.writerow([])
        
        # Write photo log header
        headers = ['Work ID', 'Work Title', 'Caption', 'Date', 'Latitude', 'Longitude', 'Accuracy (m)', 'Taken By']
        writer.writerow(headers)
        
        # Write photo log data (limit to first 5000 for performance)
        photo_limit = min(5000, len(data['photo_data']))
        for photo in data['photo_data'][:photo_limit]:
            writer.writerow([
                photo['work_id'],
                photo['work_title'],
                photo['caption'],
                photo['timestamp'].strftime('%Y-%m-%d'),
                photo['latitude'] if photo['latitude'] else '',
                photo['longitude'] if photo['longitude'] else '',
                photo['accuracy'] if photo['accuracy'] else '',
                photo['taken_by']
            ])
        
        if len(data['photo_data']) > photo_limit:
            writer.writerow([])
            writer.writerow([f"... and {len(data['photo_data']) - photo_limit} more photos"])
        
        return response

    def generate_yearly_comparison(self, data, response):
        writer = csv.writer(response)
        
        current_year = data['years']['current']
        previous_year = data['years']['previous']
        
        # Write title and summary
        writer.writerow([f'TASP Monitoring System - Yearly Comparison Report ({previous_year} vs {current_year})'])
        writer.writerow([])
        writer.writerow(['YEARLY COMPARISON'])
        
        # Write comparison header
        headers = ['Metric', f'{previous_year}', f'{current_year}', 'Growth %']
        writer.writerow(headers)
        
        # Write comparison data
        comparison_data = [
            ['Total Works', 
             data['previous_year']['total_works'], 
             data['current_year']['total_works'],
             f"{data['growth_stats']['total_works_growth']:+.1f}%"],
            ['Sanctioned Amount', 
             f"₹{data['previous_year']['total_sanctioned']:,.2f}", 
             f"₹{data['current_year']['total_sanctioned']:,.2f}",
             f"{data['growth_stats']['total_sanctioned_growth']:+.1f}%"],
            ['Completed Works', 
             data['previous_year']['completed_works'], 
             data['current_year']['completed_works'],
             f"{data['growth_stats']['completed_works_growth']:+.1f}%"],
            ['Average Progress', 
             f"{data['previous_year']['avg_progress']:.1f}%", 
             f"{data['current_year']['avg_progress']:.1f}%",
             f"{data['growth_stats']['avg_progress_growth']:+.1f}%"],
            ['Utilized Amount', 
             f"₹{data['previous_year']['total_utilized']:,.2f}", 
             f"₹{data['current_year']['total_utilized']:,.2f}",
             f"{data['growth_stats']['total_utilized_growth']:+.1f}%"],
        ]
        
        for row in comparison_data:
            writer.writerow(row)
        
        # Add overall summary
        writer.writerow([])
        writer.writerow(['OVERALL SUMMARY'])
        writer.writerow(['Total Works (All Years)', data['summary']['total_works']])
        writer.writerow(['Total Sanctioned (All Years)', f"₹{data['summary']['total_sanctioned']:,.2f}"])
        writer.writerow(['Total Utilized (All Years)', f"₹{data['summary']['total_utilized']:,.2f}"])
        writer.writerow(['Overall Utilization', f"{data['summary']['utilization_percentage']:.1f}%"])
        
        return response