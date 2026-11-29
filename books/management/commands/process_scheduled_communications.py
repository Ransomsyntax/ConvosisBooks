from django.core.mail import EmailMessage
from django.core.management.base import BaseCommand
from django.conf import settings
from django.utils import timezone

from books.models import CommunicationEvent
from books import services


class Command(BaseCommand):
    help = 'Send due scheduled communication emails and record delivery status.'

    def handle(self, *args, **options):
        due = CommunicationEvent.objects.select_related('organization', 'created_by').filter(
            channel='scheduled_email',
            status='pending',
            scheduled_at__lte=timezone.now(),
        ).order_by('scheduled_at')[:100]
        sent_count = 0
        for event in due:
            recipients = event.recipients or {}
            to = recipients.get('to') or []
            cc = recipients.get('cc') or []
            bcc = recipients.get('bcc') or []
            if not to:
                event.status = 'failed'
                event.error_message = 'Scheduled email has no recipient.'
                event.save(update_fields=['status', 'error_message', 'updated_at'])
                continue
            try:
                email = EmailMessage(
                    subject=event.subject,
                    body=event.body,
                    from_email=(event.organization.email_settings or {}).get('from_email') or settings.DEFAULT_FROM_EMAIL,
                    to=to,
                    cc=cc,
                    bcc=bcc,
                )
                if event.body:
                    email.attach_alternative(event.body, 'text/html')
                sent = email.send(fail_silently=False)
                if sent != 1:
                    raise RuntimeError('Email backend did not complete delivery.')
                event.status = 'delivered'
                event.sent_at = timezone.now()
                event.save(update_fields=['status', 'sent_at', 'updated_at'])
                sent_count += 1
            except Exception as error:
                event.status = 'failed'
                event.error_message = str(error)[:4000]
                event.save(update_fields=['status', 'error_message', 'updated_at'])
        self.stdout.write(self.style.SUCCESS(f'Processed due scheduled emails: {sent_count} delivered'))
