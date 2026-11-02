import uuid

from django.contrib.auth.models import Group, Permission, User
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from main.models import Experience


class ExperienceAPITest(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser(
            username="owner",
            password="test-password",
            email="owner@example.com",
        )
        self.regular_user = User.objects.create_user(
            username="regular", password="test-password"
        )
        self.editor = User.objects.create_user(
            username="editor", password="test-password"
        )
        editor_group = Group.objects.create(name="Editor")
        editor_group.permissions.add(
            Permission.objects.get(
                content_type__app_label="main", codename="change_experience"
            )
        )
        self.editor.groups.add(editor_group)

        self.experience = Experience.objects.create(
            title="Research Assistant",
            description="Studied platform engineering.",
            category="research",
            started_at="2025-01-01",
        )
        self.list_url = reverse("api:experience-list")
        self.detail_url = reverse(
            "api:experience-detail", args=[self.experience.id]
        )
        self.star_url = reverse("api:experience-star", args=[self.experience.id])
        self.payload = {
            "title": "Design Volunteer",
            "description": "Helped a community.",
            "category": "volunteer",
            "started_at": "2025-02-01",
            "ended_at": "",
            "thumbnail": "",
        }

    def test_public_list_detail_and_search(self):
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        item = response.data[0]
        self.assertEqual(item["id"], str(self.experience.id))
        self.assertEqual(item["category_label"], "Research")
        self.assertTrue(item["is_ongoing"])
        self.assertEqual(item["star_count"], 0)
        self.assertFalse(item["is_starred"])
        self.assertNotIn("starred_by", item)
        self.assertNotIn("email", item)
        self.assertEqual(
            self.client.get(self.detail_url).status_code, status.HTTP_200_OK
        )

        for query in ("ASSISTANT", "platform", "research"):
            with self.subTest(query=query):
                result = self.client.get(self.list_url, {"q": f"  {query}  "})
                self.assertEqual(len(result.data), 1)
        self.assertEqual(self.client.get(self.list_url, {"q": "missing"}).data, [])

    def test_missing_detail_and_wrong_method(self):
        missing_url = reverse("api:experience-detail", args=[uuid.uuid4()])
        self.assertEqual(
            self.client.get(missing_url).status_code, status.HTTP_404_NOT_FOUND
        )
        self.client.force_authenticate(user=self.owner)
        self.assertEqual(
            self.client.delete(self.list_url).status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        )
        self.assertEqual(
            self.client.get(self.star_url).status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        )

    def test_guest_and_regular_user_cannot_manage(self):
        for user in (None, self.regular_user):
            with self.subTest(user=user):
                self.client.force_authenticate(user=user)
                self.assertEqual(
                    self.client.post(self.list_url, self.payload, format="json").status_code,
                    status.HTTP_403_FORBIDDEN,
                )
                self.assertEqual(
                    self.client.patch(
                        self.detail_url, {"title": "Changed"}, format="json"
                    ).status_code,
                    status.HTTP_403_FORBIDDEN,
                )
                self.assertEqual(
                    self.client.delete(self.detail_url).status_code,
                    status.HTTP_403_FORBIDDEN,
                )
        self.experience.refresh_from_db()
        self.assertEqual(self.experience.title, "Research Assistant")
        self.assertEqual(Experience.objects.count(), 1)

    def test_editor_can_update_but_cannot_create_or_delete(self):
        self.client.force_authenticate(user=self.editor)
        self.assertEqual(
            self.client.post(self.list_url, self.payload, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        response = self.client.patch(
            self.detail_url, {"title": "Edited Research"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["title"], "Edited Research")
        self.assertEqual(
            self.client.delete(self.detail_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.experience.refresh_from_db()
        self.assertEqual(self.experience.title, "Edited Research")
        self.assertEqual(Experience.objects.count(), 1)

    def test_staff_without_permission_cannot_update(self):
        self.regular_user.is_staff = True
        self.regular_user.save()
        self.client.force_authenticate(user=self.regular_user)
        response = self.client.patch(
            self.detail_url, {"title": "Changed"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_owner_can_create_put_patch_and_delete(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.post(self.list_url, self.payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(response.data["is_ongoing"])
        created_id = response.data["id"]
        self.assertTrue(Experience.objects.filter(pk=created_id).exists())

        response = self.client.patch(
            self.detail_url, {"title": "Updated Research"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.experience.refresh_from_db()
        self.assertEqual(self.experience.description, "Studied platform engineering.")

        incomplete = self.client.put(
            self.detail_url, {"title": "Incomplete"}, format="json"
        )
        self.assertEqual(incomplete.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("description", incomplete.data)

        response = self.client.put(self.detail_url, self.payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.experience.refresh_from_db()
        self.assertEqual(self.experience.title, self.payload["title"])

        response = self.client.delete(self.detail_url)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(response.content, b"")
        self.assertFalse(Experience.objects.filter(pk=self.experience.id).exists())

    def test_validation_rejects_bad_input(self):
        self.client.force_authenticate(user=self.owner)
        for changes, field in [
            ({"title": "<b></b>"}, "title"),
            ({"description": "<p></p>"}, "description"),
            ({"category": "invalid"}, "category"),
            ({"thumbnail": "javascript:alert(1)"}, "thumbnail"),
            ({"ended_at": "2024-12-31"}, "ended_at"),
            ({"ended_at": "not-a-date"}, "ended_at"),
        ]:
            with self.subTest(changes=changes):
                response = self.client.post(
                    self.list_url, {**self.payload, **changes}, format="json"
                )
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn(field, response.data)
                self.assertEqual(Experience.objects.count(), 1)

        self.experience.ended_at = "2025-05-01"
        self.experience.save()
        response = self.client.patch(
            self.detail_url, {"started_at": "2025-06-01"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("ended_at", response.data)

    def test_computed_fields_and_star_relationship_are_read_only(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.post(
            self.list_url,
            {
                **self.payload,
                "id": str(self.experience.id),
                "star_count": 99,
                "is_starred": True,
                "is_ongoing": False,
                "starred_by": [self.regular_user.id],
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertNotEqual(response.data["id"], str(self.experience.id))
        self.assertEqual(response.data["star_count"], 0)
        self.assertFalse(response.data["is_starred"])
        self.assertTrue(response.data["is_ongoing"])
        self.assertFalse(
            Experience.objects.get(pk=response.data["id"]).starred_by.exists()
        )

    def test_star_requires_login_and_toggles(self):
        self.assertEqual(
            self.client.post(self.star_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.client.force_authenticate(user=self.regular_user)
        response = self.client.post(self.star_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["is_starred"])
        self.assertEqual(response.data["star_count"], 1)
        response = self.client.post(self.star_url)
        self.assertFalse(response.data["is_starred"])
        self.assertEqual(response.data["star_count"], 0)

    def test_session_write_requires_csrf(self):
        client = APIClient(enforce_csrf_checks=True)
        self.assertTrue(client.login(username="owner", password="test-password"))
        rejected = client.post(self.list_url, self.payload, format="json")
        self.assertEqual(rejected.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(Experience.objects.count(), 1)

        page = client.get(self.list_url, HTTP_ACCEPT="text/html")
        self.assertEqual(page.status_code, status.HTTP_200_OK)
        token = client.cookies["csrftoken"].value
        accepted = client.post(
            self.list_url,
            self.payload,
            format="json",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(accepted.status_code, status.HTTP_201_CREATED)
