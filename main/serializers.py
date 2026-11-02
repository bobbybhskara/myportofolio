import re

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import URLValidator
from django.utils.html import strip_tags
from rest_framework import serializers

from main.models import Experience, Project


class NullableDateField(serializers.DateField):
    def to_internal_value(self, value):
        if value == "":
            return None
        return super().to_internal_value(value)


class ProjectSerializer(serializers.ModelSerializer):
    star_count = serializers.SerializerMethodField()
    is_starred = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = [
            "id",
            "title",
            "role",
            "description",
            "thumbnail",
            "primary_link_label",
            "primary_link_url",
            "secondary_link_label",
            "secondary_link_url",
            "third_link_label",
            "third_link_url",
            "note",
            "display_order",
            "star_count",
            "is_starred",
        ]
        read_only_fields = ["id"]

    @staticmethod
    def _clean_required_text(value, field_name):
        cleaned = strip_tags(value).strip()
        if not cleaned:
            raise serializers.ValidationError(
                f"Project {field_name} cannot contain only HTML tags."
            )
        return cleaned

    def validate_title(self, value):
        return self._clean_required_text(value, "title")

    def validate_role(self, value):
        return self._clean_required_text(value, "role")

    def validate_description(self, value):
        return self._clean_required_text(value, "description")

    def validate_thumbnail(self, value):
        thumbnail = strip_tags(value).strip()
        if not thumbnail:
            raise serializers.ValidationError("Thumbnail cannot be empty.")

        if thumbnail.startswith("/static/"):
            is_safe_static_path = re.fullmatch(
                r"/static/[A-Za-z0-9_./-]+", thumbnail
            )
            if is_safe_static_path and ".." not in thumbnail.split("/"):
                return thumbnail
            raise serializers.ValidationError("Enter a safe static image path.")

        try:
            URLValidator(schemes=["http", "https"])(thumbnail)
        except DjangoValidationError as exc:
            raise serializers.ValidationError("Enter a valid image URL.") from exc
        return thumbnail

    def validate_primary_link_label(self, value):
        return strip_tags(value).strip()

    def validate_secondary_link_label(self, value):
        return strip_tags(value).strip()

    def validate_third_link_label(self, value):
        return strip_tags(value).strip()

    def validate_note(self, value):
        return strip_tags(value).strip()

    def get_star_count(self, obj):
        return obj.starred_by.count()

    def get_is_starred(self, obj):
        request = self.context.get("request")
        if request is None or not request.user.is_authenticated:
            return False
        return any(user.pk == request.user.pk for user in obj.starred_by.all())


class ExperienceSerializer(serializers.ModelSerializer):
    category_label = serializers.CharField(source="get_category_display", read_only=True)
    ended_at = NullableDateField(allow_null=True, required=False)
    is_ongoing = serializers.BooleanField(read_only=True)
    star_count = serializers.SerializerMethodField()
    is_starred = serializers.SerializerMethodField()

    class Meta:
        model = Experience
        fields = [
            "id",
            "title",
            "description",
            "category",
            "category_label",
            "thumbnail",
            "started_at",
            "ended_at",
            "is_ongoing",
            "star_count",
            "is_starred",
        ]
        read_only_fields = ["id"]

    def validate_title(self, value):
        title = strip_tags(value).strip()
        if not title:
            raise serializers.ValidationError(
                "Experience title cannot contain only HTML tags."
            )
        return title

    def validate_description(self, value):
        description = strip_tags(value).strip()
        if not description:
            raise serializers.ValidationError(
                "Experience description cannot contain only HTML tags."
            )
        return description

    def validate_thumbnail(self, value):
        if not value:
            return value

        thumbnail = strip_tags(value).strip()
        try:
            URLValidator(schemes=["http", "https"])(thumbnail)
        except DjangoValidationError as exc:
            raise serializers.ValidationError("Enter a valid thumbnail URL.") from exc
        return thumbnail

    def validate(self, attrs):
        started_at = attrs.get(
            "started_at", getattr(self.instance, "started_at", None)
        )
        ended_at = attrs.get("ended_at", getattr(self.instance, "ended_at", None))
        if started_at and ended_at and ended_at < started_at:
            raise serializers.ValidationError(
                {"ended_at": "End date cannot be earlier than start date."}
            )
        return attrs

    def get_star_count(self, obj):
        return obj.starred_by.count()

    def get_is_starred(self, obj):
        request = self.context.get("request")
        if request is None or not request.user.is_authenticated:
            return False
        return any(user.pk == request.user.pk for user in obj.starred_by.all())
