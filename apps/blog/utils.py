from django.utils.text import slugify

from apps.blog.models import Post


def generate_unique_slug(title: str) -> str:
    base_slug = slugify(title) or "post"
    max_length = Post.SLUG_MAX_LENGTH

    base_slug = base_slug[:max_length]
    slug = base_slug
    counter = 2

    while Post.objects.filter(slug=slug).exists():
        suffix = f"-{counter}"

        slug = (
            base_slug[:max_length - len(suffix)]
            + suffix
        )

        counter += 1

    return slug