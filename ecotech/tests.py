from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import (
    ContactMessage,
    Department,
    Employee,
    Project,
    ProjectAssignment,
    WorkLog,
)


class PublicPagesTests(TestCase):
    def test_public_pages_load(self):
        page_names = (
            'home',
            'solutions',
            'process',
            'about',
            'impact',
            'resources',
            'contact',
        )

        for page_name in page_names:
            with self.subTest(page=page_name):
                response = self.client.get(reverse(page_name))
                self.assertEqual(response.status_code, 200)


class ContactMessageTests(TestCase):
    def test_valid_contact_message_is_saved_and_redirects(self):
        response = self.client.post(
            reverse('contact'),
            {
                'name': '  Ana Pérez  ',
                'email': 'ana@example.com',
                'message': 'Necesitamos mejorar nuestros procesos.',
            },
        )

        self.assertRedirects(response, reverse('contact'))
        self.assertEqual(ContactMessage.objects.count(), 1)
        contact_message = ContactMessage.objects.get()
        self.assertEqual(contact_message.name, 'Ana Pérez')
        self.assertEqual(contact_message.message, 'Necesitamos mejorar nuestros procesos.')

    def test_short_contact_message_is_rejected(self):
        response = self.client.post(
            reverse('contact'),
            {
                'name': 'Ana Pérez',
                'email': 'ana@example.com',
                'message': 'Corto',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(ContactMessage.objects.count(), 0)
        self.assertIn('message', response.context['form'].errors)


class ReportsTests(TestCase):
    def setUp(self):
        department = Department.objects.create(name='Operaciones')
        employee = Employee.objects.create(
            name='Ana Pérez',
            email='ana@example.com',
            department=department,
        )
        project = Project.objects.create(name='Optimización')
        ProjectAssignment.objects.create(employee=employee, project=project)
        WorkLog.objects.create(
            employee=employee,
            project=project,
            activity='Análisis',
            date=date(2026, 12, 1),
            hours=Decimal('2.50'),
        )

    def test_reports_require_staff_access(self):
        response = self.client.get(reverse('reports'))

        self.assertEqual(response.status_code, 302)
        self.assertIn('/admin/login/', response['Location'])

    def test_staff_can_view_filtered_work_log_totals(self):
        staff_user = User.objects.create_user(
            username='staff',
            password='test-password',
            is_staff=True,
        )
        self.client.force_login(staff_user)

        response = self.client.get(reverse('reports'), {'start_date': '2026-12-01'})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['total_hours'], Decimal('2.50'))
        self.assertEqual(response.context['logs'].count(), 1)
