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

    def experience_state(self):
        return {
            "experiences": list(Experience.objects.order_by("id").values()),
            "stars": list(
                Experience.starred_by.through.objects.order_by("id").values()
            ),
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
        self.client.force_authenticate(user=self.owner)
        requests = [
            ("get", missing_url, None, status.HTTP_404_NOT_FOUND),
            ("put", missing_url, self.payload, status.HTTP_404_NOT_FOUND),
            ("patch", missing_url, {"title": "Missing"}, status.HTTP_404_NOT_FOUND),
            ("delete", missing_url, None, status.HTTP_404_NOT_FOUND),
            (
                "post",
                reverse("api:experience-star", args=[uuid.uuid4()]),
                None,
                status.HTTP_404_NOT_FOUND,
            ),
            ("delete", self.list_url, None, status.HTTP_405_METHOD_NOT_ALLOWED),
            ("get", self.star_url, None, status.HTTP_405_METHOD_NOT_ALLOWED),
        ]
        for method, url, data, expected_status in requests:
            with self.subTest(method=method, url=url):
                before = self.experience_state()
                response = getattr(self.client, method)(url, data, format="json")
                self.assertEqual(response.status_code, expected_status)
                self.assertEqual(self.experience_state(), before)

    def test_guest_and_regular_user_cannot_manage(self):
        self.experience.starred_by.add(self.owner)
        for user in (None, self.regular_user):
            self.client.force_authenticate(user=user)
            for method, url, data in [
                ("post", self.list_url, self.payload),
                ("put", self.detail_url, self.payload),
                ("patch", self.detail_url, {"title": "Changed"}),
                ("delete", self.detail_url, None),
            ]:
                with self.subTest(user=user, method=method):
                    before = self.experience_state()
                    response = getattr(self.client, method)(url, data, format="json")
                    self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
                    self.assertEqual(self.experience_state(), before)

    def test_editor_can_patch_and_put(self):
        self.client.force_authenticate(user=self.editor)
        response = self.client.patch(
            self.detail_url, {"title": "Edited Research"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["title"], "Edited Research")
        self.experience.refresh_from_db()
        self.assertEqual(self.experience.title, "Edited Research")
        self.assertEqual(self.experience.description, "Studied platform engineering.")

        response = self.client.put(self.detail_url, self.payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.experience.refresh_from_db()
        self.assertEqual(self.experience.title, self.payload["title"])
        self.assertEqual(self.experience.description, self.payload["description"])
        self.assertEqual(self.experience.category, self.payload["category"])
        self.assertEqual(
            self.experience.started_at.isoformat(), self.payload["started_at"]
        )
        self.assertIsNone(self.experience.ended_at)
        self.assertEqual(Experience.objects.count(), 1)

    def test_editor_cannot_create_or_delete(self):
        self.client.force_authenticate(user=self.editor)
        self.experience.starred_by.add(self.regular_user)
        for method, url, data in [
            ("post", self.list_url, self.payload),
            ("delete", self.detail_url, None),
        ]:
            with self.subTest(method=method):
                before = self.experience_state()
                response = getattr(self.client, method)(url, data, format="json")
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
                self.assertEqual(self.experience_state(), before)

    def test_staff_without_permission_cannot_update(self):
        self.regular_user.is_staff = True
        self.regular_user.save()
        self.client.force_authenticate(user=self.regular_user)
        before = self.experience_state()
        response = self.client.patch(
            self.detail_url, {"title": "Changed"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.experience_state(), before)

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
        self.assertEqual(self.experience.title, "Updated Research")
        self.assertEqual(self.experience.description, "Studied platform engineering.")

        before = self.experience_state()
        incomplete = self.client.put(
            self.detail_url, {"title": "Incomplete"}, format="json"
        )
        self.assertEqual(incomplete.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("description", incomplete.data)
        self.assertEqual(self.experience_state(), before)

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
        invalid_inputs = [
            ({"title": "   "}, "title"),
            ({"title": "<b></b>"}, "title"),
            ({"description": "   "}, "description"),
            ({"description": "<p></p>"}, "description"),
            ({"category": "invalid"}, "category"),
            ({"thumbnail": "javascript:alert(1)"}, "thumbnail"),
            ({"ended_at": "2024-12-31"}, "ended_at"),
            ({"ended_at": "not-a-date"}, "ended_at"),
        ]
        for method, url in [
            ("post", self.list_url),
            ("put", self.detail_url),
            ("patch", self.detail_url),
        ]:
            for changes, field in invalid_inputs:
                with self.subTest(method=method, changes=changes):
                    before = self.experience_state()
                    payload = (
                        changes if method == "patch" else {**self.payload, **changes}
                    )
                    response = getattr(self.client, method)(url, payload, format="json")
                    self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                    self.assertIn(field, response.data)
                    self.assertEqual(self.experience_state(), before)

        self.experience.ended_at = "2025-05-01"
        self.experience.save()
        before = self.experience_state()
        response = self.client.patch(
            self.detail_url, {"started_at": "2025-06-01"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("ended_at", response.data)
        self.assertEqual(self.experience_state(), before)

    def test_text_is_cleaned_before_saving(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.post(
            self.list_url,
            {
                **self.payload,
                "title": "  <b>Research & Design</b>  ",
                "description": " <p>Helped a community.</p> ",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        created = Experience.objects.get(pk=response.data["id"])
        self.assertEqual(created.title, "Research & Design")
        self.assertEqual(created.description, "Helped a community.")
        self.assertEqual(response.data["title"], created.title)

        self.client.force_authenticate(user=self.editor)
        response = self.client.patch(
            self.detail_url,
            {"title": " <i>Edited Research</i> ", "description": " <p>Updated.</p> "},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.experience.refresh_from_db()
        self.assertEqual(self.experience.title, "Edited Research")
        self.assertEqual(self.experience.description, "Updated.")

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

        self.experience.starred_by.add(self.owner)
        before = self.experience_state()
        self.client.force_authenticate(user=self.editor)
        response = self.client.patch(
            self.detail_url,
            {
                "id": str(uuid.uuid4()),
                "star_count": 99,
                "is_starred": True,
                "is_ongoing": False,
                "category_label": "Forged label",
                "starred_by": [self.editor.pk],
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(self.experience_state(), before)
        self.assertEqual(response.data["id"], str(self.experience.id))
        self.assertEqual(response.data["star_count"], 1)
        self.assertFalse(response.data["is_starred"])
        self.assertTrue(response.data["is_ongoing"])
        self.assertEqual(response.data["category_label"], "Research")

    def test_star_requires_login_and_toggles(self):
        before = self.experience_state()
        self.assertEqual(
            self.client.post(self.star_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(self.experience_state(), before)
        for user in (self.regular_user, self.editor, self.owner):
            with self.subTest(user=user.username):
                other = self.owner if user != self.owner else self.regular_user
                self.client.force_authenticate(user=user)
                response = self.client.post(
                    self.star_url,
                    {"user": other.pk, "user_id": other.pk, "starred_by": [other.pk]},
                    format="json",
                )
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertTrue(response.data["is_starred"])
                self.assertEqual(response.data["star_count"], 1)
                self.assertEqual(list(self.experience.starred_by.all()), [user])

                response = self.client.post(self.star_url)
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertFalse(response.data["is_starred"])
                self.assertEqual(response.data["star_count"], 0)
                self.assertFalse(self.experience.starred_by.exists())

    def test_star_status_and_public_fields_for_each_role(self):
        self.experience.starred_by.add(self.owner)
        public_fields = {
            "id", "title", "description", "category", "category_label", "thumbnail",
            "started_at", "ended_at", "is_ongoing", "star_count", "is_starred",
        }
        for user in (None, self.regular_user, self.editor, self.owner):
            self.client.force_authenticate(user=user)
            for url in (self.list_url, self.detail_url):
                with self.subTest(user=user, url=url):
                    response = self.client.get(url)
                    self.assertEqual(response.status_code, status.HTTP_200_OK)
                    item = response.data[0] if url == self.list_url else response.data
                    self.assertEqual(set(item), public_fields)
                    self.assertEqual(item["star_count"], 1)
                    self.assertEqual(item["is_starred"], user == self.owner)

    def test_session_create_requires_csrf(self):
        client = APIClient(enforce_csrf_checks=True)
        self.assertTrue(client.login(username="owner", password="test-password"))
        page = client.get(self.list_url, HTTP_ACCEPT="text/html")
        self.assertEqual(page.status_code, status.HTTP_200_OK)
        token = client.cookies["csrftoken"].value
        for headers in ({}, {"HTTP_X_CSRFTOKEN": "x" * 32}):
            with self.subTest(headers=headers):
                before = self.experience_state()
                rejected = client.post(
                    self.list_url, self.payload, format="json", **headers
                )
                self.assertEqual(rejected.status_code, status.HTTP_403_FORBIDDEN)
                self.assertEqual(self.experience_state(), before)
        accepted = client.post(
            self.list_url,
            self.payload,
            format="json",
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(accepted.status_code, status.HTTP_201_CREATED)
        self.assertTrue(Experience.objects.filter(pk=accepted.data["id"]).exists())

    def test_session_patch_requires_csrf_for_editor_and_owner(self):
        for user in (self.editor, self.owner):
            with self.subTest(user=user.username):
                client = APIClient(enforce_csrf_checks=True)
                self.assertTrue(
                    client.login(username=user.username, password="test-password")
                )
                self.assertEqual(
                    client.get(reverse("main:show_experience")).status_code, 200
                )
                token = client.cookies["csrftoken"].value
                payload = {"title": f"Saved by {user.username}"}
                for headers in ({}, {"HTTP_X_CSRFTOKEN": "x" * 32}):
                    before = self.experience_state()
                    rejected = client.patch(
                        self.detail_url, payload, format="json", **headers
                    )
                    self.assertEqual(rejected.status_code, status.HTTP_403_FORBIDDEN)
                    self.assertEqual(self.experience_state(), before)

                accepted = client.patch(
                    self.detail_url, payload, format="json", HTTP_X_CSRFTOKEN=token
                )
                self.assertEqual(accepted.status_code, status.HTTP_200_OK)
                self.experience.refresh_from_db()
                self.assertEqual(self.experience.title, payload["title"])

    def test_session_star_requires_csrf_for_regular_user(self):
        client = APIClient(enforce_csrf_checks=True)
        self.assertTrue(client.login(username="regular", password="test-password"))
        self.assertEqual(client.get(reverse("main:show_experience")).status_code, 200)
        token = client.cookies["csrftoken"].value
        for headers in ({}, {"HTTP_X_CSRFTOKEN": "x" * 32}):
            with self.subTest(headers=headers):
                before = self.experience_state()
                rejected = client.post(self.star_url, **headers)
                self.assertEqual(rejected.status_code, status.HTTP_403_FORBIDDEN)
                self.assertEqual(self.experience_state(), before)

        accepted = client.post(self.star_url, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(accepted.status_code, status.HTTP_200_OK)
        self.assertTrue(accepted.data["is_starred"])
        self.assertEqual(list(self.experience.starred_by.all()), [self.regular_user])

    def test_session_delete_requires_csrf(self):
        client = APIClient(enforce_csrf_checks=True)
        self.assertTrue(client.login(username="owner", password="test-password"))
        self.assertEqual(client.get(reverse("main:show_experience")).status_code, 200)
        token = client.cookies["csrftoken"].value
        self.experience.starred_by.add(self.regular_user)
        for headers in ({}, {"HTTP_X_CSRFTOKEN": "x" * 32}):
            with self.subTest(headers=headers):
                before = self.experience_state()
                rejected = client.delete(self.detail_url, **headers)
                self.assertEqual(rejected.status_code, status.HTTP_403_FORBIDDEN)
                self.assertEqual(self.experience_state(), before)

        accepted = client.delete(self.detail_url, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(accepted.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(accepted.content, b"")
        self.assertFalse(Experience.objects.filter(pk=self.experience.pk).exists())
        self.assertFalse(Experience.starred_by.through.objects.exists())

    def test_legacy_experience_views_keep_same_write_permissions(self):
        self.experience.starred_by.add(self.owner)
        for user in (None, self.regular_user, self.editor):
            client = APIClient()
            if user is not None:
                self.assertTrue(
                    client.login(username=user.username, password="test-password")
                )
            routes = [
                ("main:create_experience", []),
                ("main:create_experience_ajax", []),
                ("main:delete_experience", [self.experience.id]),
            ]
            if user != self.editor:
                routes.append(("main:update_experience", [self.experience.id]))

            for name, args in routes:
                with self.subTest(user=user, name=name):
                    url = reverse(name, args=args)
                    before = self.experience_state()
                    response = client.post(url, self.payload)
                    if user is None and name != "main:create_experience_ajax":
                        self.assertRedirects(
                            response,
                            f"{reverse('main:login')}?next={url}",
                            fetch_redirect_response=False,
                        )
                    else:
                        self.assertEqual(
                            response.status_code, status.HTTP_403_FORBIDDEN
                        )
                    self.assertEqual(self.experience_state(), before)
