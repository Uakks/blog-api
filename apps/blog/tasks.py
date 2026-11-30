from celery import shared_task

from django.conf import settings
from django.core.mail import send_mail

from apps.blog.models import Comment


@shared_task
def send_new_comment_email(comment_id: int) -> None:
    comment = (
        Comment.objects
        .select_related("author", "post__author")
        .filter(pk=comment_id)
        .first()
    )

    if comment is None:
        return

    post = comment.post

    if comment.author_id == post.author_id:
        return

    commenter_name = (
        f"{comment.author.first_name} "
        f"{comment.author.last_name}"
    ).strip() or comment.author.email

    send_mail(
        subject=f'New comment on "{post.title}"',
        message=(
            f"{commenter_name} commented on your post.\n\n"
            f"Comment:\n{comment.body}"
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[post.author.email],
    )