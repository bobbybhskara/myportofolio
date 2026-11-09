(() => {
    "use strict";

    const app = document.getElementById("experiences-app");
    if (!app) return;

    const DUMMY_UUID = "00000000-0000-0000-0000-000000000000";
    const SEARCH_DEBOUNCE_DELAY = 300;
    const EXPERIENCE_FIELDS = [
        "title", "description", "category", "started_at", "ended_at", "thumbnail",
    ];
    const config = {
        experiencesEndpoint: app.dataset.experiencesEndpoint,
        detailUrlTemplate: app.dataset.detailUrlTemplate,
        starUrlTemplate: app.dataset.starUrlTemplate,
        deleteUrlTemplate: app.dataset.deleteUrlTemplate,
        loginUrl: app.dataset.loginUrl,
        csrfToken: app.dataset.csrfToken,
        isAuthenticated: app.dataset.isAuthenticated === "true",
        isSuperuser: app.dataset.isSuperuser === "true",
        canEdit: app.dataset.canEdit === "true",
    };

    const loadingState = document.getElementById("experiences-loading");
    const errorState = document.getElementById("experiences-error");
    const emptyState = document.getElementById("experiences-empty");
    const gridContainer = document.getElementById("experiences-grid");
    const searchForm = document.getElementById("experience-search-form");
    const searchInput = document.getElementById("experience-search-input");
    const experienceForm = document.getElementById("experience-form");
    const editModal = document.getElementById("edit-experience-modal");
    const editForm = document.getElementById("experience-edit-form");
    const editLoading = document.getElementById("experience-edit-loading");
    const editError = document.getElementById("experience-edit-error");

    let experiencesAbortController;
    let experienceDetailAbortController;
    let isSavingExperience = false;
    let searchDebounceTimer;

    function escapeHtml(value) {
        return String(value ?? "")
            .replaceAll("&", "&amp;")
            .replaceAll("<", "&lt;")
            .replaceAll(">", "&gt;")
            .replaceAll('"', "&quot;")
            .replaceAll("'", "&#39;");
    }

    function experienceUrl(template, experienceId) {
        return template.replace(DUMMY_UUID, encodeURIComponent(experienceId));
    }

    function formatExperienceDate(dateValue) {
        const date = new Date(`${dateValue}T00:00:00`);
        if (Number.isNaN(date.getTime())) return String(dateValue ?? "");

        return new Intl.DateTimeFormat("en-US", {
            month: "short",
            year: "numeric",
        }).format(date);
    }

    function getCookie(name) {
        const cookies = document.cookie ? document.cookie.split(";") : [];

        for (const item of cookies) {
            const cookie = item.trim();
            if (cookie.startsWith(`${name}=`)) {
                return decodeURIComponent(cookie.substring(name.length + 1));
            }
        }
        return null;
    }

    function displayPageSection({
        showLoading = false,
        showError = false,
        showEmpty = false,
        showGrid = false,
    }) {
        loadingState.classList.toggle("hide", !showLoading);
        errorState.classList.toggle("hide", !showError);
        emptyState.classList.toggle("hide", !showEmpty);
        gridContainer.classList.toggle("hide", !showGrid);
    }

    function closeExperienceModal() {
        const modal = document.getElementById("add-experience-modal");
        if (modal?.matches(":popover-open")) modal.hidePopover();
    }

    function buildStarControl(experience, experienceId) {
        if (!config.isAuthenticated) {
            return `
                <a href="${escapeHtml(config.loginUrl)}" class="button button-star" title="Log in to star this experience">
                    <span aria-hidden="true">★</span>
                    Login to star
                    <span class="star-count">${experience.star_count}</span>
                </a>
            `;
        }

        const starredClass = experience.is_starred ? " is-starred" : "";
        const starText = experience.is_starred ? "Unstar" : "Star";
        const starTitle = experience.is_starred
            ? "Remove your star"
            : "Star this experience";

        return `
            <button type="button" class="button button-star${starredClass}"
                    data-action="star" data-id="${escapeHtml(experienceId)}" title="${starTitle}">
                <span aria-hidden="true">★</span>
                ${starText}
                <span class="star-count">${experience.star_count}</span>
            </button>
        `;
    }

    function buildExperienceCardElement(experience) {
        const experienceId = experience.id;
        const articleElement = document.createElement("article");
        articleElement.className = "experience-card";

        const imageHtml = experience.thumbnail
            ? `<img class="experience-image" src="${escapeHtml(experience.thumbnail)}" alt="Thumbnail for ${escapeHtml(experience.title)}">`
            : "";
        const status = experience.is_ongoing ? "Ongoing" : "Past";
        const dateRange = `${formatExperienceDate(experience.started_at)} – ${
            experience.is_ongoing
                ? "Present"
                : formatExperienceDate(experience.ended_at)
        }`;
        const editHtml = config.canEdit
            ? `
                <button type="button" class="button button-secondary"
                        data-action="edit" data-id="${escapeHtml(experienceId)}"
                        aria-haspopup="dialog" aria-controls="edit-experience-modal">
                    Edit
                </button>
            `
            : "";
        const deleteHtml = config.isSuperuser
            ? `
                <button type="button" class="button button-danger"
                        data-action="delete" data-id="${escapeHtml(experienceId)}">Delete</button>
            `
            : "";
        const actionsHtml = editHtml || deleteHtml
            ? `<div class="experience-actions">${editHtml}${deleteHtml}</div>`
            : "";

        articleElement.innerHTML = `
            ${imageHtml}
            <span class="experience-category">${escapeHtml(experience.category_label)}</span>
            <h2>${escapeHtml(experience.title)}</h2>
            <p class="experience-description">${escapeHtml(experience.description)}</p>
            <p class="experience-period">${escapeHtml(dateRange)}</p>
            <p class="experience-status">${status}</p>
            ${buildStarControl(experience, experienceId)}
            ${actionsHtml}
        `;

        return articleElement;
    }

    async function fetchExperiences(searchQuery = "") {
        if (experiencesAbortController) experiencesAbortController.abort();
        experiencesAbortController = new AbortController();

        try {
            displayPageSection({ showLoading: true });
            const url = new URL(
                config.experiencesEndpoint,
                window.location.origin,
            );
            if (searchQuery) url.searchParams.set("q", searchQuery);

            const response = await fetch(url, {
                headers: { Accept: "application/json" },
                signal: experiencesAbortController.signal,
            });
            if (!response.ok) throw new Error(`HTTP ${response.status}`);

            const experienceData = await response.json();
            gridContainer.replaceChildren();

            if (experienceData.length === 0) {
                displayPageSection({ showEmpty: true });
                return;
            }

            experienceData.forEach((experience) => {
                gridContainer.appendChild(buildExperienceCardElement(experience));
            });
            displayPageSection({ showGrid: true });
        } catch (error) {
            if (error.name === "AbortError") return;
            console.error("Error loading experiences:", error);
            displayPageSection({ showError: true });
        }
    }

    function apiErrorMessage(data, status) {
        const messages = Object.values(data).flat().filter(
            (value) => typeof value === "string",
        );
        return messages.join(" ") || `Request failed (HTTP ${status}).`;
    }

    async function openExperienceEditor(experienceId) {
        if (!config.canEdit || !editModal || !editForm) return;
        if (isSavingExperience) {
            showToast("Saving experience", "Please wait for the current save to finish.");
            return;
        }

        experienceDetailAbortController?.abort();
        const controller = new AbortController();
        experienceDetailAbortController = controller;

        editForm.reset();
        editForm.hidden = true;
        delete editForm.dataset.experienceId;
        editLoading.hidden = false;
        editError.hidden = true;
        editError.textContent = "";
        editModal.setAttribute("aria-busy", "true");
        if (!editModal.matches(":popover-open")) editModal.showPopover();

        try {
            const response = await fetch(
                experienceUrl(config.detailUrlTemplate, experienceId),
                {
                    headers: { Accept: "application/json" },
                    signal: controller.signal,
                },
            );
            const data = await response.json().catch(() => ({}));
            if (!response.ok) {
                throw new Error(apiErrorMessage(data, response.status));
            }
            if (controller.signal.aborted) return;

            for (const name of EXPERIENCE_FIELDS) {
                editForm.elements.namedItem(name).value = data[name] ?? "";
            }
            editForm.dataset.experienceId = experienceId;
            editForm.hidden = false;
            editForm.elements.namedItem("title").focus();
        } catch (error) {
            if (controller.signal.aborted) return;
            editError.textContent = `Unable to load this experience. ${error.message}`;
            editError.hidden = false;
        } finally {
            if (!controller.signal.aborted) {
                editLoading.hidden = true;
                editModal.removeAttribute("aria-busy");
            }
        }
    }

    editModal?.addEventListener("toggle", (event) => {
        if (event.newState === "closed") {
            experienceDetailAbortController?.abort();
            editModal.removeAttribute("aria-busy");
        }
    });

    async function writeExperience(url, method, payload) {
        const response = await fetch(url, {
            method,
            headers: {
                Accept: "application/json",
                "Content-Type": "application/json",
                "X-CSRFToken": getCookie("csrftoken") || config.csrfToken,
            },
            body: payload === undefined ? undefined : JSON.stringify(payload),
        });
        if (response.status === 204 && response.ok) return null;

        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
            throw new Error(apiErrorMessage(data, response.status));
        }
        return data;
    }

    async function addExperience(event) {
        event.preventDefault();
        const submitButton = experienceForm.querySelector(
            'button[type="submit"]',
        );
        submitButton.disabled = true;

        try {
            const fields = new FormData(experienceForm);
            const payload = Object.fromEntries(
                EXPERIENCE_FIELDS.map((name) => [name, fields.get(name)]),
            );
            await writeExperience(config.experiencesEndpoint, "POST", payload);

            experienceForm.reset();
            closeExperienceModal();
            showToast("Success", "Experience created.", "success");
            await fetchExperiences(searchInput.value.trim());
        } catch (error) {
            console.error("Error adding experience:", error);
            showToast("Failed to add experience", error.message, "error");
        } finally {
            submitButton.disabled = false;
        }
    }

    async function saveExperience(event) {
        event.preventDefault();
        const experienceId = editForm.dataset.experienceId;
        if (!config.canEdit || !experienceId || editForm.hidden || isSavingExperience) return;

        const fields = new FormData(editForm);
        const payload = Object.fromEntries(
            EXPERIENCE_FIELDS.map((name) => [name, fields.get(name)]),
        );
        const submitButton = editForm.querySelector('button[type="submit"]');
        const submitLabel = submitButton.textContent;
        isSavingExperience = true;
        submitButton.disabled = true;
        submitButton.textContent = "Saving...";
        editForm.setAttribute("aria-busy", "true");

        try {
            await writeExperience(
                experienceUrl(config.detailUrlTemplate, experienceId),
                "PATCH",
                payload,
            );

            if (editModal.matches(":popover-open")) editModal.hidePopover();
            editForm.reset();
            delete editForm.dataset.experienceId;
            showToast("Success", "Experience updated.", "success");
            await fetchExperiences(searchInput.value.trim());
        } catch (error) {
            showToast("Failed to update experience", error.message, "error");
        } finally {
            isSavingExperience = false;
            submitButton.disabled = false;
            submitButton.textContent = submitLabel;
            editForm.removeAttribute("aria-busy");
        }
    }

    gridContainer.addEventListener("click", async (event) => {
        const button = event.target.closest("button[data-action]");
        if (!button || button.disabled) return;

        const action = button.dataset.action;
        if (action === "edit") {
            await openExperienceEditor(button.dataset.id);
            return;
        }
        if (action === "delete" && !window.confirm("Delete this experience?")) {
            return;
        }

        button.disabled = true;
        try {
            const template = action === "star"
                ? config.starUrlTemplate
                : config.deleteUrlTemplate;
            await writeExperience(
                experienceUrl(template, button.dataset.id),
                action === "star" ? "POST" : "DELETE",
            );
            showToast(
                "Success",
                action === "star" ? "Star updated." : "Experience deleted.",
                "success",
            );
            await fetchExperiences(searchInput.value.trim());
        } catch (error) {
            showToast("Request failed", error.message, "error");
        } finally {
            button.disabled = false;
        }
    });

    function searchExperiences() {
        const searchQuery = searchInput.value.trim();
        const browserUrl = new URL(window.location.href);

        if (searchQuery) {
            browserUrl.searchParams.set("q", searchQuery);
        } else {
            browserUrl.searchParams.delete("q");
        }
        window.history.replaceState({}, "", browserUrl);
        fetchExperiences(searchQuery);
    }

    searchInput.addEventListener("input", () => {
        clearTimeout(searchDebounceTimer);
        searchDebounceTimer = setTimeout(
            searchExperiences,
            SEARCH_DEBOUNCE_DELAY,
        );
    });

    searchForm.addEventListener("submit", (event) => {
        event.preventDefault();
        clearTimeout(searchDebounceTimer);
        searchExperiences();
    });

    if (experienceForm) {
        experienceForm.addEventListener("submit", addExperience);
    }
    editForm?.addEventListener("submit", saveExperience);

    fetchExperiences(searchInput.value.trim());
})();
