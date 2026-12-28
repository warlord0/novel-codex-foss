---
title: "Quick Start"
---

This guide will walk you through creating your first novel project in Novel Codex.

## Starting the Application

### Option A: Docker (recommended)

```bash
docker compose up -d
```

Open <http://localhost:8000>. See [Installation](installation) for updating, ports and optional services.

### Option B: From source

#### 1. Start the Backend

```bash
cd api
alembic upgrade head
uvicorn main:app --reload
```

The API will be available at `http://localhost:8000`.

#### 2. Start the Frontend

In a new terminal:

```bash
cd frontend
npm run dev
```

The application will open at `http://localhost:5173`. For the Docker development stack with live reload, see [Docker Compose](../deployment/docker#development-stack).

## Creating Your First Project

### 1. Create a Project

1. Navigate to the home page
2. Click the **cog icon** at the right of the toolbar and choose **Edit Projects**
3. Type a name, such as "My Novel Series", under **Create New Project**
4. Click the green tick

![Manage Projects](edit-projects.png)

Alternatively, create a project as you create your first novel.

### 2. Add a Novel

1. Group by series (**Group By**, then **Series**) and click the **+** beside a series, or use **Create Your First Novel** on an empty library
2. Fill in:
   - **Cover Image**: Drag drop a cover image
   - **Novel Title**: "The First Adventure"
   - **Project**: "My Novel Series"
   - **Series** (optional): Leave empty or create a series
   - **Book Number in Series**: If part of a series
3. Click **Create Novel**

![Your library](home.png)

![Create a Novel](create-novel.png)

### 3. Create Chapters

1. Click on your novel
2. Click **New Chapter**
3. Write the chapter in the editor; a `# Heading` on the first line becomes its title
4. Click **Save**
5. Reopen a chapter any time with its **⋮** menu, then **Edit Chapter**

![The chapter planner](planner.png)

![Editing a chapter](edit-chapter.png)

### 4. Add Characters

1. Open the **Characters** tab
2. Click **Add Character**
3. Enter:
   - **Name**: "Jane Smith"
   - **Aliases** (optional): "J.S.;The Detective" (separated by semicolons)
   - **Description**: Character background and details, in Markdown
4. Click **Save**

![Characters](characters.png)

![Editing a character](character-edit.png)

### 5. Link Characters to Novels

1. Open a novel
2. Go to the **Characters** section
3. Click **Add Character**
4. Select characters from your project
5. Optionally assign roles: "protagonist", "antagonist", etc.

## Key Features to Try

### Character Finder

The character finder automatically detects character mentions in your chapters:

1. Write a chapter with character names
2. Open the chapter's **⋮** menu and choose **Character Finder**
3. Review detected characters and contexts
4. Link found characters to the chapter

See [Character Finder Guide](../user-guide/character-finder) for details.

![Character Finder](character-finder.png)

### Lore & Worldbuilding

Create organized worldbuilding notes:

1. Go to the **Lore** section in your project
2. Create folders: "Locations", "History", "Magic System"
3. Add markdown documents within folders
4. Reference lore while writing

![Lore](lore.png)

### Tagging System

Organize content with tags:

1. Create tags in your project (e.g., "Action", "Romance", "Mystery")
2. Apply tags to novels, chapters, or characters
3. Use color coding for visual organization
4. Filter content by tags

## Workflow Tips

### Writing Workflow

1. **Plan**: Create characters and lore first
2. **Structure**: Set up novels and chapter outlines
3. **Write**: Focus on one chapter at a time
4. **Link**: Use character finder to maintain consistency
5. **Organize**: Apply tags and track word counts

### Organization

- Use **Acts** to divide novels into major sections
- Create **Series** for multi-novel story arcs
- Use **Tags** to track plot threads or POV characters
- Keep **Lore** documents for quick reference while writing

## API Access

| Mode   | Base URL                       | Docs                         |
| ------ | ------------------------------ | ---------------------------- |
| Docker | `http://localhost:8001/api/v1` | <http://localhost:8001/docs> |
| Native | `http://localhost:8000/api/v1` | <http://localhost:8000/docs> |

## Next Steps

- [Configuration Options](configuration)
- [User Guide](../user-guide/overview)
- [Character Finder Deep Dive](../user-guide/character-finder)
