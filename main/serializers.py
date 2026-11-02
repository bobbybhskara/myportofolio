import re

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import URLValidator
from django.utils.html import strip_tags
from rest_framework import serializers

from main.models import Project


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
