"""Basic REST endpoints for posts, comments, categories and tags."""

from rest_framework import permissions, viewsets, status
from django.shortcuts import get_object_or_404

from django.db.models import Count, Q

from apps.blog.models import Category, Comment, Post, Tag
from apps.blog.permissions import (
    IsOwnerOrReadOnly,
    IsStaffOrReadOnly, 
    IsPostAuthorOrStaffDelete,
)
from apps.blog.serializers import (
    CategorySerializer,
    TagSerializer,
    PostDetailSerializer,
    PostListSerializer,
    PostWriteSerializer,
    CommentReadSerializer,
    CommentWriteSerializer,
)

from rest_framework.pagination import PageNumberPagination
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from django.db import transaction

from apps.blog.tasks import send_new_comment_email

from apps.blog.utils import generate_unique_slug

from django.core.cache import cache

CATEGORY_CACHE_KEY = "blog:categories"
TAG_CACHE_KEY = "blog:tags"
CACHE_TIMEOUT = 600

POSTS_PAGE_SIZE = 10

class CategoryViewSet(viewsets.ViewSet):
    permission_classes = [AllowAny]

    def list(self, request):
        data = cache.get(CATEGORY_CACHE_KEY)

        if data is None:
            categories = Category.objects.order_by("name")

            serializer = CategorySerializer(
                categories,
                many=True,
            )

            data = list(serializer.data)

            cache.set(
                CATEGORY_CACHE_KEY,
                data,
                CACHE_TIMEOUT,
            )

        return Response(data, status=status.HTTP_200_OK)


class TagViewSet(viewsets.ViewSet):
    permission_classes = [AllowAny]

    def list(self, request):
        data = cache.get(TAG_CACHE_KEY)

        if data is None:
            tags = Tag.objects.order_by("name")

            serializer = TagSerializer(
                tags,
                many=True,
            )

            data = list(serializer.data)

            cache.set(
                TAG_CACHE_KEY,
                data,
                CACHE_TIMEOUT,
            )

        return Response(data, status=status.HTTP_200_OK)


class PostPagination(PageNumberPagination):
    page_size = POSTS_PAGE_SIZE


class PostViewSet(viewsets.ViewSet):
    lookup_value_regex = r"\d+"

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [AllowAny()]

        if self.action == "comments":
            if self.request.method == "GET":
                return [AllowAny()]

            return [IsAuthenticated()]

        if self.action in ("partial_update", "destroy"):
            return [
                IsAuthenticated(),
                IsPostAuthorOrStaffDelete(),
            ]

        return [IsAuthenticated()]
    
    def get_queryset(self):
        return (
            Post.objects
            .select_related("author", "category")
            .prefetch_related("tags")
            .annotate(
                comments_count=Count("comments")
            )
        )

    def get_post_for_write(self, request, pk):
        posts = self.get_queryset().filter(
            Q(status=Post.Status.PUBLISHED)
            | Q(author=request.user)
        )

        post = get_object_or_404(posts, pk=pk)

        self.check_object_permissions(request, post)

        return post

    def list(self, request):
        posts = (
            self.get_queryset()
            .filter(status=Post.Status.PUBLISHED)
            .order_by("-created_at", "-id")
        )

        category = request.query_params.get("category")

        if category:
            posts = posts.filter(
                category__slug=category
            )

        paginator = PostPagination()

        page = paginator.paginate_queryset(
            posts,
            request,
            view=self,
        )

        serializer = PostListSerializer(
            page,
            many=True,
        )

        return paginator.get_paginated_response(
            serializer.data
        )

    def retrieve(self, request, pk=None):
        posts = self.get_queryset()

        if request.user.is_authenticated:
            posts = posts.filter(
                Q(status=Post.Status.PUBLISHED)
                | Q(author=request.user)
            )
        else:
            posts = posts.filter(
                status=Post.Status.PUBLISHED
            )

        post = get_object_or_404(posts, pk=pk)

        serializer = PostDetailSerializer(post)

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )

    def create(self, request):
        serializer = PostWriteSerializer(data=request.data)

        serializer.is_valid(raise_exception=True)

        title = serializer.validated_data["title"]
        slug = generate_unique_slug(title)

        post = serializer.save(
            author=request.user,
            slug=slug,
        )

        post = self.get_queryset().get(pk=post.pk)

        return Response(
            PostDetailSerializer(post).data,
            status=status.HTTP_201_CREATED,
        )

    def partial_update(self, request, pk=None):
        post = self.get_post_for_write(request, pk)

        serializer = PostWriteSerializer(
            post,
            data=request.data,
            partial=True,
        )

        serializer.is_valid(raise_exception=True)
        serializer.save()

        post = self.get_queryset().get(pk=post.pk)

        return Response(
            PostDetailSerializer(post).data,
            status=status.HTTP_200_OK,
        )

    def destroy(self, request, pk=None):
        post = self.get_post_for_write(request, pk)

        post.delete()

        return Response(
            status=status.HTTP_204_NO_CONTENT,
        )

    @action(
        detail=True,
        methods=["get", "post"],
        url_path="comments",
    )
    def comments(self, request, pk=None):
        post = get_object_or_404(
            Post,
            pk=pk,
            status=Post.Status.PUBLISHED,
        )

        if request.method == "GET":
            comments = (
                Comment.objects
                .filter(post=post)
                .select_related("author")
                .order_by("created_at", "id")
            )

            serializer = CommentReadSerializer(
                comments,
                many=True,
            )

            return Response(
                serializer.data,
                status=status.HTTP_200_OK,
            )

        serializer = CommentWriteSerializer(
            data=request.data,
        )

        serializer.is_valid(raise_exception=True)

        comment = serializer.save(
            author=request.user,
            post=post,
        )

        if comment.author_id != post.author_id:
            transaction.on_commit(
                lambda: send_new_comment_email.delay(comment.pk)
            )

        return Response(
            CommentReadSerializer(comment).data,
            status=status.HTTP_201_CREATED,
        )

