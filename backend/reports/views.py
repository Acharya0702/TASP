from django.shortcuts import render
from rest_framework import viewsets, status, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from django.http import HttpResponse
from django.utils import timezone
import os
import tempfile
from io import BytesIO
import csv
from django.core.files.base import ContentFile

from .models import ReportTemplate, GeneratedReport
from .serializers import (
    ReportTemplateSerializer, GeneratedReportSerializer, ReportGenerationSerializer
)
from .generators import (
    WorkSummaryReportGenerator, FinancialUtilizationReportGenerator,
    ProgressStatusReportGenerator, VillageWiseReportGenerator,
    TalukaPerformanceReportGenerator, PhotoLogReportGenerator,
    YearlyComparisonReportGenerator,
    PDFReportGenerator, ExcelReportGenerator, CSVReportGenerator
)

class ReportTemplateViewSet(viewsets.ModelViewSet):
    serializer_class = ReportTemplateSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        user = self.request.user
        queryset = ReportTemplate.objects.filter(is_active=True)
        
        # Users can only see their own templates or system templates
        if user.role not in ['super_admin', 'district_admin']:
            queryset = queryset.filter(created_by=user)
        
        return queryset
    
    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

class GeneratedReportViewSet(viewsets.ModelViewSet):
    serializer_class = GeneratedReportSerializer
    permission_classes = [permissions.IsAuthenticated]
    
    def get_queryset(self):
        user = self.request.user
        queryset = GeneratedReport.objects.select_related('template', 'generated_by')
        
        # Users can only see their own generated reports
        if user.role not in ['super_admin', 'district_admin']:
            queryset = queryset.filter(generated_by=user)
        
        return queryset
    
    def perform_create(self, serializer):
        serializer.save(generated_by=self.request.user)

class ReportViewSet(viewsets.ViewSet):
    permission_classes = [permissions.IsAuthenticated]
    
    @action(detail=False, methods=['post'], url_path='generate')
    def generate_report(self, request):
        """Generate report and save to GeneratedReport model"""
        try:
            print("🔄 Starting report generation...")
            serializer = ReportGenerationSerializer(data=request.data)

            if not serializer.is_valid():
                print("❌ Serializer validation failed:", serializer.errors)
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

            print("✅ Serializer validation passed")
            data = serializer.validated_data
            report_type = data['report_type']
            format_type = data['format']

            print(f"📊 Generating {report_type} report in {format_type} format")

            # Create GeneratedReport entry first (template can be null)
            generated_report = GeneratedReport.objects.create(
                template=None,  # This is now allowed due to null=True
                file_name=f"{report_type}_report_{timezone.now().strftime('%Y%m%d_%H%M%S')}.{format_type}",
                status='processing',
                generated_by=request.user,
                parameters=data
            )

            # Get report data based on type
            report_data = self._get_report_data(report_type, data)
            
            print(f"✅ Report data generated, creating {format_type} file...")

            # Generate file and save to GeneratedReport
            file_content = None
            content_type = None
            
            if format_type == 'pdf':
                file_content = self._generate_pdf_report(report_type, report_data)
                content_type = 'application/pdf'
            elif format_type == 'xlsx':
                file_content = self._generate_excel_report(report_type, report_data)
                content_type = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            elif format_type == 'csv':
                file_content = self._generate_csv_report(report_type, report_data)
                content_type = 'text/csv'
            else:
                raise ValueError(f"Unsupported format: {format_type}")

            # Save file to GeneratedReport
            file_name = f"{report_type}_{timezone.now().strftime('%Y%m%d_%H%M%S')}.{format_type}"
            
            if file_content:
                generated_report.file.save(file_name, ContentFile(file_content))
                generated_report.file_size = len(file_content)
                generated_report.status = 'completed'
                generated_report.completed_at = timezone.now()
                generated_report.save()

                print(f"✅ Report saved to database: {generated_report.file_name}")

                # Return file download
                response = HttpResponse(file_content, content_type=content_type)
                response['Content-Disposition'] = f'attachment; filename="{generated_report.file_name}"'
                
                return response
            else:
                raise ValueError("File content generation failed")

        except Exception as e:
            print(f"❌ Report generation failed: {str(e)}")
            import traceback
            traceback.print_exc()

            # Update report status to failed
            if 'generated_report' in locals():
                generated_report.status = 'failed'
                generated_report.save()

            return Response(
                {'error': f'Report generation failed: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    def _get_report_data(self, report_type, data):
        """Get report data based on type"""
        try:
            if report_type == 'work_summary':
                generator = WorkSummaryReportGenerator(data)
            elif report_type == 'financial_utilization':
                generator = FinancialUtilizationReportGenerator(data)
            elif report_type == 'progress_status':
                generator = ProgressStatusReportGenerator(data)
            elif report_type == 'village_wise':
                generator = VillageWiseReportGenerator(data)
            elif report_type == 'taluka_performance':
                generator = TalukaPerformanceReportGenerator(data)
            elif report_type == 'photo_log':
                generator = PhotoLogReportGenerator(data)
            elif report_type == 'yearly_comparison':
                generator = YearlyComparisonReportGenerator(data)
            else:
                raise ValueError(f'Unsupported report type: {report_type}')
            
            return generator.get_report_data()
        except Exception as e:
            print(f"❌ Error getting report data: {str(e)}")
            # Return basic data structure to prevent complete failure
            return {
                'works': [],
                'report_type': report_type,
                'generated_at': timezone.now().strftime('%Y-%m-%d %H:%M:%S'),
                'filters': data
            }

    def _generate_pdf_report(self, report_type, report_data):
        """Generate PDF report and return bytes"""
        try:
            from io import BytesIO
            buffer = BytesIO()
            
            pdf_generator = PDFReportGenerator()
            
            if report_type == 'work_summary':
                pdf_generator.generate_work_summary(report_data, buffer)
            elif report_type == 'financial_utilization':
                pdf_generator.generate_financial_utilization(report_data, buffer)
            elif report_type == 'progress_status':
                pdf_generator.generate_progress_status(report_data, buffer)
            elif report_type == 'village_wise':
                pdf_generator.generate_village_wise(report_data, buffer)
            elif report_type == 'taluka_performance':
                pdf_generator.generate_taluka_performance(report_data, buffer)
            elif report_type == 'photo_log':
                pdf_generator.generate_photo_log(report_data, buffer)
            elif report_type == 'yearly_comparison':
                pdf_generator.generate_yearly_comparison(report_data, buffer)
            else:
                pdf_generator.generate_work_summary(report_data, buffer)
            
            return buffer.getvalue()
        except Exception as e:
            print(f"❌ PDF generation failed: {str(e)}")
            # Return a simple PDF or raise the exception
            raise e

    def _generate_excel_report(self, report_type, report_data):
        """Generate Excel report and return bytes"""
        try:
            from io import BytesIO
            buffer = BytesIO()
            
            excel_generator = ExcelReportGenerator()
            
            if report_type == 'work_summary':
                excel_generator.generate_work_summary(report_data, buffer)
            elif report_type == 'financial_utilization':
                excel_generator.generate_financial_utilization(report_data, buffer)
            elif report_type == 'progress_status':
                excel_generator.generate_progress_status(report_data, buffer)
            elif report_type == 'village_wise':
                excel_generator.generate_village_wise(report_data, buffer)
            elif report_type == 'taluka_performance':
                excel_generator.generate_taluka_performance(report_data, buffer)
            elif report_type == 'photo_log':
                excel_generator.generate_photo_log(report_data, buffer)
            elif report_type == 'yearly_comparison':
                excel_generator.generate_yearly_comparison(report_data, buffer)
            else:
                excel_generator.generate_work_summary(report_data, buffer)
            
            return buffer.getvalue()
        except Exception as e:
            print(f"❌ Excel generation failed: {str(e)}")
            raise e

    def _generate_csv_report(self, report_type, report_data):
        """Generate CSV report and return bytes"""
        try:
            from io import StringIO
            
            output = StringIO()
            writer = csv.writer(output)
            
            # Add CSV header based on report type
            if report_type == 'work_summary':
                writer.writerow(['Work ID', 'Title', 'Department', 'Progress', 'Status', 'Location'])
                for work in report_data.get('works', []):
                    writer.writerow([
                        work.get('work_id', ''),
                        work.get('title', ''),
                        work.get('department', ''),
                        work.get('current_progress', 0),
                        work.get('status', ''),
                        f"{work.get('village_name', '')}, {work.get('taluka_name', '')}"
                    ])
            elif report_type == 'financial_utilization':
                writer.writerow(['Work ID', 'Title', 'Sanctioned Amount', 'Total Payments', 'Utilization %'])
                for work in report_data.get('works', []):
                    writer.writerow([
                        work.get('work_id', ''),
                        work.get('title', ''),
                        work.get('sanctioned_amount', 0),
                        work.get('total_payments', 0),
                        work.get('payment_utilization', 0)
                    ])
            else:
                # Default CSV format for other report types
                writer.writerow(['Report Type', 'Generated At', 'Data Available'])
                writer.writerow([report_type, timezone.now().strftime('%Y-%m-%d %H:%M:%S'), 'Yes'])
            
            return output.getvalue().encode('utf-8')
        except Exception as e:
            print(f"❌ CSV generation failed: {str(e)}")
            raise e

    @action(detail=False, methods=['get'], url_path='recent')
    def recent_reports(self, request):
        """Get recently generated reports for dashboard"""
        try:
            # Get last 5 reports generated by current user
            recent_reports = GeneratedReport.objects.filter(
                generated_by=request.user,
                status='completed'
            ).select_related('template').order_by('-generated_at')[:5]
            
            serializer = GeneratedReportSerializer(recent_reports, many=True)
            
            return Response({
                'count': recent_reports.count(),
                'recent_reports': serializer.data
            })
            
        except Exception as e:
            print(f"❌ Error fetching recent reports: {str(e)}")
            return Response({
                'count': 0,
                'recent_reports': []
            })

    @action(detail=False, methods=['get'], url_path='types')
    def report_types(self, request):
        """Get available report types"""
        from .models import ReportTemplate
        
        return Response({
            'report_types': dict(ReportTemplate.REPORT_TYPES),
            'formats': dict(ReportTemplate.FORMAT_CHOICES)
        })
    
    @action(detail=False, methods=['get'], url_path='stats')
    def report_stats(self, request):
        """Get reporting statistics"""
        try:
            print("📊 Generating report statistics...")

            from works.models import Work
            from payments.models import Payment
            from django.db.models import Sum, Count

            # Get basic statistics with error handling
            try:
                total_works = Work.objects.count()
                print(f"✅ Total works: {total_works}")
            except Exception as e:
                print(f"❌ Error counting works: {e}")
                total_works = 0

            try:
                total_payments = Payment.objects.count()
                print(f"✅ Total payments: {total_payments}")
            except Exception as e:
                print(f"❌ Error counting payments: {e}")
                total_payments = 0

            try:
                payment_aggregate = Payment.objects.aggregate(total=Sum('amount'))
                total_amount = payment_aggregate['total'] or 0
                print(f"✅ Total amount: {total_amount}")
            except Exception as e:
                print(f"❌ Error calculating total amount: {e}")
                total_amount = 0

            # Get generated reports count for current user
            try:
                user_reports_count = GeneratedReport.objects.filter(
                    generated_by=request.user,
                    status='completed'
                ).count()
                print(f"✅ User reports count: {user_reports_count}")
            except Exception as e:
                print(f"❌ Error counting user reports: {e}")
                user_reports_count = 0

            # Works by status
            try:
                works_by_status = list(Work.objects.values('status').annotate(
                    count=Count('id')
                ))
            except Exception as e:
                print(f"❌ Error getting works by status: {e}")
                works_by_status = []

            # Payments by type
            try:
                payments_by_type = list(Payment.objects.values('payment_type').annotate(
                    count=Count('id'),
                    total=Sum('amount')
                ))
            except Exception as e:
                print(f"❌ Error getting payments by type: {e}")
                payments_by_type = []

            # Return FLAT structure (no nesting)
            stats = {
                'total_works': total_works,
                'total_payments': total_payments,
                'total_amount': float(total_amount),
                'user_reports_count': user_reports_count,  # Add this for dashboard
                'works_by_status': works_by_status,
                'payments_by_type': payments_by_type,
            }

            print("✅ Report stats generated successfully:", stats)
            return Response(stats)

        except Exception as e:
            print(f"❌ Error generating report stats: {str(e)}")
            import traceback
            traceback.print_exc()

            # Return basic stats even if there's an error
            fallback_stats = {
                'total_works': 0,
                'total_payments': 0,
                'total_amount': 0.0,
                'user_reports_count': 0,
                'works_by_status': [],
                'payments_by_type': [],
            }
            return Response(fallback_stats)