(() => {
    "use strict";

    const app = document.getElementById("projects-app");
    if (!app) return;

    const DUMMY_UUID = "00000000-0000-0000-0000-000000000000";
    const SEARCH_DEBOUNCE_DELAY = 300;
    const PROJECT_FIELDS = [
        "title", "role", "description", "thumbnail",
        "primary_link_label", "primary_link_url",
        "secondary_link_label", "secondary_link_url",
        "third_link_label", "third_link_url", "note", "display_order",
    ];
    const config = {
        projectsEndpoint: app.dataset.projectsEndpoint,
        starUrlTemplate: app.dataset.starUrlTemplate,
        editUrlTemplate: app.dataset.editUrlTemplate,
        deleteUrlTemplate: app.dataset.deleteUrlTemplate,
        loginUrl: app.dataset.loginUrl,
        csrfToken: app.dataset.csrfToken,
        isAuthenticated: app.dataset.isAuthenticated === "true",
        isSuperuser: app.dataset.isSuperuser === "true",
        canEdit: app.dataset.canEdit === "true",
    };

    const loadingState = document.getElementById("projects-loading");
    const errorState = document.getElementById("projects-error");
    const emptyState = document.getElementById("projects-empty");
    const gridContainer = document.getElementById("projects-grid");
    const searchForm = document.getElementById("project-search-form");
    const searchInput = document.getElementById("search-input");
    const projectForm = document.getElementById("project-form");

    let projectsAbortController;
    let searchDebounceTimer;

    function escapeHtml(value) {
        return String(value ?? "")
            .replaceAll("&", "&amp;")
            .replaceAll("<", "&lt;")
            .replaceAll(">", "&gt;")
            .replaceAll('"', "&quot;")
            .replaceAll("'", "&#39;");
    }

    function projectUrl(template, projectId) {
        return template.replace(DUMMY_UUID, encodeURIComponent(projectId));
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

    function closeProjectModal() {
        const modal = document.getElementById("add-project-modal");
        if (modal?.matches(":popover-open")) modal.hidePopover();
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

    function buildLink(url, label) {
        if (!url) return "";

        return `
            <a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">
                ${escapeHtml(label || "View")}
            </a>
        `;
    }

    function buildStarControl(project, projectId) {
        if (!config.isAuthenticated) {
            return `
                <a href="${escapeHtml(config.loginUrl)}" class="button button-star" title="Log in to star this project">
                    <span aria-hidden="true">★</span>
                    Login to star
                    <span class="star-count">${project.star_count}</span>
                </a>
            `;
        }

        const starredClass = project.is_starred ? " is-starred" : "";
        const starText = project.is_starred ? "Unstar" : "Star";
        const starTitle = project.is_starred
            ? "Remove your star"
            : "Star this project";

        return `
            <button type="button" class="button button-star${starredClass}"
                    data-action="star" data-id="${escapeHtml(projectId)}" title="${starTitle}">
                <span aria-hidden="true">★</span>
                ${starText}
                <span class="star-count">${project.star_count}</span>
            </button>
        `;
    }

    function buildProjectCardElement(project) {
        const projectId = project.id;
        const articleElement = document.createElement("article");
        articleElement.className = "project-card";
        articleElement.tabIndex = 0;

        const imageHtml = project.thumbnail
            ? `<img class="project-image" src="${escapeHtml(project.thumbnail)}" alt="Preview of ${escapeHtml(project.title)}">`
            : "";
        const noteHtml = project.note
            ? `<span>${escapeHtml(project.note)}</span>`
            : "";
        const editHtml = config.canEdit
            ? `<a href="${escapeHtml(projectUrl(config.editUrlTemplate, projectId))}">Edit</a>`
            : "";
        const deleteHtml = config.isSuperuser
            ? `
                <button type="button" class="project-delete-trigger"
                        data-action="delete" data-id="${escapeHtml(projectId)}">Delete</button>
            `
            : "";

        articleElement.innerHTML = `
            <div class="project-media">
                ${imageHtml}
                <div class="project-overlay">
                    <h2>${escapeHtml(project.title)}</h2>
                    <p class="project-role">${escapeHtml(project.role)}</p>
                    <p class="project-description">${escapeHtml(project.description)}</p>
                    <div class="project-links">
                        ${buildLink(project.primary_link_url, project.primary_link_label)}
                        ${buildLink(project.secondary_link_url, project.secondary_link_label)}
                        ${buildLink(project.third_link_url, project.third_link_label)}
                        ${noteHtml}
                        ${buildStarControl(project, projectId)}
                        ${editHtml}
                        ${deleteHtml}
                    </div>
                </div>
            </div>
            <h2 class="project-mobile-title">${escapeHtml(project.title)}</h2>
        `;

        return articleElement;
    }

    async function fetchProjects(searchQuery = "") {
        if (projectsAbortController) projectsAbortController.abort();
        projectsAbortController = new AbortController();

        try {
            displayPageSection({ showLoading: true });
            const url = new URL(config.projectsEndpoint, window.location.origin);
            if (searchQuery) url.searchParams.set("title", searchQuery);

            const response = await fetch(url, {
                headers: { Accept: "application/json" },
                signal: projectsAbortController.signal,
            });
            if (!response.ok) throw new Error(`HTTP ${response.status}`);

            const projectData = await response.json();
            gridContainer.replaceChildren();

            if (projectData.length === 0) {
                displayPageSection({ showEmpty: true });
                return;
            }

            projectData.forEach((project) => {
                gridContainer.appendChild(buildProjectCardElement(project));
            });
            displayPageSection({ showGrid: true });
        } catch (error) {
            if (error.name === "AbortError") return;
            console.error("Error loading projects:", error);
            displayPageSection({ showError: true });
        }
    }

    function apiErrorMessage(data, status) {
        const messages = Object.values(data).flat().filter(
            (value) => typeof value === "string",
        );
        return messages.join(" ") || `Request failed (HTTP ${status}).`;
    }

    async function writeProject(url, method, payload) {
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

    async function addProject(event) {
        event.preventDefault();
        const submitButton = projectForm.querySelector('button[type="submit"]');
        submitButton.disabled = true;

        try {
            const fields = new FormData(projectForm);
            const payload = Object.fromEntries(
                PROJECT_FIELDS.map((name) => [name, fields.get(name)]),
            );
            await writeProject(config.projectsEndpoint, "POST", payload);

            projectForm.reset();
            closeProjectModal();
            showToast("Success", "Project created.", "success");
            await fetchProjects(searchInput.value.trim());
        } catch (error) {
            console.error("Error adding project:", error);
            showToast("Failed to add project", error.message, "error");
        } finally {
            submitButton.disabled = false;
        }
    }

    gridContainer.addEventListener("click", async (event) => {
        const button = event.target.closest("button[data-action]");
        if (!button || button.disabled) return;

        const action = button.dataset.action;
        if (action === "delete" && !window.confirm("Delete this project?")) {
            return;
        }

        button.disabled = true;
        try {
            const template = action === "star"
                ? config.starUrlTemplate
                : config.deleteUrlTemplate;
            await writeProject(
                projectUrl(template, button.dataset.id),
                action === "star" ? "POST" : "DELETE",
            );
            showToast(
                "Success",
                action === "star" ? "Star updated." : "Project deleted.",
                "success",
            );
            await fetchProjects(searchInput.value.trim());
        } catch (error) {
            showToast("Request failed", error.message, "error");
        } finally {
            button.disabled = false;
        }
    });

    function searchProjects() {
        const searchQuery = searchInput.value.trim();
        const browserUrl = new URL(window.location.href);

        if (searchQuery) {
            browserUrl.searchParams.set("title", searchQuery);
        } else {
            browserUrl.searchParams.delete("title");
        }
        window.history.replaceState({}, "", browserUrl);
        fetchProjects(searchQuery);
    }

    searchInput.addEventListener("input", () => {
        clearTimeout(searchDebounceTimer);
        searchDebounceTimer = setTimeout(searchProjects, SEARCH_DEBOUNCE_DELAY);
    });

    searchForm.addEventListener("submit", (event) => {
        event.preventDefault();
        clearTimeout(searchDebounceTimer);
        searchProjects();
    });

    if (projectForm) {
        projectForm.addEventListener("submit", addProject);
    }

    fetchProjects(searchInput.value.trim());
})();
