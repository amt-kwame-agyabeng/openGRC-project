# openGRC

An AI-assisted Internal Audit Management Platform**

## About the Project

openGRC is a self-hosted, AI-assisted internal audit management platform designed to help organizations plan, execute, manage, and report on internal audits.

The platform aims to simplify audit workflows, improve risk and control assessment, manage audit evidence, track findings and corrective actions, and generate structured audit reports.

AI capabilities will assist auditors by providing suggestions and analysis while keeping all final decisions under human control.

## Project Objectives

- Manage internal audit projects and engagements.
- Define audit objectives, risks, and controls.
- Manage audit testing, samples, and evidence.
- Identify, document, and track audit findings.
- Assign and monitor corrective actions.
- Generate audit reports in Word and Excel formats.
- Provide AI-assisted drafting and analysis.
- Maintain secure, organization-specific data access.

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python, Django |
| Frontend | HTMX, Bootstrap 5 |
| Database | PostgreSQL with pgvector |
| Background Tasks | django-q2 |
| AI Integration | Groq API and local embeddings |
| Containerization | Docker and Docker Compose |
| Testing | Django tests and automated CI |

## Project Structure

```text
openGRC-project/
│
├── ai/                 # AI integration and evaluation
├── backend/            # Django application and business logic
├── frontend/           # User interface, templates and static assets
├── infrastructure/     # Docker and deployment configuration
│
├── .github/            # GitHub workflows
├── .gitignore
└── README.md
```

## Development Workflow

We use Git branches and Pull Requests to coordinate development.

| Branch | Purpose |
|---|---|
| `main` | Stable, reviewed code |
| `develop` | Integration of completed features |
| `feature/*` | New features |
| `fix/*` | Bug fixes |

### Contribution Guidelines

1. Clone the repository.
2. Switch to the `develop` branch.
3. Pull the latest changes.
4. Create a feature or fix branch.
5. Implement and test your changes.
6. Commit and push your branch.
7. Open a Pull Request targeting `develop`.
8. Request a review before merging.

Direct pushes to `main` are not permitted.

## Security Principles

- Never commit API keys, passwords, or secrets.
- Use environment variables for sensitive configuration.
- Do not commit real customer audit evidence or confidential data.
- Enforce organization-level data isolation and role-based access control.
- Treat AI-generated content as suggestions requiring human review.

## Project Status

**Status:** Initial repository setup and team collaboration.

Development infrastructure and application components are being established.

## License

To be determined by the project team.