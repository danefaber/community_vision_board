from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac

from .models import ReportSubmissionLock, ReportSubmissionRecord


REPORTS_PER_HOUR = 5


class ReportRateLimitExceeded(Exception):
    pass


def get_reporter_ip_hash(request):
    ip_address = request.META.get("REMOTE_ADDR")

    if not ip_address:
        raise ValueError("Client IP address is unavailable.")

    return salted_hmac(
        "board.report_limits",
        ip_address,
        algorithm="sha256",
    ).hexdigest()


def create_report_with_rate_limit(request, create_report):
    ip_hash = get_reporter_ip_hash(request)

    lock, _ = ReportSubmissionLock.objects.get_or_create(
        ip_hash=ip_hash,
    )

    with transaction.atomic():
        ReportSubmissionLock.objects.select_for_update().get(
            pk=lock.pk,
        )

        cutoff = timezone.now() - timedelta(hours=1)

        recent_count = ReportSubmissionRecord.objects.filter(
            ip_hash=ip_hash,
            created_at__gte=cutoff,
        ).count()

        if recent_count >= REPORTS_PER_HOUR:
            raise ReportRateLimitExceeded(
                "You have reached the limit of 5 reports per hour."
            )

        report = create_report()

        if report is None or report.pk is None:
            raise ValueError("The report was not saved.")

        ReportSubmissionRecord.objects.create(
            ip_hash=ip_hash,
        )

        return report