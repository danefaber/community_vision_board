import logging

from django.conf import settings
from django.core.mail import EmailMessage
from django.db.models import Q
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from .models import Post, Subscriber

logger = logging.getLogger(__name__)


def send_email(message, description):
    """Send an email, logging the failure instead of crashing or failing silently."""
    try:
        message.send()
    except Exception:
        logger.exception("Failed to send %s", description)
        return False
    return True


@receiver(pre_save, sender=Post)
def remember_old_status(sender, instance, **kwargs):
    """Before a post is saved, remember what its status was so we can tell if it just changed."""
    if instance.pk:
        old = Post.objects.filter(pk=instance.pk).values_list("status", flat=True).first()
        instance._old_status = old
    else:
        instance._old_status = None


@receiver(post_save, sender=Post)
def send_status_emails(sender, instance, created, **kwargs):
    """After a post is saved, send emails if a moderator just approved or rejected it."""
    if kwargs.get("raw"):
        return  # skip when loading fixtures

    old_status = getattr(instance, "_old_status", None)
    if instance.status == old_status:
        return

    if instance.status == "approved":
        notify_poster_approved(instance)
        notify_subscribers(instance)
    elif instance.status == "rejected":
        notify_poster_rejected(instance)


def notify_poster_approved(post):
    body = (
        f"Good news! Your post \"{post.title}\" was approved by a moderator "
        "and is now live on the Community Vision Board.\n\n"
        "You can still edit it or mark it as resolved with the private edit link "
        "we emailed you when you submitted it.\n"
    )
    send_email(
        EmailMessage(
            subject=f"Your post is live: {post.title}",
            body=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[post.contact_email],
        ),
        f"approval email for post {post.pk}",
    )


def notify_poster_rejected(post):
    body = f"Your post \"{post.title}\" was not approved by a moderator.\n\n"
    if post.rejection_reason:
        body += f"Reason: {post.rejection_reason}\n\n"
    body += (
        "You can fix your post with the private edit link we emailed you when you "
        "submitted it. Edited posts go back to moderator review.\n"
    )
    send_email(
        EmailMessage(
            subject=f"Your post was not approved: {post.title}",
            body=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[post.contact_email],
        ),
        f"rejection email for post {post.pk}",
    )


def notify_subscribers(post):
    """
    Email active subscribers about a newly approved post.

    Subscribers who picked categories only get posts in those categories.
    Subscribers who didn't pick any get every post.
    """
    emails = list(
        Subscriber.objects.filter(active=True)
        .filter(Q(categories=post.category) | Q(categories__isnull=True))
        .values_list("email", flat=True)
        .distinct()
    )
    if not emails:
        return

    body = (
        f"A new post was just added to the Community Vision Board.\n\n"
        f"{post.title}\n"
        f"Category: {post.category}\n"
    )
    if post.location:
        body += f"Location: {post.location}\n"
    body += f"\n{post.description}\n"

    # BCC so subscribers can't see each other's email addresses
    send_email(
        EmailMessage(
            subject=f"New post: {post.title}",
            body=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[],
            bcc=emails,
        ),
        f"subscriber alert for post {post.pk}",
    )