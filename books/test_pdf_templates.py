import json
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from . import pdf_templates, services
from .models import Customer, Organization, PDFTemplate, Quote, QuoteLine, RecurringInvoice, UserProfile


class PDFTemplateTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(username='pdf-admin', password='test-password')
        self.organization = Organization.objects.create(name='Template Test Co', base_currency='INR')
        UserProfile.objects.create(
            user=self.user, organization=self.organization, role=UserProfile.ADMIN,
        )
        self.customer = Customer.objects.create(
            organization=self.organization, name='Actual Customer', email='customer@example.test',
        )
        self.quote = Quote.objects.create(
            organization=self.organization,
            customer=self.customer,
            number='QT-PDF-100',
            date=date(2026, 11, 30),
            due_date=date(2026, 12, 30),
            place_of_supply='Kerala',
            subtotal=Decimal('1000.00'),
            cgst=Decimal('90.00'),
            sgst=Decimal('90.00'),
            total=Decimal('1180.00'),
            notes='Actual saved quote note',
            custom_fields_data={'Engagement': 'Saved configuration'},
        )
        QuoteLine.objects.create(
            quote=self.quote,
            description='Database-backed consulting service',
            quantity=Decimal('2.000'),
            rate=Decimal('500.00'),
            discount_percent=Decimal('0.00'),
            discount_amount=Decimal('0.00'),
            gst_rate=Decimal('18.00'),
            taxable=Decimal('1000.00'),
            tax_amount=Decimal('180.00'),
            line_total=Decimal('1180.00'),
        )
        self.client.force_login(self.user)

    def test_module_defaults_are_created_and_isolated(self):
        response = self.client.get('/api/pdf-templates/')
        self.assertEqual(response.status_code, 200)
        templates = response.json()['templates']
        self.assertEqual(len(templates), 6)
        self.assertEqual({template['module_type'] for template in templates}, {
            'quotes', 'sales-orders', 'invoices', 'recurring-invoices', 'purchase-orders', 'bills',
        })
        self.assertTrue(all(template['is_default'] for template in templates))

        quote_templates = self.client.get('/api/pdf-templates/?module=quotes').json()['templates']
        self.assertEqual(len(quote_templates), 1)
        self.assertEqual(quote_templates[0]['module_type'], 'quotes')

    def test_template_crud_default_and_duplicate(self):
        self.client.get('/api/pdf-templates/')
        template = PDFTemplate.objects.get(organization=self.organization, module_type='quotes')
        configuration = pdf_templates.default_configuration()
        configuration['primary_color'] = '#0f766e'
        create = self.client.post('/api/pdf-templates/', data={
            'name': 'Customer Copy',
            'description': 'A separate customer-facing layout',
            'module_type': 'quotes',
            'configuration': configuration,
        }, content_type='application/json')
        self.assertEqual(create.status_code, 201)
        created_id = create.json()['template']['id']

        set_default = self.client.post(f'/api/pdf-templates/{created_id}/default/', data={}, content_type='application/json')
        self.assertEqual(set_default.status_code, 200)
        template.refresh_from_db()
        self.assertFalse(template.is_default)
        self.assertTrue(PDFTemplate.objects.get(pk=created_id).is_default)
        self.assertEqual(PDFTemplate.objects.filter(
            organization=self.organization, module_type='quotes', is_default=True,
        ).count(), 1)

        duplicate = self.client.post(
            f'/api/pdf-templates/{created_id}/duplicate/',
            data={'name': 'Customer Copy - Duplicate'},
            content_type='application/json',
        )
        self.assertEqual(duplicate.status_code, 201)
        self.assertEqual(duplicate.json()['template']['configuration']['primary_color'], '#0f766e')

        update = self.client.patch(
            f'/api/pdf-templates/{created_id}/',
            data={'name': 'Customer Copy Renamed'},
            content_type='application/json',
        )
        self.assertEqual(update.status_code, 200)
        self.assertEqual(update.json()['template']['name'], 'Customer Copy Renamed')

        delete_system = self.client.delete(f'/api/pdf-templates/{template.pk}/')
        self.assertEqual(delete_system.status_code, 409)

    def test_pdf_endpoint_renders_saved_transaction_and_rejects_cross_module_template(self):
        template = self.client.get('/api/pdf-templates/?module=quotes').json()['templates'][0]
        saved_template = PDFTemplate.objects.get(pk=template['id'])
        saved_template.configuration = pdf_templates.validate_configuration({
            **saved_template.configuration,
            'columns': ['description', 'quantity', 'total'],
            'column_widths': {'description': 50, 'quantity': 20, 'total': 30},
            'column_alignments': {'description': 'left', 'quantity': 'center', 'total': 'right'},
            'heading_size': 16,
            'table_padding': 3,
            'section_spacing_mm': 10,
        })
        saved_template.save(update_fields=['configuration', 'updated_at'])
        response = self.client.get(f'/api/pdf-templates/quotes/{self.quote.pk}/render/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertTrue(response.content.startswith(b'%PDF-'))
        self.assertIn('inline;', response['Content-Disposition'])

        download = self.client.get(
            f'/api/pdf-templates/quotes/{self.quote.pk}/render/?template_id={saved_template.pk}&download=1',
        )
        self.assertEqual(download.status_code, 200)
        self.assertIn('attachment;', download['Content-Disposition'])

        invoice_template = self.client.get('/api/pdf-templates/?module=invoices').json()['templates'][0]
        wrong_module = self.client.get(
            f'/api/pdf-templates/quotes/{self.quote.pk}/render/?template_id={invoice_template["id"]}',
        )
        self.assertEqual(wrong_module.status_code, 404)
        invalid_template = self.client.get(
            f'/api/pdf-templates/quotes/{self.quote.pk}/render/?template_id=invalid',
        )
        self.assertEqual(invalid_template.status_code, 400)

    def test_configuration_rejects_invalid_values_and_formats_indian_currency(self):
        with self.assertRaises(ValidationError):
            pdf_templates.validate_configuration({'primary_color': 'blue'})
        config = pdf_templates.validate_configuration({
            'page_size': 'Custom',
            'custom_page_size': {'width': 200, 'height': 300},
            'columns': ['description', 'quantity', 'total'],
            'column_widths': {'description': 50, 'quantity': 20, 'total': 30},
            'column_alignments': {'description': 'center', 'quantity': 'right', 'total': 'left'},
            'heading_size': 18,
            'table_padding': 4,
            'section_spacing_mm': 12,
            'margins': {'top': 10},
        })
        self.assertEqual(config['custom_page_size']['width'], 200)
        self.assertEqual(config['margins']['right'], 14)
        self.assertEqual(config['column_widths']['description'], 50)
        self.assertEqual(config['column_alignments']['quantity'], 'right')
        self.assertEqual(config['heading_size'], 18)
        self.assertEqual(pdf_templates._money(Decimal('1234567.89'), 'INR'), 'INR 12,34,567.89')
        with self.assertRaises(ValidationError):
            pdf_templates.validate_configuration({'column_widths': {'total': 100}})
        with self.assertRaises(ValidationError):
            pdf_templates.validate_configuration({'column_alignments': {'total': 'justify'}})
        self.assertEqual(pdf_templates._label('ml', 'Invoice'), 'ഇൻവോയ്സ്')

    def test_localized_pdf_renders_when_script_font_is_installed(self):
        configuration = pdf_templates.default_configuration()
        configuration['language'] = 'ml'
        template = PDFTemplate.objects.create(
            organization=self.organization,
            name='Malayalam Quote',
            module_type='quotes',
            configuration=configuration,
        )
        try:
            rendered = pdf_templates.render_document_pdf(
                self.quote, 'quotes', self.organization, template,
            )
        except ValidationError as error:
            if 'font is unavailable' in str(error) or 'HarfBuzz shaping' in str(error):
                self.skipTest(str(error))
            raise
        self.assertTrue(rendered.startswith(b'%PDF-'))

    def test_templates_are_scoped_to_the_active_organization(self):
        template = self.client.get('/api/pdf-templates/').json()['templates'][0]
        user_model = get_user_model()
        other_user = user_model.objects.create_user(username='other-pdf-admin', password='test-password')
        other_organization = Organization.objects.create(name='Other Template Co')
        UserProfile.objects.create(
            user=other_user, organization=other_organization, role=UserProfile.ADMIN,
        )
        self.client.force_login(other_user)
        response = self.client.get(f'/api/pdf-templates/{template["id"]}/')
        self.assertEqual(response.status_code, 404)

    def test_recurring_profile_template_is_inherited_by_generated_invoice(self):
        invoice_template = self.client.get('/api/pdf-templates/?module=invoices').json()['templates'][0]
        template = PDFTemplate.objects.get(pk=invoice_template['id'])
        profile = RecurringInvoice.objects.create(
            organization=self.organization,
            profile_name='Monthly template profile',
            customer=self.customer,
            frequency='monthly',
            start_date=date(2026, 12, 1),
            next_date=date(2026, 12, 1),
            invoice_pdf_template=template,
            subtotal=Decimal('1000.00'),
            total=Decimal('1000.00'),
        )
        update = self.client.put(
            f'/api/recurring-invoices/{profile.pk}/',
            data=json.dumps({'invoice_pdf_template_id': template.pk}),
            content_type='application/json',
        )
        self.assertEqual(update.status_code, 200)
        profile.refresh_from_db()
        self.assertEqual(profile.invoice_pdf_template_id, template.pk)

        invoice = services.generate_invoice_from_recurring_profile(profile, user=self.user)
        self.assertEqual(invoice.pdf_template_id, template.pk)

        with patch('books.api.pdf_template_engine.render_document_pdf', return_value=b'%PDF-test') as render_pdf:
            response = self.client.get(f'/api/pdf-templates/invoices/{invoice.pk}/render/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b'%PDF-test')
        self.assertEqual(render_pdf.call_args.args[3].pk, template.pk)
