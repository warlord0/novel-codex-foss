<script lang="ts">
  import { showNotification } from "../js/utils/notifications.ts";
  import type { Project } from "../types/index.js";
  import { getProjects, createProject, updateProject, deleteProject } from "../js/api/projects.ts";
  import ConfirmModal from "./ConfirmModal.svelte";
  import BookLoader from "./BookLoader.svelte";

  const {
    isOpen = false,
    onSave,
    onClose,
  }: {
    isOpen?: boolean;
    onSave: () => void;
    onClose: () => void;
  } = $props();

  let dialog: HTMLDialogElement;
  let projects = $state.raw<Project[]>([]);
  let isLoading = $state(false);
  let newProjectTitle = $state("");
  let editingProjectId = $state<number | null>(null);
  let editingTitle = $state("");

  let isConfirmOpen = $state(false);
  let projectToDelete = $state<Project | null>(null);

  $effect(() => {
    if (dialog) {
      if (isOpen) {
        dialog.showModal();
        loadProjects();
      } else {
        dialog.close();
      }
    }
  });

  async function loadProjects() {
    isLoading = true;
    try {
      projects = await getProjects();
    } catch (error) {
      console.error("Error loading projects:", error);
      showNotification("Failed to load projects", "error");
    } finally {
      isLoading = false;
    }
  }

  function close() {
    editingProjectId = null;
    onClose();
  }

  async function handleCreate() {
    const title = newProjectTitle.trim();
    if (!title) {
      showNotification("Project name cannot be empty", "error");
      return;
    }

    try {
      await createProject({ title });
      showNotification("Project created successfully", "success");
      newProjectTitle = "";
      await loadProjects();
      onSave();
    } catch (error) {
      console.error("Error creating project:", error);
      showNotification("Failed to create project", "error");
    }
  }

  function startEditing(project: Project) {
    editingProjectId = project.id;
    editingTitle = project.title;
  }

  function cancelEditing() {
    editingProjectId = null;
    editingTitle = "";
  }

  async function saveEdit(projectId: number) {
    const title = editingTitle.trim();
    if (!title) {
      showNotification("Project name cannot be empty", "error");
      return;
    }

    try {
      await updateProject(projectId, { title });
      showNotification("Project updated successfully", "success");
      editingProjectId = null;
      await loadProjects();
      onSave();
    } catch (error) {
      console.error("Error updating project:", error);
      showNotification("Failed to update project", "error");
    }
  }

  function confirmDelete(project: Project) {
    projectToDelete = project;
    isConfirmOpen = true;
  }

  async function executeDelete() {
    if (!projectToDelete) return;

    try {
      await deleteProject(projectToDelete.id);
      showNotification("Project deleted successfully", "success");
      await loadProjects();
      onSave();
    } catch (error) {
      console.error("Error deleting project:", error);
      showNotification("Failed to delete project", "error");
    } finally {
      isConfirmOpen = false;
      projectToDelete = null;
    }
  }

  function handleKeydown(event: KeyboardEvent, projectId: number) {
    if (event.key === "Enter") {
      saveEdit(projectId);
    } else if (event.key === "Escape") {
      cancelEditing();
    }
  }
</script>

<ConfirmModal
  isOpen={isConfirmOpen}
  title="Delete Project"
  message={`Are you sure you want to delete "${projectToDelete?.title}"? This will also remove the project assignment from all series within this project. This action cannot be undone.`}
  confirmText="Delete"
  confirmClass="btn-error"
  onConfirm={executeDelete}
  onCancel={() => {
    isConfirmOpen = false;
    projectToDelete = null;
  }}
/>

<dialog bind:this={dialog} class="modal" onclose={close}>
  <div class="modal-box w-11/12 max-w-2xl">
    <h3 class="font-bold text-lg mb-4">Manage Projects</h3>

    <!-- Project List -->
    <div class="space-y-2 mb-6 max-h-64 overflow-y-auto">
      {#if isLoading}
        <div class="flex justify-center py-8">
          <BookLoader size={40} />
        </div>
      {:else if projects.length === 0}
        <p class="text-base-content/60 text-center py-4">No projects yet. Create one below.</p>
      {:else}
        {#each projects as project (project.id)}
          <div class="flex items-center gap-2 p-2 rounded-lg bg-base-200">
            {#if editingProjectId === project.id}
              <input
                type="text"
                bind:value={editingTitle}
                onkeydown={(e) => handleKeydown(e, project.id)}
                class="input input-bordered flex-1"
              />
              <button
                class="btn btn-square btn-success"
                onclick={() => saveEdit(project.id)}
                title="Confirm"
              >
                <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M5 13l4 4L19 7"
                  />
                </svg>
              </button>
              <button class="btn btn-square btn-ghost" onclick={cancelEditing} title="Cancel">
                <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M6 18L18 6M6 6l12 12"
                  />
                </svg>
              </button>
            {:else}
              <span class="flex-1 font-medium">{project.title}</span>
              <button
                class="btn btn-square btn-ghost"
                onclick={() => startEditing(project)}
                title="Edit"
              >
                <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M15.232 5.232l3.536 3.536m-2.036-5.036a2.5 2.5 0 113.536 3.536L6.5 21.036H3v-3.572L16.732 3.732z"
                  />
                </svg>
              </button>
              <button
                class="btn btn-square btn-error btn-ghost"
                onclick={() => confirmDelete(project)}
                title="Delete"
              >
                <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"
                  />
                </svg>
              </button>
            {/if}
          </div>
        {/each}
      {/if}
    </div>

    <!-- Create New Project -->
    <div class="border-t border-base-300 pt-4">
      <h4 class="font-semibold mb-2">Create New Project</h4>
      <div class="flex gap-2">
        <input
          type="text"
          bind:value={newProjectTitle}
          placeholder="Project name"
          class="input input-bordered flex-1"
          onkeydown={(e) => e.key === "Enter" && handleCreate()}
        />
        <button class="btn btn-square btn-success" onclick={handleCreate} title="Create">
          <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M5 13l4 4L19 7"
            />
          </svg>
        </button>
      </div>
    </div>

    <div class="modal-action">
      <button class="btn" onclick={close}>Close</button>
    </div>
  </div>
  <form method="dialog" class="modal-backdrop">
    <button onclick={close}>close</button>
  </form>
</dialog>
